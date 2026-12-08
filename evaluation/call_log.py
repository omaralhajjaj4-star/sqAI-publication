# Keeps a record of every model call made while answering one question:
# which step made it, which model and host answered, and the tokens used.
# To fill in hosts that could not be found during a run, run later:
# python -m evaluation.call_log <log.jsonl> ...

import json
import logging
import os
import sys
import time
from datetime import datetime, timezone

import httpx
from langchain_core.callbacks import BaseCallbackHandler

from sqai.llm import models

openrouter_generation_url = "https://openrouter.ai/api/v1/generation"

# Which model setting each step of the graph uses.
step_role = {"schema_selector": "selector", "sql_writer": "writer",
             "executor": "validator", "supervisor": "router",
             "eda": "coder"}


def now() -> str:
    """The current UTC time, to the second."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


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
            "time": now(),
            "model": output.get("model_name"),
            # The model version the provider says it served, if it says.
            "fingerprint": output.get("system_fingerprint") or None,
            "id": output.get("id"),
            "usage": output.get("token_usage"),
            # Every step should answer through a tool call.
            "tool_call": bool(getattr(message, "tool_calls", None)),
        })

    def on_llm_error(self, error, *, run_id, **kwargs):
        """Save calls that failed too, e.g. a host refusing a setting."""
        self.calls.append({
            "step": self._steps.pop(run_id, "unknown"),
            "time": now(),
            "model": None, "id": None, "usage": None,
            "error": f"{type(error).__name__}: {error}"[:500],
        })


def find_host(call_id: str) -> str | None:
    """Ask OpenRouter which host served a call; None if it cannot say yet."""
    headers = {"Authorization":
               f"Bearer {os.getenv('OPENROUTER_API_KEY', '')}"}
    # The record can take a few seconds to show up.
    for _ in range(5):
        try:
            reply = httpx.get(openrouter_generation_url, headers=headers,
                              params={"id": call_id}, timeout=30)
            if reply.status_code == 200:
                return reply.json()["data"]["provider_name"]
        except httpx.HTTPError as e:
            logging.warning("Host lookup for %s failed: %s", call_id, e)
        time.sleep(2)
    return None


def add_hosts(calls: list[dict]) -> list[dict]:
    """Add the provider and the actual host to every call record."""
    for call in calls:
        role = step_role.get(call["step"], "writer")
        # The router and coder are only set in .env when the chat agents run.
        setting = models.get(role) or os.getenv(f"SQAI_{role.upper()}_MODEL",
                                                "")
        call["provider"] = setting.split(":", 1)[0]
        # Novita and DeepSeek run their own models.
        call["host"] = call["provider"]
        # OpenRouter call ids start with "gen-". LangChain drops the host
        # from the reply, so we ask OpenRouter for it; if it cannot say, the
        # host is None and the lookup can be repeated later.
        if (call["id"] or "").startswith("gen-"):
            call["host"] = find_host(call["id"])
    return calls


def main():
    """Repeat the host lookup for calls in the given logs that lack one."""
    for path in sys.argv[1:]:
        with open(path, newline="") as f:
            rows = [json.loads(line) for line in f]
        for row in rows:
            for call in row["calls"]:
                if call["host"] is None:
                    call["host"] = find_host(call["id"])
        with open(path, "w", newline="") as f:
            f.writelines(json.dumps(row) + "\n" for row in rows)
        left = sum(c["host"] is None for r in rows for c in r["calls"])
        print(f"{path}: {left} calls still without a host")


if __name__ == "__main__":
    main()
