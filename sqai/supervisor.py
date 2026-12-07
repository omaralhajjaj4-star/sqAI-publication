# The supervisor reads each chat message and decides where it goes:
# to the SQL agents, back to the user for a clarification, or a plain reply.

import logging
from typing import Literal

from langchain_core.messages import AIMessage, SystemMessage
from pydantic import BaseModel, Field

from sqai.llm import make_llm, read_setting
from sqai.prompts import conversational_prompt, supervisor_prompt
from sqai.state import AgentState

# Built here, not in llm.py, so the BIRD runs don't need this setting.
router_llm = make_llm(read_setting("SQAI_ROUTER_MODEL"))


class SupervisorDecision(BaseModel):
    """The shape of the supervisor's answer, so it picks a real route."""

    # The reason comes first so the model thinks before it picks a route.
    reasoning: str = Field(
        min_length=1, max_length=300,
        description="One-sentence justification for the classification, "
                    "written before the route is chosen.")
    route: Literal["sql_question", "needs_clarification",
                   "conversational"] = Field(
        description="Classification of the user's latest message")
    clarification_question: str | None = Field(
        default=None,
        description="A concise question that resolves the missing "
                    "information. Required only when route is "
                    "needs_clarification.")
    wants_dashboard: bool = Field(
        default=False,
        description="True only if the user explicitly asked for a chart, "
                    "graph, visualization, or dashboard in this message or "
                    "the message it is directly following up on. Never "
                    "inferred from the data being chart-worthy.")


structured_llm = router_llm.with_structured_output(
    SupervisorDecision, method="json_mode")


def supervisor_node(state: AgentState) -> dict:
    """Classify the latest message and send the graph the right way."""
    # Only the last 10 messages are sent to keep token use down.
    recent_history = state["messages"][-10:]
    latest_message = state["messages"][-1].content

    # A reply to our clarification finishes the question we put on hold.
    if state.get("pending_query"):
        return {
            "route": "sql_question",
            "question": f"{state['pending_query']}\n"
                        f"User clarification: {latest_message}",
            "pending_query": None,
        }

    try:
        decision = structured_llm.invoke(
            [SystemMessage(content=supervisor_prompt), *recent_history])
    except Exception as e:
        # If the router breaks, ask the user to rephrase instead of crashing.
        logging.warning("Supervisor failed: %s", e)
        return {
            "route": "conversational",
            "wants_dashboard": False,
            "messages": [AIMessage(content="Sorry, I had trouble "
                                   "understanding that request. Could you "
                                   "rephrase it?")],
        }

    if decision.route == "conversational":
        reply = router_llm.invoke(
            [SystemMessage(content=conversational_prompt), *recent_history])
        return {"route": decision.route,
                "wants_dashboard": decision.wants_dashboard,
                "messages": [reply]}

    if decision.route == "needs_clarification":
        question = decision.clarification_question or (
            "Could you clarify the information needed for that query?")
        return {"route": decision.route,
                "wants_dashboard": decision.wants_dashboard,
                "pending_query": latest_message,
                "messages": [AIMessage(content=question)]}

    return {"route": decision.route,
            "wants_dashboard": decision.wants_dashboard,
            "question": latest_message,
            "pending_query": None}


def route_from_supervisor(state: AgentState) -> str:
    """Hand the chosen route to the graph's edges."""
    return state["route"]
