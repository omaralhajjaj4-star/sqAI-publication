from langchain_core.prompts import ChatPromptTemplate
from sqai.database import explain, get_db, run_query
from sqai.llm import selector_llm, writer_llm, validator_llm
from sqai.prompts import SCHEMA_SELECTOR_PROMPT, SQL_PROMPT, SQL_VALIDATION_PROMPT
from sqai.state import AgentState
from langchain_core.messages import AIMessage
from pydantic import BaseModel, Field
from typing import Literal
import traceback
import logging
import pandas as pd
from sqlalchemy import inspect as sqla_inspect

# Failed attempts allowed before giving up (so one retry).
MAX_RETRIES = 2


# Validate the SQL writer's structured response.
class SQLWriterOutput(BaseModel):
    sql_code: str = Field(description="SQL code output with no explaination")
    reason: str = Field(min_length=1,
                        description="Explaination of SQL code generated")


# Return only valid table names from schema selection.
class SchemaSelection(BaseModel):
    relevant_tables: list[str] = Field(
        description="Table names needed to answer the user's question, "
                    "selected from the full list of available tables.")


# Give validation failures to the writer on retries.
class ExecutorValidation(BaseModel):
    is_valid: bool = Field(description="Is the written SQL query valid")
    failure_type: Literal["syntax", "speed", "semantic"] = Field(description="the type of failure in the SQL query")
    reason: str = Field(description="Specific explanation of why validation failed, or brief confirmation if passed. This is fed back to sql_writer as correction context on retry, so it must be concrete and actionable, not just a repeat of the failure_type label.")


# Build chains once because only their inputs change.
schema_selector_prompt = ChatPromptTemplate.from_template(SCHEMA_SELECTOR_PROMPT)
schema_selector_llm = selector_llm.with_structured_output(
    SchemaSelection, method="function_calling")
schema_selector_chain = schema_selector_prompt | schema_selector_llm

def _add_bridge_tables(db, selected: list[str],
                       available: list[str]) -> list[str]:
    """Add any table that joins two selected tables via foreign keys.

    The selector LLM often picks the tables a question names but misses
    the junction between them (e.g. customers + transactions without
    accounts), which leaves the writer with no join path.
    """
    inspector = sqla_inspect(db._engine)
    # Treat foreign-key links as an undirected graph.
    neighbors = {t: set() for t in available}
    for table in available:
        for fk in inspector.get_foreign_keys(table):
            referred = fk.get("referred_table")
            if referred in neighbors:
                neighbors[table].add(referred)
                neighbors[referred].add(table)

    chosen = set(selected) & set(available)
    for table in available:
        if table not in chosen and len(neighbors[table] & chosen) >= 2:
            chosen.add(table)
    return [t for t in available if t in chosen]


# Select the tables needed for the user's query.
def schema_selector_node(state: AgentState) -> AgentState:
    """Scope the schema to the tables this question needs.

    A smaller schema keeps the writer focused; on any failure we
    fall back to the full schema so the pipeline keeps running.
    """
    # Use the resolved query when a clarification preceded this run.
    user_query = state.get("nl_query") or state["messages"][-1].content

    # Read available table names from this question's database.
    db = get_db(state["db_id"])
    available_tables = db.get_usable_table_names()

    # Ablation: skip selection and give the writer the full schema.
    if not state.get("use_selector", True):
        state["schema_metadata"] = {
            "scoped_schema": db.get_table_info(),
            "tables": available_tables,
        }
        return state

    try:
        result = schema_selector_chain.invoke({
            "available_tables": ", ".join(available_tables),
            "query": user_query,
            "evidence": state.get("evidence", ""),
        })
        # Add missing junction tables before scoping the schema.
        selected_tables = _add_bridge_tables(
            db, result.relevant_tables, available_tables)
        # Reject invented table names during schema lookup.
        scoped_schema = db.get_table_info(table_names=selected_tables)
    except Exception as e:
        # Use the full schema if table selection fails.
        logging.warning(
            "Schema selector failed, falling back to full schema: %s", e)
        scoped_schema = db.get_table_info()
        selected_tables = available_tables

    state["schema_metadata"] = {
        "scoped_schema": scoped_schema,
        "tables": selected_tables,
    }
    return state


def sql_writer_node(state: AgentState) -> AgentState:
    """Turn the user's question into one SQL query, self-correcting
    from the previous error on a retry."""
    # Use the resolved query when a clarification preceded this run.
    user_query = state.get("nl_query") or state["messages"][-1].content

    # Reuse the scoped schema the selector already chose.
    schema = state["schema_metadata"]["scoped_schema"]

    # Put the schema and question in their correct prompt roles.
    prompt = ChatPromptTemplate.from_messages([
        ("system", SQL_PROMPT),
        ("human", "{user_query}"),
    ])

    # Constrain the writer to the response schema.
    structured_llm = writer_llm.with_structured_output(SQLWriterOutput, method="function_calling")
    sql_chain = prompt | structured_llm

    try:
        # Include the failed SQL and error when retrying.
        result = sql_chain.invoke({
            "schema": schema,
            "user_query": user_query,
            "evidence": state.get("evidence", ""),
            "previous_sql": state.get("sql_query") or "",
            "previous_error": state.get("sql_error") or "",
        })
        # Save the query and clear any previous error.
        state["sql_query"] = result.sql_code or ""
        state["sql_reasoning"] = result.reason
        state["nl_query"] = user_query
        state["sql_error"] = None
    except Exception as e:
        # Record the failure; the executor counts it as one retry.
        traceback.print_exc()
        state["sql_query"] = None
        state["sql_error"] = str(e)

    return state


def _fail(state: AgentState, reason: str) -> AgentState:
    """Record a failed attempt so the writer can retry with the reason."""
    state["sql_error"] = reason
    state["retry_count"] = state.get("retry_count", 0) + 1
    if state["retry_count"] >= MAX_RETRIES:
        state["messages"] = [AIMessage(
            content="I couldn't write a working query for that after a "
                    f"few attempts. Last issue: {reason}")]
    return state


def executor_node(state: AgentState) -> AgentState:
    """Validate the writer's SQL, then run it.

    The SQL gets SQLite's EXPLAIN QUERY PLAN (an invalid query fails
    here), an LLM verdict on plan and semantics, and only then runs.
    Every failure is recorded as a retryable sql_error so the graph
    never crashes.
    """
    db_id = state["db_id"]
    # Whole-body guard so any failure becomes a retry, not a crash.
    try:
        if not state.get("sql_query"):
            return _fail(state, state.get("sql_error") or "No SQL written.")
        explain_output = explain(state["sql_query"], db_id)

        # Ablation: skip the LLM verdict and retry on errors only.
        if state.get("use_validator", True):
            # Judge plan efficiency and semantic match in one call.
            validation_prompt = ChatPromptTemplate.from_template(
                SQL_VALIDATION_PROMPT)
            validation_chain = validation_prompt | validator_llm.with_structured_output(
                ExecutorValidation, method="function_calling")
            result = validation_chain.invoke({
                "sql": state["sql_query"],
                "nl_query": state["nl_query"],
                "evidence": state.get("evidence", ""),
                "explain_output": explain_output,
            })
            if not result.is_valid:
                # Return validation feedback to the SQL writer.
                return _fail(state, result.reason)

        # Run the validated query against the read-only database.
        rows, columns = run_query(state["sql_query"], db_id)
        state["sql_result"] = pd.DataFrame(rows, columns=columns)
        state["sql_error"] = None
        return state
    except Exception as e:
        return _fail(state, f"{type(e).__name__}: {e}")


def route_after_executor(state: AgentState) -> str:
    """Route the executor's outcome: the run succeeded, the retry
    cap is spent, or try the writer again."""
    if state.get("sql_result") is not None:
        return "success"
    if state.get("retry_count", 0) >= MAX_RETRIES:
        return "end"
    return "retry"
