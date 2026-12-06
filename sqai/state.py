from pydantic import BaseModel, Field
from typing import TypedDict, Literal, Annotated, Any
from langgraph.graph.message import add_messages
import pandas as pd

# Store state shared by every LangGraph node.
class AgentState(TypedDict):
    """Shared state every node in the pipeline reads and writes."""

    # Append new messages to the conversation history.
    messages: Annotated[list, add_messages]

    # Store routing choices made by the supervisor.
    route: Literal[
        "unclassified",
        "sql_question",
        "needs_clarification",
        "conversational",
    ]
    wants_dashboard: bool = Field(
        default=False,
        description="True only if the user explicitly asked for a chart, "
                    "graph, visualization, or dashboard in this message."
    )
    # BIRD inputs: which database the question targets, and its hint.
    db_id: str
    evidence: str
    # Ablation switches; both default to True when absent.
    use_selector: bool
    use_validator: bool

    # Store SQL pipeline inputs and results.
    schema_metadata: dict[str, Any] | None
    sql_query: str | None
    sql_reasoning: str | None
    nl_query: str | None
    pending_query: str | None
    sql_error: str | None
    retry_count: int
    sql_result: pd.DataFrame | None

    # Store EDA statistics for the dashboard.
    eda_summary: dict[str, Any] | None

    # Store chart code and retry details.
    chart_code: str | None
    chart_error: str | None
    chart_retry_count: int

    # Store Plotly figure dictionaries for Streamlit.
    chart_figures: list[dict] | None
