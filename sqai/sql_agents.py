from langchain_community.utilities import SQLDatabase
from langchain_core.prompts import ChatPromptTemplate, PromptTemplate
from sqai.llm import router_llm, writer_llm, validator_llm
from sqai.prompts import SCHEMA_SELECTOR_PROMPT, SQL_PROMPT, SQL_VALIDATION_PROMPT
from sqai.state import AgentState
from langchain_core.messages import AIMessage
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from typing import Literal
import traceback
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
import asyncio
import datetime
import decimal
import logging
import os
import re
import pandas as pd
from sqlalchemy import inspect as sqla_inspect
import litellm
litellm.drop_params = True
litellm.request_timeout = 60
# Create the database connection from the environment URL.
db = SQLDatabase.from_uri(os.getenv("DATABASE_URL"))
load_dotenv()


# Validate the SQL writer's structured response.
class SQLWriterOutput(BaseModel):
    sql_code: str = Field(description="SQL code output with no explaination")
    reason: str = Field(min_length=1,
                        description="Explaination of SQL code generated")
    unanswerable: bool = Field(default=False,
                               description="""True only if the schema genuinely lacks the tables
    or relationships needed to answer this question, not for ambiguous or difficult questions""")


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
schema_selector_llm = router_llm.with_structured_output(
    SchemaSelection, method="function_calling")
schema_selector_chain = schema_selector_prompt | schema_selector_llm

def _add_bridge_tables(selected: list[str], available: list[str]) -> list[str]:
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

    # Read available table names from the database.
    available_tables = db.get_usable_table_names()

    try:
        result = schema_selector_chain.invoke({
            "available_tables": ", ".join(available_tables),
            "query": user_query,
        })
        # Add missing junction tables before scoping the schema.
        selected_tables = _add_bridge_tables(
            result.relevant_tables, available_tables)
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

# Block SQL statements that can modify the database.
def check_sql_safety(sql_code: str):
    """Block write operations before any SQL reaches the database.

    Raises ValueError on a forbidden keyword; returns the SQL
    unchanged when it is read-only.
    """
    # Treat any write keyword as unsafe.
    forbidden_keywords = [
        "DROP",
        "DELETE",
        "TRUNCATE",
        "ALTER",
        "CREATE",
        "INSERT",
        "UPDATE",
    ]

    # Match complete SQL keywords only.
    for word in forbidden_keywords:
        if re.search(rf"\b{word}\b", sql_code.upper()):
            raise ValueError(f"{word} operation is not allowed")
    return sql_code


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
        print(f"SCHEMA LENGTH (chars): {len(schema)}")
        result = sql_chain.invoke({
            "schema": schema,
            "user_query": user_query,
            "previous_sql": state.get("sql_query") or "",
            "previous_error": state.get("sql_error") or "",
        })
        # Save the query and clear any previous error.
        state["sql_query"] = result.sql_code or ""
        state["sql_reasoning"] = result.reason
        # Treat explicit error responses as unanswerable.
        state["unanswerable"] = (
            result.unanswerable
            or result.sql_code.strip().upper().startswith("ERROR")
        )
        state["nl_query"] = user_query
        state["sql_error"] = None
    except Exception as e:
        # Record the failure so the retry loop knows what happened.
        traceback.print_exc()
        state["sql_query"] = None
        state["sql_error"] = str(e)
        state["retry_count"] = state.get("retry_count", 0) + 1

    return state


# Configure the MCP server process.
MCP_SERVER_PARAMS = StdioServerParameters(
    command=os.getenv("MCP_SERVER_COMMAND", "uvx"),
    args=(
        "--with mcp[cli]<2 postgres-mcp --access-mode=restricted"
    ).split(),
    env={**os.environ, "DATABASE_URI": os.getenv("DATABASE_URL", "")},
)


async def _call_mcp_tool_async(tool_name: str, arguments: dict) -> str:
    """Call one MCP tool over a fresh stdio session and return its
    text. A session per call keeps this usable from the graph's
    synchronous nodes with no long-lived connection to manage.
    """
    async with stdio_client(MCP_SERVER_PARAMS) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(tool_name, arguments)

    # A tool result is a list of blocks; join their text for parsing.
    return "\n".join(
        block.text for block in result.content if getattr(block, "text", None)
    )


def call_mcp_tool(tool_name: str, arguments: dict) -> str:
    """Sync wrapper so graph nodes can call MCP tools directly."""
    return asyncio.run(_call_mcp_tool_async(tool_name, arguments))


def executor_node(state: AgentState) -> AgentState:
    """Validate the writer's SQL, then run it.

    Safety runs before any MCP call as defense in depth. Valid
    queries get a plain EXPLAIN (restricted mode rejects ANALYZE),
    an LLM verdict on plan and semantics, and only then execute_sql.
    Every failure is recorded as a retryable sql_error so the graph
    never crashes.
    """

    # Stop when the schema cannot answer the question.
    if state.get("unanswerable"):
        state["messages"] = [AIMessage(
        content="I don't think this dataset can answer that question. "
                "the schema doesn't have the tables or relationships needed."
    )]
        return state

    # Whole-body guard so any failure becomes a retry, not a crash.
    try:
        # Reject write operations before contacting the MCP server.
        try:
            check_sql_safety(state["sql_query"])
        except ValueError as e:
            state["sql_error"] = str(e)
            state["retry_count"] = state.get("retry_count", 0) + 1
            return state

        # Use plain EXPLAIN because restricted mode cannot run ANALYZE.
        explain_output = call_mcp_tool(
            "explain_query", {"sql": state["sql_query"], "analyze": False}
        )
        # Judge syntax, plan efficiency, and semantic match in one call.
        validation_prompt = ChatPromptTemplate.from_template(SQL_VALIDATION_PROMPT)
        validation_chain = validation_prompt | validator_llm.with_structured_output(
            ExecutorValidation, method="function_calling")
        result = validation_chain.invoke({
            "sql": state["sql_query"],
            "nl_query": state["nl_query"],
            "explain_output": explain_output,
        })

        if not result.is_valid:
            # Return validation feedback to the SQL writer.
            state["sql_error"] = result.reason
            state["retry_count"] = state.get("retry_count", 0) + 1
            if state["retry_count"] >= 2:
                state["messages"] = [AIMessage(
                content=f"I couldn't write a working query for that after a few attempts. "
                    f"Last issue: {result.reason}"
        )]
            return state

        # Run the validated query against the database.
        raw_result = call_mcp_tool("execute_sql", {"sql": state["sql_query"]})

        # Parse trusted MCP output with restricted eval names.
        rows = eval(
            raw_result,
            {"__builtins__": {}},
            {"datetime": datetime, "Decimal": decimal.Decimal},
        )

        state["sql_result"] = pd.DataFrame(rows)
        state["sql_error"] = None
        return state
    except Exception as e:
        # Retry failures until the executor reaches its limit.
        if hasattr(e, "exceptions"):
            detail = "; ".join(
                f"{type(sub).__name__}: {sub}" for sub in e.exceptions
            )
        else:
            detail = str(e)
        state["sql_error"] = detail
        state["retry_count"] = state.get("retry_count", 0) + 1
        if state["retry_count"] >= 2:
            state["messages"] = [AIMessage(
            content=f"I couldn't write a working query for that after a few attempts. "
                f"Last issue: {detail}"
    )]
    return state


def route_after_executor(state: AgentState) -> str:
    """Route the executor's outcome, mirroring route_after_writer:
    the run succeeded, the retry cap is spent, or try the writer
    again."""
    if state.get("unanswerable"):
        return "end"
    if state.get("sql_result") is not None:
        return "success"
    if state.get("retry_count", 0) >= 2:
        return "end"
    return "retry"
