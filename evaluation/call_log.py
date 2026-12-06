"""Record every LLM call made while answering one question.

Each record keeps the pipeline step, the model name the API returned,
the host that served it, and the raw token usage, so the paper can
report provenance and cost from logs rather than from settings.
"""

import logging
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
        """Start with no calls recorded."""
        self.calls = []
        self._steps = {}

    def on_chat_model_start(self, serialized, messages, *, run_id,
                            metadata=None, **kwargs):
        """Remember which graph node started this call."""
        # LangGraph tags each call with the node that made it; calls
        # made outside the graph (zero-shot baseline) are the writer.
        node = (metadata or {}).get("langgraph_node", "sql_writer")
        self._steps[run_id] = node

    def on_llm_end(self, response, *, run_id, **kwargs):
        """Record a finished call with its model, id and usage."""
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
        """Record a call that raised an error."""
        # Keep failed calls too, e.g. a host refusing a parameter.
        self.calls.append({
            "step": self._steps.pop(run_id, "unknown"),
            "model": None, "id": None, "usage": None,
            "error": f"{type(error).__name__}: {error}"[:500],
        })


def add_hosts(calls: list[dict]) -> list[dict]:
    """Fill in the provider and serving host of every call."""
    headers = {"Authorization":
               f"Bearer {os.getenv('OPENROUTER_API_KEY', '')}"}
    for call in calls:
        setting = MODELS[STEP_ROLE.get(call["step"], "writer")]
        call["provider"] = setting.split(":", 1)[0]
        # Other providers serve their own models.
        call["host"] = call["provider"]
        # OpenRouter ids start with "gen-". LangChain drops the host from
        # the reply, so ask OpenRouter's generation record, which can take
        # a moment to appear; on failure the host is logged as unknown.
        if (call["id"] or "").startswith("gen-"):
            call["host"] = None
            for _ in range(5):
                try:
                    reply = httpx.get(OPENROUTER_GENERATION_URL,
                                      headers=headers,
                                      params={"id": call["id"]}, timeout=30)
                    if reply.status_code == 200:
                        call["host"] = reply.json()["data"]["provider_name"]
                        break
                except httpx.HTTPError as e:
                    logging.warning("Host lookup for %s failed: %s",
                                    call["id"], e)
                time.sleep(2)
    return calls
