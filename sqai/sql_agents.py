# The three agents: schema selector, SQL writer and executor.
# Bad model output or SQL errors lead to a retry; API errors go to the runner.

import logging
import sqlite3
from typing import Literal

from langchain_core.exceptions import OutputParserException
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import inspect as sqla_inspect

from sqai.database import explain, get_db, run_query_with_columns
from sqai.llm import selector_llm, validator_llm, writer_llm
from sqai.prompts import (schema_selector_prompt, sql_prompt,
                          sql_validation_prompt)
from sqai.state import AgentState, max_attempts


# These mean the model replied badly, not that the API itself failed.
malformed_output = (OutputParserException, ValidationError)
# These come from SQLite: broken SQL, a timeout, or an attempt to write.
sql_errors = (sqlite3.Error, sqlite3.Warning)
# How much of the result the validator sees: a few rows, values cut short.
preview_rows = 5
preview_chars = 50


class SQLWriterOutput(BaseModel):
    """The shape of the writer's answer."""

    # The reason comes first so the model thinks before it writes the SQL.
    reason: str = Field(min_length=1,
                        description="Explanation of the SQL code generated")
    sql_code: str = Field(description="SQL code output with no explanation")


class SchemaSelection(BaseModel):
    """The shape of the selector's answer."""

    relevant_tables: list[str] = Field(
        description="Table names needed to answer the user's question, "
                    "selected from the full list of available tables.")


class ExecutorValidation(BaseModel):
    """The shape of the validator's verdict."""

    is_valid: bool = Field(description="Is the written SQL query valid")
    failure_type: Literal["none", "syntax", "speed", "semantic"] = Field(
        description="the type of failure in the SQL query, or "
                    "none if it passed")
    reason: str = Field(
        description="Specific explanation of why validation failed, or "
                    "brief confirmation if passed. This is fed back to "
                    "sql_writer as correction context on retry, so it must "
                    "be concrete and actionable, not just a repeat of the "
                    "failure_type label.")


def _structured_chain(template: str, llm, schema):
    """Join a prompt to a model that has to answer in the given shape."""
    return ChatPromptTemplate.from_template(template) | (
        llm.with_structured_output(schema, method="function_calling"))


# The chains are built once here since only their inputs change.
selector_chain = _structured_chain(
    schema_selector_prompt, selector_llm, SchemaSelection)
writer_chain = _structured_chain(sql_prompt, writer_llm, SQLWriterOutput)
validator_chain = _structured_chain(
    sql_validation_prompt, validator_llm, ExecutorValidation)


def _invoke(chain, inputs: dict):
    """Run a chain and treat a reply with no answer as bad output."""
    result = chain.invoke(inputs)
    if result is None:
        raise OutputParserException("The model returned no tool call.")
    return result


def schema_selector_node(state: AgentState) -> AgentState:
    """Pick the tables this question needs and pass their schema on."""
    db = get_db(state["db_id"])
    available = db.get_usable_table_names()
    # If anything goes wrong below, the writer just sees every table.
    tables = available

    # In the no-selector ablation this whole step is skipped.
    if state.get("use_selector", True):
        try:
            result = _invoke(selector_chain, {
                "available_tables": ", ".join(available),
                "query": state["question"],
                "evidence": state.get("evidence", ""),
            })
            # Throw away any table name the model made up.
            chosen = set(result.relevant_tables) & set(available)
            # Map which tables are linked to which by foreign keys.
            inspector = sqla_inspect(db._engine)
            links = {t: set() for t in available}
            for table in available:
                for fk in inspector.get_foreign_keys(table):
                    if fk.get("referred_table") in links:
                        links[table].add(fk["referred_table"])
                        links[fk["referred_table"]].add(table)
            # The model often forgets the table in the middle of a join,
            # so add any table that links two of the chosen ones.
            for table in available:
                if len(links[table] & chosen) >= 2:
                    chosen.add(table)
            picked = [t for t in available if t in chosen]
            if picked:
                tables = picked
            else:
                logging.warning("Selector picked no real table; "
                                "using the full schema.")
        except malformed_output as e:
            logging.warning("Selector output malformed (%s); "
                            "using the full schema.", e)

    state["schema_metadata"] = {
        "scoped_schema": db.get_table_info(table_names=tables),
        "tables": tables,
    }
    return state


def sql_writer_node(state: AgentState) -> AgentState:
    """Write the SQL, and on a retry show the writer what went wrong."""
    # The BIRD graph has no selector, so the writer gets every table.
    if "schema_metadata" not in state:
        db = get_db(state["db_id"])
        state["schema_metadata"] = {
            "scoped_schema": db.get_table_info(),
            "tables": db.get_usable_table_names(),
        }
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
    except malformed_output as e:
        # No SQL this time; the executor counts it as a used attempt.
        state["sql_query"] = None
        state["sql_error"] = f"Writer output malformed: {e}"
    return state


def _fail(state: AgentState, reason: str) -> AgentState:
    """Note why the attempt failed so the writer can fix it next time."""
    state["sql_error"] = reason
    state["retry_count"] = state.get("retry_count", 0) + 1
    return state


def executor_node(state: AgentState) -> AgentState:
    """Run the SQL, then let the validator judge it with its result."""
    sql, db_id = state.get("sql_query"), state["db_id"]
    if not sql:
        return _fail(state, state.get("sql_error") or "No SQL written.")
    try:
        # Broken SQL already fails here, before any model is asked.
        plan = explain(sql, db_id)
        columns, rows = run_query_with_columns(sql, db_id)
        # An empty result is sent back in code, whatever the validator
        # would say, as long as this is not the last attempt.
        if not rows and state.get("retry_count", 0) + 1 < max_attempts:
            return _fail(state, "The query ran but returned 0 rows. A "
                         "filter value probably does not match the data "
                         "(check its format against the evidence) or a "
                         "filter is in the wrong place. Fix that so the "
                         "query returns the answer.")
        # In the no-validator ablation only SQLite errors cause a retry.
        if state.get("use_validator", True):
            verdict = _invoke(validator_chain, {
                "sql": sql,
                "nl_query": state["question"],
                "evidence": state.get("evidence", ""),
                "explain_output": plan,
                "columns": ", ".join(columns),
                "row_count": len(rows),
                # Only the first few rows, with long values cut short.
                "sample_rows": "\n".join(
                    str(tuple(str(v)[:preview_chars] for v in row))
                    for row in rows[:preview_rows]) or "(no rows)",
            })
            if not verdict.is_valid:
                return _fail(state, verdict.reason)
        state["sql_result"] = rows
        state["sql_error"] = None
    except sql_errors as e:
        return _fail(state, f"SQLite error: {e}")
    except malformed_output as e:
        # A garbled verdict still uses up an attempt, as it always did.
        return _fail(state, f"Validator output malformed: {e}")
    return state


def route_after_executor(state: AgentState) -> str:
    """Decide what happens next: done, out of attempts, or try again."""
    if state.get("sql_result") is not None:
        return "success"
    if state.get("retry_count", 0) >= max_attempts:
        return "end"
    return "retry"
