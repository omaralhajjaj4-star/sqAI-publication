# Wires the multi-agent pipeline together and compiles it.
from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.graph import StateGraph, START, END
from sqai.state import AgentState
import traceback
from sqai.supervisor import supervisor_node, route_from_supervisor
import pandas as pd
import sys
from sqai.eda_agent import eda_node, route_after_eda
from sqai.dashboard_agent import dashboard_node, route_after_dashboard
import plotly.graph_objects as go
from sqai.sql_agents import (
    schema_selector_node,
    sql_writer_node,
    executor_node,
    route_after_executor,)
load_dotenv()

# Every node shares one AgentState.
graph_builder = StateGraph(AgentState)

# The supervisor classifies every incoming message first.
graph_builder.add_node("supervisor", supervisor_node)
graph_builder.add_edge(START, "supervisor")

# End after the supervisor answers non-SQL requests.
graph_builder.add_conditional_edges(
    "supervisor",
    route_from_supervisor,
    {
        "sql_question": "schema_selector",
        "needs_clarification": END,
        "conversational": END,
    },
)

graph_builder.add_node("schema_selector", schema_selector_node)
graph_builder.add_node("sql_writer", sql_writer_node)
graph_builder.add_edge("schema_selector", "sql_writer")



graph_builder.add_edge("sql_writer", "executor")

# Validate and run SQL on the read-only SQLite file.
graph_builder.add_node("executor", executor_node)

# A good result feeds the EDA node; exhausted retries just end.
graph_builder.add_conditional_edges(
    "executor",
    route_after_executor,
    {
        "retry": "sql_writer",
        "success": "eda",
        "end": END,
    },
)

# Analyze query results before optional dashboard generation.
graph_builder.add_node("eda", eda_node)
graph_builder.add_conditional_edges(
    "eda",
    route_after_eda,
    {"dashboard": "dashboard", "end": END},
)

# Retry dashboard generation until success or the retry limit.
graph_builder.add_node("dashboard", dashboard_node)
graph_builder.add_conditional_edges(
    "dashboard",
    route_after_dashboard,
    {
        "retry": "dashboard",
        "success": END,
        "end": END,
    },
)

graph = graph_builder.compile()

# SQL-only pipeline for the BIRD evaluation: every BIRD question is a
# SQL question, so the supervisor, EDA and dashboard are skipped.
sql_builder = StateGraph(AgentState)
sql_builder.add_node("schema_selector", schema_selector_node)
sql_builder.add_node("sql_writer", sql_writer_node)
sql_builder.add_node("executor", executor_node)
sql_builder.add_edge(START, "schema_selector")
sql_builder.add_edge("schema_selector", "sql_writer")
sql_builder.add_edge("sql_writer", "executor")
sql_builder.add_conditional_edges(
    "executor",
    route_after_executor,
    {"retry": "sql_writer", "success": END, "end": END},
)
sql_graph = sql_builder.compile()


def _print_result(label, state):
    """Print the executor fields we care about for a manual run.

    For a DataFrame result, show shape and head, not the whole frame.
    """
    print(f"=== {label} ===")
    print(f"       sql_query={state.get('sql_query')!r}")
    print(f"       sql_error={state.get('sql_error')!r}")
    print(f"       retry_count={state.get('retry_count')!r}")
    sql_result = state.get("sql_result")
    if isinstance(sql_result, pd.DataFrame):
        print(f"       sql_result shape={sql_result.shape}")
        print(f"       sql_result head=\n{sql_result.head()}")
    else:
        print(f"       sql_result={sql_result!r}")
    print()

if __name__ == "__main__":
    graph.get_graph().draw_mermaid_png(output_file_path="docs/graph.png")

    try: 
        result = graph.invoke({
            "messages": [HumanMessage(content="Return the number of distinct customers who hold a credit card in each city, along with the average loan amount for customers in that city")],
            "route": "unclassified",
            "retry_count": 0,
            "chart_retry_count": 0,
            })
    except Exception:
        traceback.print_exc()
        sys.exit(1)

    print("FINAL MESSAGE:", result["messages"][-1].content)
    print("SELECTED TABLES:", result.get("schema_metadata", {}).get("tables"))
    print("========SQL result========")
    print(result.get("sql_result").head())
    print("REASONING:", result.get("sql_reasoning"))
    print("SELECTED TABLES:", result.get("schema_metadata", {}).get("tables"))
