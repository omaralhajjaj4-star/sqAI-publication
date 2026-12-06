from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import AIMessage
from pydantic import BaseModel, Field
from sqai.llm import coder_llm
from sqai.prompts import EDA_PROMPT
from sqai.state import AgentState
import logging
import pandas as pd


def compute_dataset_stats(df: pd.DataFrame) -> dict:
    """Compute descriptive statistics for the extracted dataset.

    Deterministic and LLM-free by design: this is the ground truth
    the summary LLM call reasons over, so it never has to invent a
    number. include="all" covers categorical columns (top values,
    frequency) as well as numeric ones (mean, std, quartiles), not
    just numeric columns as a bare df.describe() would.
    """
    return {
        "shape": df.shape,
        "columns": list(df.columns),
        "dtypes": df.dtypes.astype(str).to_dict(),
        "null_counts": df.isnull().sum().to_dict(),
        "describe": df.describe(include="all").fillna("").to_dict(),
    }


# Define structured output for the dashboard agent.
class EDASummaryOutput(BaseModel):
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


# Build the chain once because only its inputs change.
eda_prompt = ChatPromptTemplate.from_template(EDA_PROMPT)
eda_structured_llm = coder_llm.with_structured_output(EDASummaryOutput, method="json_mode")
eda_chain = eda_prompt | eda_structured_llm


def eda_node(state: AgentState) -> AgentState:
    """Summarize the extracted DataFrame in a single LLM call.

    Stats are computed in pandas first so the model only ever reasons
    over real numbers. On any failure we reply with a plain message
    and leave eda_summary unset, so the graph degrades instead of
    crashing.
    """
    try:
        df = state["sql_result"]
        # Get the user's question from the latest message.
        user_query = state["messages"][-1].content

        # Compute statistics before calling the LLM.
        stats = compute_dataset_stats(df)
        result = eda_chain.invoke({"stats": stats, "user_query": user_query})

        # Save the structured summary for the dashboard agent.
        state["eda_summary"] = result.model_dump()
        # Add the direct reply to the conversation.
        state["messages"] = [AIMessage(content=result.response_to_user)]
    except Exception as e:
        logging.warning("EDA node failed: %s", e)
        state["eda_summary"] = None
        state["messages"] = [
            AIMessage(content="Sorry, I couldn't analyze that dataset. "
                              "Please try again.")
        ]
    return state

def route_after_eda(state: AgentState) -> str:
    return "dashboard" if state.get("wants_dashboard") else "end"
