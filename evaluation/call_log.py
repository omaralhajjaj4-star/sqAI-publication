"""Record every LLM call made while answering one question.

Each record keeps the pipeline step, the model name the API returned,
the host that served it, and the raw token usage, so the paper can
report provenance and cost from logs rather than from settings.
"""

import os
import time

import httpx
from langchain_core.callbacks import BaseCallbackHandler

from sqai.llm import MODELS

OPENROUTER_GENERATION_URL = "https://openrouter.ai/api/v1/generation"

# The model setting behind each graph node.
STEP_ROLE = {"schema_selector": "selector", "sql_writer": "writer",
             "executor": "validator"}


class CallLog(BaseCallbackHandler):
    """Collect one record per chat-model call."""

    def __init__(self):
        self.calls = []
        self._steps = {}

    def on_chat_model_start(self, serialized, messages, *, run_id,
                            metadata=None, **kwargs):
        # LangGraph tags each call with the node that made it; calls
        # made outside the graph (zero-shot baseline) are the writer.
        node = (metadata or {}).get("langgraph_node", "sql_writer")
        self._steps[run_id] = node

    def on_llm_end(self, response, *, run_id, **kwargs):
        output = response.llm_output or {}
        message = response.generations[0][0].message
        self.calls.append({
            "step": self._steps.pop(run_id, "unknown"),
            "model": output.get("model_name"),
            "id": output.get("id"),
            "usage": output.get("token_usage"),
            # Every step asks for structured output via a tool call.
            "tool_call": bool(getattr(message, "tool_calls", None)),
        })

    def on_llm_error(self, error, *, run_id, **kwargs):
        # Keep failed calls too, e.g. a host refusing a parameter.
        self.calls.append({
            "step": self._steps.pop(run_id, "unknown"),
            "model": None, "id": None, "usage": None,
            "error": f"{type(error).__name__}: {error}"[:500],
        })


def openrouter_host(generation_id: str) -> str | None:
    """Ask OpenRouter which provider served one call.

    The chat response does not carry the host through LangChain, so
    the generation record is looked up; it can take a moment to exist.
    """
    headers = {"Authorization":
               f"Bearer {os.environ['OPENROUTER_API_KEY']}"}
    for _ in range(5):
        reply = httpx.get(OPENROUTER_GENERATION_URL, headers=headers,
                          params={"id": generation_id}, timeout=30)
        if reply.status_code == 200:
            return reply.json()["data"].get("provider_name")
        time.sleep(2)
    return None


def add_hosts(calls: list[dict]) -> list[dict]:
    """Fill in the provider and serving host of every call."""
    for call in calls:
        setting = MODELS[STEP_ROLE.get(call["step"], "writer")]
        call["provider"] = setting.split(":", 1)[0]
        # OpenRouter ids start with "gen-"; other providers host directly.
        if (call["id"] or "").startswith("gen-"):
            call["host"] = openrouter_host(call["id"])
        else:
            call["host"] = call["provider"]
    return calls
