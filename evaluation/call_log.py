# Keeps a record of every model call made while answering one question:
# which step made it, which model and host answered, and the tokens used.

import logging
import os
import time

import httpx
from langchain_core.callbacks import BaseCallbackHandler

from sqai.llm import models

openrouter_generation_url = "https://openrouter.ai/api/v1/generation"

# Which model setting each step of the graph uses.
step_role = {"schema_selector": "selector", "sql_writer": "writer",
             "executor": "validator", "supervisor": "router",
             "eda": "coder"}


class CallLog(BaseCallbackHandler):
    """Collects one record per model call."""

    def __init__(self):
        """Start with an empty list of calls."""
        self.calls = []
        self._steps = {}

    def on_chat_model_start(self, serialized, messages, *, run_id,
                            metadata=None, **kwargs):
        """Remember which step of the graph started this call."""
        # Calls made outside the graph only happen in the zero-shot
        # baseline, and those are always the writer.
        node = (metadata or {}).get("langgraph_node", "sql_writer")
        self._steps[run_id] = node

    def on_llm_end(self, response, *, run_id, **kwargs):
        """Save the model name, call id and token usage of a finished call."""
        output = response.llm_output or {}
        message = response.generations[0][0].message
        self.calls.append({
            "step": self._steps.pop(run_id, "unknown"),
            "model": output.get("model_name"),
            "id": output.get("id"),
            "usage": output.get("token_usage"),
            # Every step should answer through a tool call.
            "tool_call": bool(getattr(message, "tool_calls", None)),
        })

    def on_llm_error(self, error, *, run_id, **kwargs):
        """Save calls that failed too, e.g. a host refusing a setting."""
        self.calls.append({
            "step": self._steps.pop(run_id, "unknown"),
            "model": None, "id": None, "usage": None,
            "error": f"{type(error).__name__}: {error}"[:500],
        })


def add_hosts(calls: list[dict]) -> list[dict]:
    """Add the provider and the actual host to every call record."""
    headers = {"Authorization":
               f"Bearer {os.getenv('OPENROUTER_API_KEY', '')}"}
    for call in calls:
        role = step_role.get(call["step"], "writer")
        # The router and coder are only set in .env when the chat agents run.
        setting = models.get(role) or os.getenv(f"SQAI_{role.upper()}_MODEL",
                                                "")
        call["provider"] = setting.split(":", 1)[0]
        # Novita and DeepSeek run their own models.
        call["host"] = call["provider"]
        # OpenRouter call ids start with "gen-". LangChain drops the host
        # from the reply, so we ask OpenRouter for it; the record can take
        # a few seconds to show up, and if it never does the host is None.
        if (call["id"] or "").startswith("gen-"):
            call["host"] = None
            for _ in range(5):
                try:
                    reply = httpx.get(openrouter_generation_url,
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
