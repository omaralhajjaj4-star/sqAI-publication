# Runs the 50 baseline questions through the supervisor, schema selector, SQL
# writer and validator/executor (EDA and the dashboard are left out) and
# logs one row per question, once for each of the four writers. This makes
# real model calls, so it costs money; finished writers are skipped.
# Run from the repo root: python -m baseline.run_baseline
# Then build the analysis table: python -m baseline.build_dataset
# Add --no-supervisor to send every question straight to the schema
# selector; those runs go to baseline/results_no_supervisor instead.


import json
import os
import platform
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from importlib.metadata import version
import openai
from langchain_core.messages import HumanMessage
from evaluation.bird_data import load_split
from evaluation.bird_run import fatal_status, git, packages
from evaluation.call_log import CallLog, add_hosts
from sqai.chat_graph import chat_graph
from sqai.graph import sql_graph
from sqai.llm import max_tokens, models, read_setting, temperature
from sqai.state import max_attempts

# The supervisor is on unless --no-supervisor is given, so the default run
# stays as before; each condition keeps its own results folder.
no_supervisor = "--no-supervisor" in sys.argv
if no_supervisor:
    results_dir = "baseline/results_no_supervisor"
    condition = "no_supervisor"
    graph = sql_graph
else:
    results_dir = "baseline/results"
    condition = "supervisor_to_executor"
    graph = chat_graph
workers = 4
# The four writers the paper compares; the other agents' models come from .env.
writers = ["deepseek:deepseek-flash", "novita:zai-org/glm-5.3-flash",
           "novita:qwen/qwen3.8-flash",
           "openrouter_writer:google/gemma-4-31b-it"]


def answer(item: dict) -> dict:
    """Send one question through the agents and build its log row."""
    log = CallLog()
    start = time.monotonic()
    # The supervisor reads the question as a chat message, like in the app;
    # without it, the selector reads the question directly.
    state = {
        "messages": [HumanMessage(content=item["question"])],
        "question": item["question"],
        "db_id": item["db_id"],
        "evidence": item["evidence"],
        "retry_count": 0,
    }
    first_sql, final, attempts = None, {}, 0
    for update in graph.stream(state, {"callbacks": [log]},
                               stream_mode="updates"):
        for node, values in update.items():
            final.update(values)
            # Each writer run is one attempt; the first answer is kept for
            # the no-retry score.
            if node == "sql_writer":
                attempts += 1
                if first_sql is None:
                    first_sql = values.get("sql_query") or ""
        # Stop once the SQL has run, so EDA and the dashboard never start.
        if final.get("sql_result") is not None:
            break
    return {
        "question_id": item["question_id"],
        "db_id": item["db_id"],
        "difficulty": item["difficulty"],
        # With no supervisor every question goes to SQL.
        "route": "sql_question" if no_supervisor else final.get("route"),
        "first_sql": first_sql or "",
        "sql": final.get("sql_query") or "",
        "attempts": attempts,
        # No writer run at all (supervisor sent it elsewhere) is 0 retries.
        "retries": max(attempts - 1, 0),
        "last_error": final.get("sql_error"),
        "tables": (final.get("schema_metadata") or {}).get("tables"),
        "seconds": round(time.monotonic() - start, 1),
        "calls": add_hosts(log.calls),
    }


def run_writer():
    """Run every baseline question not answered yet for the .env writer."""
    # One folder per writer, so runs with different writers never mix.
    writer = models["writer"].split(":", 1)[1].split("/")[-1]
    out = os.path.join(results_dir, writer)
    os.makedirs(out, exist_ok=True)
    log_path = os.path.join(out, "log.jsonl")

    # Skip questions already in the log, so a stopped run can carry on.
    done = set()
    if os.path.exists(log_path):
        with open(log_path) as f:
            done = {json.loads(line)["question_id"] for line in f}
    todo = [q for q in load_split("baseline")
            if q["question_id"] not in done]
    print(f"{out}: {len(done)} done, {len(todo)} to run")
    # A finished writer is left alone, even if the code has moved on since.
    if not todo:
        return

    # Everything needed to say exactly how this run was made.
    settings = {
        "split": "baseline",
        "condition": condition,
        "models": {**models, "router": read_setting("SQAI_ROUTER_MODEL")},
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


def main():
    """Run the baseline once per writer, each in its own process."""
    # The models are read from .env when sqai.llm is imported, so each writer
    # gets a fresh process with SQAI_WRITER_MODEL set to it.
    if "one" in sys.argv:
        run_writer()
        return
    for writer_model in writers:
        result = subprocess.run(
            [sys.executable, "-m", "baseline.run_baseline", "one",
             *sys.argv[1:]],
            env={**os.environ, "SQAI_WRITER_MODEL": writer_model})
        # One writer failing (e.g. no credit) should not stop the others.
        if result.returncode:
            print(f"{writer_model} stopped early; run again to finish it.")


if __name__ == "__main__":
    # Tracing is kept off for every run, as the plan says.
    os.environ["LANGSMITH_TRACING"] = "false"
    main()
