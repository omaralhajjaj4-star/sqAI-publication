# The EDA agent describes the query result and replies to the user.
# pandas works out the numbers first, so the model never makes one up.

import logging

import pandas as pd
from langchain_core.messages import AIMessage
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from sqai.database import get_db
from sqai.llm import make_llm, read_setting
from sqai.prompts import eda_prompt
from sqai.state import AgentState

# Built here, not in llm.py, so the BIRD runs don't need this setting.
coder_llm = make_llm(read_setting("SQAI_CODER_MODEL"))


class EDASummaryOutput(BaseModel):
    """The shape of the EDA agent's answer."""

    column_descriptions: dict[str, str] = Field(
        description="Per-column plain-language description of what the "
                    "column represents and its analytical role.")
    notable_patterns: list[str] = Field(
        description="Outliers, skew, high null rates, or other "
                    "observations, each grounded in the computed stats.")
    suggested_visualizations: list[str] = Field(
        description="Plain-language chart suggestions with the reason "
                    "each fits, for the downstream dashboard agent.")
    response_to_user: str = Field(
        description="Natural-language reply to the user's current "
                    "message: the summary they asked for, or a plain "
                    "statement that an exact filtered/aggregate answer "
                    "is outside this step, offering the closest stat.")


# The chain is built once here since only its inputs change.
eda_chain = ChatPromptTemplate.from_template(eda_prompt) | (
    coder_llm.with_structured_output(EDASummaryOutput, method="json_mode"))


def eda_node(state: AgentState) -> AgentState:
    """Summarise the query result in one model call."""
    try:
        # shortcut: runs the query a second time because the executor
        # keeps bare rows with no column names; fine for one chat question.
        df = pd.read_sql_query(state["sql_query"],
                               get_db(state["db_id"])._engine)
        state["result_df"] = df
        # include="all" covers text columns too, not just numbers.
        stats = {
            "shape": df.shape,
            "columns": list(df.columns),
            "dtypes": df.dtypes.astype(str).to_dict(),
            "null_counts": df.isnull().sum().to_dict(),
            "describe": df.describe(include="all").fillna("").to_dict(),
        }
        result = eda_chain.invoke({"stats": stats,
                                   "user_query": state["question"]})
        state["eda_summary"] = result.model_dump()
        state["messages"] = [AIMessage(content=result.response_to_user)]
    except Exception as e:
        # Reply with a plain apology rather than crash the graph.
        logging.warning("EDA node failed: %s", e)
        state["eda_summary"] = None
        state["messages"] = [AIMessage(content="Sorry, I couldn't analyse "
                                       "that dataset. Please try again.")]
    return state


def route_after_eda(state: AgentState) -> str:
    """Go on to the dashboard only if the user asked for charts."""
    return "dashboard" if state.get("wants_dashboard") else "end"
