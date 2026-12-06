# The zero-shot baseline: the writer on its own, in a single call.
# Same model and prompt as the pipeline, but no selector, validator or retry.

from langchain_core.runnables import RunnableLambda

from sqai.database import get_db
from sqai.sql_agents import sql_writer_node


def zero_shot(item: dict, config: dict) -> str:
    """Ask the writer once, with the full schema, and return its SQL."""
    state = {
        "question": item["question"],
        "db_id": item["db_id"],
        "evidence": item["evidence"],
        "schema_metadata": {
            "scoped_schema": get_db(item["db_id"]).get_table_info()},
    }
    # Wrapping it like this lets the call log see the writer's call.
    result = RunnableLambda(sql_writer_node).invoke(state, config)
    return result.get("sql_query") or ""
