# Runs the 50 baseline questions through every agent except the dashboard
# (supervisor, schema selector, SQL writer, validator and executor, EDA) and
# logs one row per question. This makes real model calls, so it costs money.
# Run from the repo root: python -m baseline.run_baseline
# Then build the analysis table: python -m baseline.build_dataset


import json
import os
import platform
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from importlib.metadata import version
import openai
from langchain_core.messages import HumanMessage
from langgraph.graph import END, START, StateGraph
from evaluation.bird_data import load_split
from evaluation.bird_run import fatal_status, git, packages
from evaluation.call_log import CallLog, add_hosts
from sqai.eda_agent import eda_node
from sqai.llm import max_tokens, models, read_setting, temperature
from sqai.sql_agents import (executor_node, route_after_executor,
                             schema_selector_node, sql_writer_node)
from sqai.state import AgentState, max_attempts
from sqai.supervisor import route_from_supervisor, supervisor_node

results_dir = "baseline/results"
workers = 4

# The chat graph without the dashboard: EDA is always the last step.
builder = StateGraph(AgentState)
builder.add_node("supervisor", supervisor_node)
builder.add_node("schema_selector", schema_selector_node)
builder.add_node("sql_writer", sql_writer_node)
builder.add_node("executor", executor_node)
builder.add_node("eda", eda_node)
builder.add_edge(START, "supervisor")
# A question the supervisor does not send on gets no SQL, so it scores 0.
builder.add_conditional_edges(
    "supervisor",
    route_from_supervisor,
    {"sql_question": "schema_selector",
     "needs_clarification": END,
     "conversational": END},
)
builder.add_edge("schema_selector", "sql_writer")
builder.add_edge("sql_writer", "executor")
builder.add_conditional_edges(
    "executor",
    route_after_executor,
    {"retry": "sql_writer", "success": "eda", "end": END},
)
builder.add_edge("eda", END)
baseline_graph = builder.compile()


def answer(item: dict) -> dict:
    """Send one question through the agents and build its log row."""
    log = CallLog()
    start = time.monotonic()
    # The supervisor reads the question as a chat message, like in the app.
    state = {
        "messages": [HumanMessage(content=item["question"])],
        "db_id": item["db_id"],
        "evidence": item["evidence"],
        "retry_count": 0,
    }
    first_sql, final, attempts = None, {}, 0
    eda_status, eda_reply = "not_run", ""
    for update in baseline_graph.stream(state, {"callbacks": [log]},
                                        stream_mode="updates"):
        for node, values in update.items():
            final.update(values)
            # Each writer run is one attempt; the first answer is kept for
            # the no-retry score.
            if node == "sql_writer":
                attempts += 1
                if first_sql is None:
                    first_sql = values.get("sql_query") or ""
            # EDA only runs once the SQL has passed the checks and run.
            if node == "eda":
                eda_ok = values.get("eda_summary") is not None
                eda_status = "ok" if eda_ok else "failed"
                eda_reply = values["messages"][-1].content
    return {
        "question_id": item["question_id"],
        "db_id": item["db_id"],
        "difficulty": item["difficulty"],
        "route": final.get("route"),
        "first_sql": first_sql or "",
        "sql": final.get("sql_query") or "",
        "attempts": attempts,
        # No writer run at all (supervisor sent it elsewhere) is 0 retries.
        "retries": max(attempts - 1, 0),
        "last_error": final.get("sql_error"),
        "tables": (final.get("schema_metadata") or {}).get("tables"),
        "eda_status": eda_status,
        "eda_reply": eda_reply,
        "seconds": round(time.monotonic() - start, 1),
        "calls": add_hosts(log.calls),
    }


def main():
    """Run every baseline question not answered yet and save the log."""
    # One folder per writer, so runs with different writers never mix.
    writer = models["writer"].split(":", 1)[1].split("/")[-1]
    out = os.path.join(results_dir, writer)
    os.makedirs(out, exist_ok=True)
    log_path = os.path.join(out, "log.jsonl")

    # Everything needed to say exactly how this run was made.
    settings = {
        "split": "baseline",
        "condition": "all_agents_no_dashboard",
        "models": {**models,
                   "router": read_setting("SQAI_ROUTER_MODEL"),
                   "coder": read_setting("SQAI_CODER_MODEL")},
        "temperature": temperature,
        "max_tokens": max_tokens,
        "max_attempts": max_attempts,
        "git_commit": git("rev-parse", "HEAD"),
        # True if the code had changes that were not committed yet.
        "git_dirty": bool(git("status", "--porcelain", "--", "sqai",
                              "evaluation/*.py", "baseline/*.py")),
        "python": platform.python_version(),
        "packages": {p: version(p) for p in packages},
    }
    manifest_path = os.path.join(out, "manifest.json")
    if os.path.exists(manifest_path):
        with open(manifest_path) as f:
            old = json.load(f)
        # Don't mix answers from different models or code in one folder.
        for key in ("models", "git_commit", "max_attempts"):
            if old[key] != settings[key]:
                raise SystemExit(f"{out} was run with a different {key}; "
                                 "move it aside to start again.")
    else:
        with open(manifest_path, "w") as f:
            json.dump(settings, f, indent=2)

    # Skip questions already in the log, so a stopped run can carry on.
    done = set()
    if os.path.exists(log_path):
        with open(log_path) as f:
            done = {json.loads(line)["question_id"] for line in f}
    todo = [q for q in load_split("baseline")
            if q["question_id"] not in done]
    print(f"{out}: {len(done)} done, {len(todo)} to run")

    failed = 0
    with ThreadPoolExecutor(workers) as pool, open(log_path, "a") as log:
        futures = {pool.submit(answer, q): q for q in todo}
        for n, future in enumerate(as_completed(futures), 1):
            qid = futures[future]["question_id"]
            try:
                row = future.result()
            except openai.APIError as e:
                if getattr(e, "status_code", None) in fatal_status:
                    pool.shutdown(cancel_futures=True)
                    raise SystemExit(f"Stopping the run: {e}")
                # Left out of the log, so the next run tries it again.
                failed += 1
                print(f"[{n}/{len(todo)}] q{qid} API error, not logged: {e}")
                continue
            log.write(json.dumps(row) + "\n")
            log.flush()
            print(f"[{n}/{len(todo)}] q{qid} {row['seconds']}s")
    if failed:
        print(f"{failed} questions failed; run the same command again.")


if __name__ == "__main__":
    # Tracing is kept off for every run, as the plan says.
    os.environ["LANGSMITH_TRACING"] = "false"
    main()
