"""Wire the SQL agents into one LangGraph pipeline.

schema_selector -> sql_writer -> executor, with the executor sending a
failed attempt back to the writer until MAX_ATTEMPTS is reached.
"""

from langgraph.graph import END, START, StateGraph

from sqai.sql_agents import (executor_node, route_after_executor,
                             schema_selector_node, sql_writer_node)
from sqai.state import AgentState

builder = StateGraph(AgentState)
builder.add_node("schema_selector", schema_selector_node)
builder.add_node("sql_writer", sql_writer_node)
builder.add_node("executor", executor_node)
builder.add_edge(START, "schema_selector")
builder.add_edge("schema_selector", "sql_writer")
builder.add_edge("sql_writer", "executor")
builder.add_conditional_edges(
    "executor",
    route_after_executor,
    {"retry": "sql_writer", "success": END, "end": END},
)
sql_graph = builder.compile()
