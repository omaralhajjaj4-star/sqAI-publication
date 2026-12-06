# What the pipeline remembers about one question as it moves between agents.

from typing import Any, TypedDict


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
    retry_count: int
    # Rows from the query once it runs; stays None until then.
    sql_result: list[tuple] | None
