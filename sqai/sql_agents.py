"""The three SQL agents: schema selector, SQL writer and executor.

Model-output problems (no tool call, invalid JSON) and SQL errors become
a retry with the reason fed back to the writer. API errors (bad key,
no credit, provider down) are not caught here, so the runner sees them.
"""

import logging
import sqlite3
from typing import Literal

from langchain_core.exceptions import OutputParserException
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import inspect as sqla_inspect

from sqai.database import explain, get_db, run_query
from sqai.llm import selector_llm, validator_llm, writer_llm
from sqai.prompts import (SCHEMA_SELECTOR_PROMPT, SQL_PROMPT,
                          SQL_VALIDATION_PROMPT)
from sqai.state import AgentState

# Total writer attempts per question, so at most one retry.
MAX_ATTEMPTS = 2

# Errors that mean the model answered badly, not that the API failed.
MALFORMED_OUTPUT = (OutputParserException, ValidationError)
# Errors SQLite raises for a bad query, a timeout or a write attempt.
SQL_ERRORS = (sqlite3.Error, sqlite3.Warning)


class SQLWriterOutput(BaseModel):
    """Structured answer from the SQL writer."""

    sql_code: str = Field(description="SQL code output with no explanation")
    reason: str = Field(min_length=1,
                        description="Explanation of the SQL code generated")


class SchemaSelection(BaseModel):
    """Structured answer from the schema selector."""

    relevant_tables: list[str] = Field(
        description="Table names needed to answer the user's question, "
                    "selected from the full list of available tables.")


class ExecutorValidation(BaseModel):
    """Structured verdict from the validator, fed back on a retry."""

    is_valid: bool = Field(description="Is the written SQL query valid")
    failure_type: Literal["syntax", "speed", "semantic"] = Field(
        description="the type of failure in the SQL query")
    reason: str = Field(
        description="Specific explanation of why validation failed, or "
                    "brief confirmation if passed. This is fed back to "
                    "sql_writer as correction context on retry, so it must "
                    "be concrete and actionable, not just a repeat of the "
                    "failure_type label.")


def _structured_chain(template: str, llm, schema):
    """Build a prompt-to-model chain that returns a pydantic object."""
    return ChatPromptTemplate.from_template(template) | (
        llm.with_structured_output(schema, method="function_calling"))


# Build chains once because only their inputs change.
selector_chain = _structured_chain(
    SCHEMA_SELECTOR_PROMPT, selector_llm, SchemaSelection)
writer_chain = _structured_chain(SQL_PROMPT, writer_llm, SQLWriterOutput)
validator_chain = _structured_chain(
    SQL_VALIDATION_PROMPT, validator_llm, ExecutorValidation)


def _invoke(chain, inputs: dict):
    """Run a structured chain; a reply with no tool call is malformed."""
    result = chain.invoke(inputs)
    if result is None:
        raise OutputParserException("The model returned no tool call.")
    return result


def schema_selector_node(state: AgentState) -> AgentState:
    """Scope the schema to the tables this question needs.

    A smaller schema keeps the writer focused; if the selector's answer
    is malformed or empty, the writer gets the full schema instead.
    """
    db = get_db(state["db_id"])
    available = db.get_usable_table_names()
    tables = available

    # Ablation: skip selection and give the writer the full schema.
    if state.get("use_selector", True):
        try:
            result = _invoke(selector_chain, {
                "available_tables": ", ".join(available),
                "query": state["question"],
                "evidence": state.get("evidence", ""),
            })
            # Keep real table names only, then add any table that joins
            # two picked tables by foreign keys: the selector often names
            # both ends of a join but misses the junction between them.
            chosen = set(result.relevant_tables) & set(available)
            inspector = sqla_inspect(db._engine)
            links = {t: set() for t in available}
            for table in available:
                for fk in inspector.get_foreign_keys(table):
                    if fk.get("referred_table") in links:
                        links[table].add(fk["referred_table"])
                        links[fk["referred_table"]].add(table)
            for table in available:
                if len(links[table] & chosen) >= 2:
                    chosen.add(table)
            picked = [t for t in available if t in chosen]
            if picked:
                tables = picked
            else:
                logging.warning("Selector picked no real table; "
                                "using the full schema.")
        except MALFORMED_OUTPUT as e:
            logging.warning("Selector output malformed (%s); "
                            "using the full schema.", e)

    state["schema_metadata"] = {
        "scoped_schema": db.get_table_info(table_names=tables),
        "tables": tables,
    }
    return state


def sql_writer_node(state: AgentState) -> AgentState:
    """Write one SQL query, using the last error on a retry."""
    try:
        result = _invoke(writer_chain, {
            "schema": state["schema_metadata"]["scoped_schema"],
            "user_query": state["question"],
            "evidence": state.get("evidence", ""),
            "previous_sql": state.get("sql_query") or "",
            "previous_error": state.get("sql_error") or "",
        })
        state["sql_query"] = result.sql_code
        state["sql_reasoning"] = result.reason
        state["sql_error"] = None
    except MALFORMED_OUTPUT as e:
        # The executor counts this as a failed attempt.
        state["sql_query"] = None
        state["sql_error"] = f"Writer output malformed: {e}"
    return state


def _fail(state: AgentState, reason: str) -> AgentState:
    """Record a failed attempt so the writer can retry with the reason."""
    state["sql_error"] = reason
    state["retry_count"] = state.get("retry_count", 0) + 1
    return state


def executor_node(state: AgentState) -> AgentState:
    """Validate the writer's SQL, then run it.

    The SQL gets SQLite's EXPLAIN QUERY PLAN (an invalid query fails
    here), an LLM verdict on plan and semantics, and only then runs.
    """
    sql, db_id = state.get("sql_query"), state["db_id"]
    if not sql:
        return _fail(state, state.get("sql_error") or "No SQL written.")
    try:
        plan = explain(sql, db_id)
        # Ablation: skip the LLM verdict and retry on SQL errors only.
        if state.get("use_validator", True):
            verdict = _invoke(validator_chain, {
                "sql": sql,
                "nl_query": state["question"],
                "evidence": state.get("evidence", ""),
                "explain_output": plan,
            })
            if not verdict.is_valid:
                return _fail(state, verdict.reason)
        state["sql_result"] = run_query(sql, db_id)
        state["sql_error"] = None
    except SQL_ERRORS as e:
        return _fail(state, f"SQLite error: {e}")
    except MALFORMED_OUTPUT as e:
        # Same as before the clean-up: a broken verdict costs one attempt.
        return _fail(state, f"Validator output malformed: {e}")
    return state


def route_after_executor(state: AgentState) -> str:
    """Route the executor's outcome: success, give up, or retry."""
    if state.get("sql_result") is not None:
        return "success"
    if state.get("retry_count", 0) >= MAX_ATTEMPTS:
        return "end"
    return "retry"
