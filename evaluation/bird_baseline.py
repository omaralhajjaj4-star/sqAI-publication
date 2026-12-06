"""Zero-shot baseline: the writer alone, in one call.

Same writer model and prompt as the pipeline, with the full schema and
the evidence, but no schema selector, no validator and no retries.
"""

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableLambda

from sqai.database import get_db
from sqai.sql_agents import sql_writer_node


def zero_shot(item: dict, config: dict) -> str:
    """Return the writer's single SQL attempt for one BIRD question."""
    state = {
        "messages": [HumanMessage(content=item["question"])],
        "db_id": item["db_id"],
        "evidence": item["evidence"],
        "retry_count": 0,
        "schema_metadata": {
            "scoped_schema": get_db(item["db_id"]).get_table_info()},
    }
    # Run as a runnable so the call log sees the writer call.
    result = RunnableLambda(sql_writer_node).invoke(state, config)
    return result.get("sql_query") or ""
