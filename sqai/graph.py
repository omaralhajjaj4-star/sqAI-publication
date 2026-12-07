# Connects the agents: supervisor -> writer -> executor. The writer sees the
# full schema, since the selector test showed the schema selector did not
# help (S4). Only questions the supervisor calls SQL go on to the writer.
# If the executor rejects the SQL, it goes back to the writer for one more try.

from langgraph.graph import END, START, StateGraph

from sqai.sql_agents import (executor_node, route_after_executor,
                             sql_writer_node)
from sqai.state import AgentState
from sqai.supervisor import route_from_supervisor, supervisor_node

builder = StateGraph(AgentState)
builder.add_node("supervisor", supervisor_node)
builder.add_node("sql_writer", sql_writer_node)
builder.add_node("executor", executor_node)
builder.add_edge(START, "supervisor")
builder.add_conditional_edges(
    "supervisor",
    route_from_supervisor,
    {"sql_question": "sql_writer", "conversational": END},
)
builder.add_edge("sql_writer", "executor")
builder.add_conditional_edges(
    "executor",
    route_after_executor,
    {"retry": "sql_writer", "success": END, "end": END},
)
sql_graph = builder.compile()
