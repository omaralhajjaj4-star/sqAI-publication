from pydantic import BaseModel, Field
from typing import Literal
from sqai.state import AgentState
from langchain_groq import ChatGroq
import re
from pathlib import Path
from sqai.llm import llm_1
from dotenv import load_dotenv
from sqai.prompts import *
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage

load_dotenv()

# Define the supervisor's structured response.
class SupervisorDecision(BaseModel):
    """Structured schema that pins the router to one valid route.

    Structured output stops a hallucinated or malformed route from
    reaching the conditional edge and crashing the state machine.
    Keep these routes in sync with AgentState's route field, minus
    the "unclassified" pre-run sentinel.
    """

    reasoning: str = Field(
        min_length=1,
        max_length=300,
        description=(
            "One-sentence justification for the classification, written "
            "before the route is chosen. Logged for evaluating Supervisor "
            "misclassification rate."
        ),
    )

    route: Literal[
        "sql_question", "needs_clarification", "conversational"
    ] = Field(description="Classification of the user's latest message")
    clarification_question: str | None = Field(
        default=None,
        description=(
            "A concise question that resolves the missing information. "
            "Required only when route is needs_clarification."
        ),
    )
    wants_dashboard: bool = Field(
        default=False,
        description=(
            "True only if the user explicitly asked for a chart, graph, "
            "visualization, or dashboard in this message or the message "
            "it is directly following up on. Never inferred from the "
            "data being chart-worthy."
        ),
    )    

# Return the route selected by the supervisor.
def route_from_supervisor(
    state: AgentState,
) -> Literal["sql_question", "needs_clarification", "conversational"]:
    """Return the stored route as the key LangGraph's edges map on."""
    return state["route"]


# Enforce the supervisor's response schema.
structured_llm = llm_1.with_structured_output(
    SupervisorDecision, method="json_mode"
)

# Classify and route the user's request.
def supervisor_node(state: AgentState) -> dict:
    """Classify the current turn and route the graph accordingly.

    History is windowed to the last 10 messages to keep token cost
    under Groq's free-tier limits. A conversational turn is answered
    here so the graph can end without waking another agent.
    """
    recent_history = state["messages"][-10:]
    latest_message = state["messages"][-1].content

    # A reply to our clarification completes the pending SQL request.
    if state.get("pending_query"):
        resolved_query = (
            f"{state['pending_query']}\n"
            f"User clarification: {latest_message}"
        )
        return {
            "route": "sql_question",
            "nl_query": resolved_query,
            "pending_query": None,
        }

    try:
        decision = structured_llm.invoke(
            [SystemMessage(content=SUPERVISOR_PROMPT), *recent_history]
        )
    except Exception:
        # Return a safe fallback when classification fails.
        return {
            "route": "conversational",
            "wants_dashboard": False,
            "messages": [
                AIMessage(
                    content="Sorry, I had trouble understanding that "
                    "request. Could you rephrase it?"
                )
            ],
        }

    if decision.route == "conversational":
        reply = llm_1.invoke(
            [SystemMessage(content=CONVERSATIONAL_PROMPT), *recent_history]
        )
        return {"route": decision.route, "wants_dashboard": decision.wants_dashboard, "messages": [reply]}

    if decision.route == "needs_clarification":
        question = decision.clarification_question or (
            "Could you clarify the information needed for that query?"
        )
        return {
            "route": decision.route,
            "wants_dashboard": decision.wants_dashboard,
            "pending_query": latest_message,
            "messages": [AIMessage(content=question)],
        }

    return {
        "route": decision.route,
        "wants_dashboard": decision.wants_dashboard,
        "nl_query": latest_message,
        "pending_query": None,
    }
