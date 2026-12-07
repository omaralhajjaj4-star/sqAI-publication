# What the pipeline remembers about one question as it moves between agents.

from typing import Annotated, Any, Literal, TypedDict

from langgraph.graph.message import add_messages

# Most goes an agent gets at one task (first try plus two retries); the SQL
# writer and the chart coder both use it.
max_attempts = 3


class AgentState(TypedDict, total=False):
    """Everything the agents read and write for one question."""

    # The question itself, which database it is about, and BIRD's hint.
    question: str
    db_id: str
    evidence: str
    # Switches for the ablation runs; both are on unless set to False.
    use_selector: bool
    use_validator: bool

    # What the agents produce along the way.
    schema_metadata: dict[str, Any]
    sql_query: str | None
    sql_reasoning: str | None
    sql_error: str | None
    # Failed attempts so far; the run stops when it reaches max_attempts.
    retry_count: int
    # Rows from the query once it runs; stays None until then.
    sql_result: list[tuple] | None

    # Chat graph only (sqai/chat_graph.py); the BIRD runs never set these.
    # New messages get added to the conversation rather than replacing it.
    messages: Annotated[list, add_messages]
    route: Literal["unclassified", "sql_question", "needs_clarification",
                   "conversational"]
    wants_dashboard: bool
    # A question put on hold while the user answers our clarification.
    pending_query: str | None
    # The query result again as a pandas DataFrame with column names, for
    # EDA and charts (typed Any so the BIRD runs never need pandas).
    result_df: Any
    eda_summary: dict[str, Any] | None
    chart_code: str | None
    chart_error: str | None
    # Failed chart attempts so far, capped the same way.
    chart_retry_count: int
    # Plotly figures as plain dicts, ready for a front end to draw.
    chart_figures: list[dict] | None
