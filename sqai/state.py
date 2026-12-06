"""State shared by every node of the SQL pipeline."""

from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    """Inputs, intermediate results and outputs for one question."""

    # BIRD inputs: the question, its database and its evidence hint.
    question: str
    db_id: str
    evidence: str
    # Ablation switches; both default to True when absent.
    use_selector: bool
    use_validator: bool

    # Pipeline results.
    schema_metadata: dict[str, Any]
    sql_query: str | None
    sql_reasoning: str | None
    sql_error: str | None
    retry_count: int
    # Result rows of the accepted query; None until a query runs.
    sql_result: list[tuple] | None
