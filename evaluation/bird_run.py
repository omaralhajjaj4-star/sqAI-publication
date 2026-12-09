# Runs sqAI on a split of BIRD and logs every answer, e.g.
# python -m evaluation.bird_run --split tune --condition full

import argparse
import hashlib
import json
import os
import platform
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from importlib.metadata import distributions
from pathlib import Path

import openai
from langchain_core.messages import HumanMessage

from evaluation.bird_baseline import zero_shot
from evaluation.bird_data import load_split, split_files
from evaluation.bird_react import max_tool_calls, react
from evaluation.call_log import CallLog, add_hosts
from sqai.graph import sql_graph
from sqai.llm import (max_tokens, models, providers, read_setting,
                      temperature)
from sqai.state import max_attempts

results_dir = "evaluation/results"
conditions = ("full", "zero_shot", "no_validator", "react")
# These errors (bad key, no credit, unknown model) would hit every
# question, so the run stops instead of carrying on.
fatal_status = {401, 402, 403, 404}


def answer(item: dict, condition: str) -> dict:
    """Answer one question and build its log row; API errors are raised."""
    log = CallLog()
    config = {"callbacks": [log]}
    start = time.monotonic()
    if condition == "zero_shot":
        sql = zero_shot(item, config)
        fields = {"first_sql": sql, "sql": sql, "attempts": 1, "retries": 0}
    elif condition == "react":
        result = react(item, config)
        fields = {"first_sql": result["sql"], "attempts": 1, "retries": 0,
                  **result}
    else:
        # The supervisor reads the question as a chat message, like in the app.
        state = {
            "messages": [HumanMessage(content=item["question"])],
            "question": item["question"],
            "db_id": item["db_id"],
            "evidence": item["evidence"],
            "retry_count": 0,
            "use_validator": condition != "no_validator",
        }
        first_sql, final, attempts = None, {}, 0
        for update in sql_graph.stream(state, config, stream_mode="updates"):
            for node, values in update.items():
                final.update(values)
                # Each writer run is one attempt; the first answer is kept
                # for the no-retry score.
                if node == "sql_writer":
                    attempts += 1
                    if first_sql is None:
                        first_sql = values.get("sql_query") or ""
        # The supervisor turns its own API errors into a chat reply, so catch
        # them here and leave the question out of the log to be run again.
        if any(c["step"] == "supervisor" and c.get("error")
               for c in log.calls):
            raise RuntimeError("supervisor call failed")
        fields = {
            "route": final.get("route"),
            "first_sql": first_sql or "",
            "sql": final.get("sql_query") or "",
            # retry_count counts failures, so it is one too high when every
            # attempt fails; counting the writer runs avoids that.
            "attempts": attempts,
            "retries": attempts - 1,
            "tables": final.get("schema_metadata", {}).get("tables"),
            "last_error": final.get("sql_error"),
        }
    return {
        "question_id": item["question_id"],
        "db_id": item["db_id"],
        "difficulty": item["difficulty"],
        **fields,
        "seconds": round(time.monotonic() - start, 1),
        "calls": add_hosts(log.calls),
    }


def git(*args: str) -> str:
    """Run a git command in the repo and return what it prints."""
    return subprocess.run(["git", *args], capture_output=True,
                          text=True).stdout.strip()


def run_info(split: str) -> dict:
    """Everything a run needs to be rebuilt: models, date, data, libraries."""
    roles = {**models, "router": read_setting("SQAI_ROUTER_MODEL")}
    return {
        "started": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "models": roles,
        # Host pin, precision and thinking settings sent with each call.
        "provider_settings": {role: providers[setting.split(":")[0]][2]
                              for role, setting in roles.items()},
        "files_sha256": {p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
                         for p in split_files[split]},
        "python": platform.python_version(),
        # Every installed library, so the run can be rebuilt exactly.
        "packages": dict(sorted((d.metadata["Name"], d.version)
                                for d in distributions())),
    }


def main():
    """Run every question not answered yet and save the results."""
    parser = argparse.ArgumentParser(
        description="Run sqAI on a BIRD split and log every answer.")
    parser.add_argument("--split", required=True, choices=split_files)
    parser.add_argument("--condition", choices=conditions, default="full")
    parser.add_argument("--limit", type=int,
                        help="seeded random sample of this many questions")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    # Each run gets a folder named after its split, condition and writer.
    writer = models["writer"].split(":", 1)[1].split("/")[-1]
    name = f"{args.split}_{args.condition}_{writer}"
    if args.limit:
        name += f"_n{args.limit}"
    out = os.path.join(results_dir, name)
    os.makedirs(out, exist_ok=True)
    log_path = os.path.join(out, "log.jsonl")

    # Everything needed to say exactly how this run was made.
    settings = {
        "split": args.split,
        "condition": args.condition,
        "limit": args.limit,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "max_attempts": max_attempts,
        "max_tool_calls": max_tool_calls,
        "git_commit": git("rev-parse", "HEAD"),
        # True if the code had changes that were not committed yet.
        "git_dirty": bool(git("status", "--porcelain", "--", "sqai",
                              "evaluation/*.py")),
        **run_info(args.split),
    }
    manifest_path = os.path.join(out, "manifest.json")
    if os.path.exists(manifest_path):
        with open(manifest_path) as f:
            old = json.load(f)
        # Don't mix answers from different models or code in one folder.
        for key in ("models", "git_commit", "max_tokens"):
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
    questions = load_split(args.split, args.limit)
    todo = [q for q in questions if q["question_id"] not in done]
    print(f"{out}: {len(done)} done, {len(todo)} to run")

    failed = 0
    with ThreadPoolExecutor(args.workers) as pool, \
            open(log_path, "a") as log:
        futures = {pool.submit(answer, q, args.condition): q for q in todo}
        for n, future in enumerate(as_completed(futures), 1):
            qid = futures[future]["question_id"]
            try:
                row = future.result()
            except (openai.APIError, RuntimeError) as e:
                if getattr(e, "status_code", None) in fatal_status:
                    pool.shutdown(cancel_futures=True)
                    raise SystemExit(f"Stopping the run: {e}")
                # Timeouts and server errors were already retried by the
                # client; leaving the question out means the next run
                # tries it again.
                failed += 1
                print(f"[{n}/{len(todo)}] q{qid} API error, not logged: {e}")
                continue
            log.write(json.dumps(row) + "\n")
            log.flush()
            print(f"[{n}/{len(todo)}] q{qid} {row['seconds']}s")

    # Save the final SQL in the official BIRD format as well.
    with open(log_path) as f:
        rows = sorted((json.loads(line) for line in f),
                      key=lambda r: r["question_id"])
    with open(os.path.join(out, "predict.json"), "w") as f:
        json.dump({str(r["question_id"]):
                   f"{r['sql']}\t----- bird -----\t{r['db_id']}"
                   for r in rows}, f, indent=2)
    if failed:
        print(f"{failed} questions failed; run the same command again.")


if __name__ == "__main__":
    # Tracing is kept off for every run, as the plan says.
    os.environ["LANGSMITH_TRACING"] = "false"
    main()
