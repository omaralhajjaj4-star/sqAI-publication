# Connect Streamlit to the graph and preserve conversation state.
import logging
import traceback
from typing import Callable

import streamlit as st
from langchain_core.messages import HumanMessage

# Map completed graph nodes to progress labels.
STAGE_LABELS = {
    "supervisor": "Understood the question",
    "schema_selector": "Selected the relevant tables",
    "sql_writer": "Wrote the SQL",
    "executor": "Ran the query",
    "eda": "Analysed the results",
    "dashboard": "Built the dashboard",
}


@st.cache_resource(show_spinner="Starting the agents…")
def get_graph():
    """Import and cache the compiled graph.

    Deferred because importing it opens the database connection, and
    cached so that happens once per server rather than once per rerun.
    """
    from sqai.graph import graph

    return graph


def ensure_session() -> None:
    """Create the conversation keys on first visit."""
    st.session_state.setdefault("messages", [])
    st.session_state.setdefault("pending_query", None)
    st.session_state.setdefault("turns", [])


def new_conversation() -> None:
    st.session_state.messages = []
    st.session_state.pending_query = None
    st.session_state.turns = []


def _fresh_payload(user_text: str) -> dict:
    """Build the input for one turn.

    The graph has no checkpointer, so history and pending_query only
    survive by being passed back in. Everything else is reset so a turn
    can never inherit the previous one's results.
    """
    return {
        "messages": st.session_state.messages + [HumanMessage(content=user_text)],
        "pending_query": st.session_state.pending_query,
        "route": "unclassified",
        "retry_count": 0,
        "chart_retry_count": 0,
        "chart_code": None,
        "chart_error": None,
        "chart_figures": None,
        "sql_result": None,
        "eda_summary": None,
    }


def run_dashboard_only(state: dict, regenerate: bool = False) -> dict:
    """Run the dashboard agent outside the graph, retries included.

    Used by the dashboard toggle and the regenerate button. The
    supervisor decides wants_dashboard itself and overwrites anything we
    pass in, so the toggle cannot work through the graph.
    """
    from sqai.dashboard_agent import dashboard_node, route_after_dashboard

    if regenerate:
        # Clear chart state so regeneration creates a new plan.
        state = {
            **state,
            "chart_code": None,
            "chart_error": None,
            "chart_figures": None,
            "chart_retry_count": 0,
        }

    while True:
        state = dashboard_node(state)
        if route_after_dashboard(state) != "retry":
            return state


def _to_turn(state: dict) -> dict:
    """Flatten the final state into what the chat page renders.

    History is replayed from these records rather than from messages,
    which carry no DataFrame or figures.
    """
    messages = state.get("messages") or []
    return {
        "role": "assistant",
        "text": messages[-1].content if messages else "",
        "df": state.get("sql_result"),
        "sql": state.get("sql_query"),
        "reasoning": state.get("sql_reasoning"),
        "tables": (state.get("schema_metadata") or {}).get("tables"),
        "eda": state.get("eda_summary"),
        "figures": state.get("chart_figures"),
        "chart_error": state.get("chart_error"),
        "chart_code": state.get("chart_code"),
        "route": state.get("route"),
        "retry_count": state.get("retry_count"),
        "sql_error": state.get("sql_error"),
        "unanswerable": state.get("unanswerable"),
        "nl_query": state.get("nl_query"),
    }


def run_turn(
    user_text: str,
    want_dashboard: bool = False,
    on_stage: Callable[[str], None] | None = None,
) -> dict:
    """Run one user message through the pipeline and return its turn record."""
    graph = get_graph()
    state = None

    try:
        # Stream updates for progress and values for the final state.
        for mode, chunk in graph.stream(
            _fresh_payload(user_text), stream_mode=["updates", "values"]
        ):
            if mode == "values":
                state = chunk
            elif mode == "updates" and on_stage:
                for node in chunk:
                    if node in STAGE_LABELS:
                        on_stage(STAGE_LABELS[node])
    except Exception:
        logging.warning("Pipeline failed: %s", traceback.format_exc())
        return {
            "role": "assistant",
            "text": "Something went wrong while running that request. "
                    "Please try again.",
            "error": traceback.format_exc(limit=3),
        }

    if state is None:
        return {"role": "assistant", "text": "The pipeline returned no result."}

    # Carry the conversation forward before anything else can fail.
    st.session_state.messages = state.get("messages") or []
    st.session_state.pending_query = state.get("pending_query")

    # Build charts only when the graph has not already done so.
    if (
        want_dashboard
        and state.get("sql_result") is not None
        and state.get("chart_figures") is None
    ):
        if on_stage:
            on_stage("Building the dashboard…")
        try:
            state = run_dashboard_only(state)
        except Exception as e:
            logging.warning("Dashboard-only run failed: %s", e)
            state["chart_error"] = str(e)

    return _to_turn(state)


def regenerate_dashboard(turn: dict) -> dict:
    """Re-plan and rebuild the charts for a past turn, without re-running SQL."""
    state = {
        "sql_result": turn["df"],
        "nl_query": turn.get("nl_query") or turn.get("text") or "",
        "eda_summary": turn.get("eda"),
        "messages": [],
    }
    try:
        state = run_dashboard_only(state, regenerate=True)
    except Exception as e:
        logging.warning("Dashboard regeneration failed: %s", e)
        return {**turn, "chart_error": str(e)}

    return {
        **turn,
        "figures": state.get("chart_figures"),
        "chart_code": state.get("chart_code"),
        "chart_error": state.get("chart_error"),
    }
