# The full chat flow from the dissertation app:
# supervisor -> selector -> writer -> executor -> EDA -> optional dashboard.
# Kept apart from graph.py so the BIRD runs never load these extra agents.

from langgraph.graph import END, START, StateGraph

from sqai.dashboard_agent import dashboard_node, route_after_dashboard
from sqai.eda_agent import eda_node, route_after_eda
from sqai.sql_agents import (executor_node, route_after_executor,
                             schema_selector_node, sql_writer_node)
from sqai.state import AgentState
from sqai.supervisor import route_from_supervisor, supervisor_node

builder = StateGraph(AgentState)
builder.add_node("supervisor", supervisor_node)
builder.add_node("schema_selector", schema_selector_node)
builder.add_node("sql_writer", sql_writer_node)
builder.add_node("executor", executor_node)
builder.add_node("eda", eda_node)
builder.add_node("dashboard", dashboard_node)

# Only real SQL questions go on; clarifications and chat end here.
builder.add_edge(START, "supervisor")
builder.add_conditional_edges(
    "supervisor",
    route_from_supervisor,
    {"sql_question": "schema_selector",
     "needs_clarification": END,
     "conversational": END},
)
builder.add_edge("schema_selector", "sql_writer")
builder.add_edge("sql_writer", "executor")
builder.add_conditional_edges(
    "executor",
    route_after_executor,
    {"retry": "sql_writer", "success": "eda", "end": END},
)
builder.add_conditional_edges(
    "eda", route_after_eda, {"dashboard": "dashboard", "end": END})
builder.add_conditional_edges(
    "dashboard",
    route_after_dashboard,
    {"retry": "dashboard", "success": END, "end": END},
)
chat_graph = builder.compile()
