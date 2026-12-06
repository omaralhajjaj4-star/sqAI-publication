"""Run sqAI on BIRD questions and log every answer.

Usage:
    python -m evaluation.bird_run --split tune --condition full

Writes to evaluation/results/<run name>/:
    manifest.json     settings needed to reproduce the run
    log.jsonl         one row per question (resumable after a crash)
    predict.json      final SQL in the official BIRD format
A question whose API call fails is not logged, so re-running the same
command retries it. A bad key, missing credit or unknown model stops
the whole run instead.
"""

import argparse
import hashlib
import json
import os
import platform
import random
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from importlib.metadata import version
from pathlib import Path

import openai

from evaluation.bird_baseline import zero_shot
from evaluation.bird_data import SPLIT_FILES, load_split
from evaluation.call_log import CallLog, add_hosts
from sqai.graph import sql_graph
from sqai.llm import MAX_TOKENS, MODELS, TEMPERATURE
from sqai.sql_agents import MAX_ATTEMPTS

RESULTS_DIR = "evaluation/results"
CONDITIONS = ("full", "zero_shot", "no_selector", "no_validator")
# Package versions written into every manifest.
PACKAGES = ("langchain", "langchain-core", "langchain-openai",
            "langchain-community", "langgraph", "openai", "SQLAlchemy")
# HTTP codes that will fail for every question, so the run stops.
FATAL_STATUS = {401, 402, 403, 404}


def answer(item: dict, condition: str) -> dict:
    """Answer one question and return its log row; API errors propagate."""
    log = CallLog()
    config = {"callbacks": [log]}
    start = time.monotonic()
    if condition == "zero_shot":
        sql = zero_shot(item, config)
        fields = {"first_sql": sql, "sql": sql, "retries": 0}
    else:
        state = {
            "question": item["question"],
            "db_id": item["db_id"],
            "evidence": item["evidence"],
            "retry_count": 0,
            "use_selector": condition != "no_selector",
            "use_validator": condition != "no_validator",
        }
        first_sql, final = None, {}
        for update in sql_graph.stream(state, config, stream_mode="updates"):
            for node, values in update.items():
                final.update(values)
                # The first writer output is the "no retry" answer.
                if node == "sql_writer" and first_sql is None:
                    first_sql = values.get("sql_query") or ""
        fields = {
            "first_sql": first_sql or "",
            "sql": final.get("sql_query") or "",
            "retries": final.get("retry_count", 0),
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
    """Return the output of a git command run in the repo."""
    return subprocess.run(["git", *args], capture_output=True,
                          text=True).stdout.strip()


def main():
    """Parse the arguments, run the pending questions and save the log."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--split", required=True, choices=SPLIT_FILES)
    parser.add_argument("--condition", choices=CONDITIONS, default="full")
    parser.add_argument("--limit", type=int,
                        help="seeded random sample of this many questions")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    # Name the run after its split, condition, writer and sample size.
    writer = MODELS["writer"].split(":", 1)[1].split("/")[-1]
    name = f"{args.split}_{args.condition}_{writer}"
    if args.limit:
        name += f"_n{args.limit}"
    out = os.path.join(RESULTS_DIR, name)
    os.makedirs(out, exist_ok=True)
    log_path = os.path.join(out, "log.jsonl")

    settings = {
        "split": args.split,
        "condition": args.condition,
        "limit": args.limit,
        "models": MODELS,
        "temperature": TEMPERATURE,
        "max_tokens": MAX_TOKENS,
        "max_attempts": MAX_ATTEMPTS,
        "files_sha256": {p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
                         for p in SPLIT_FILES[args.split]},
        "git_commit": git("rev-parse", "HEAD"),
        # Uncommitted changes mean the commit alone cannot rebuild the run.
        "git_dirty": bool(git("status", "--porcelain", "--", "sqai",
                              "evaluation/*.py")),
        "python": platform.python_version(),
        "packages": {p: version(p) for p in PACKAGES},
    }
    manifest_path = os.path.join(out, "manifest.json")
    if os.path.exists(manifest_path):
        with open(manifest_path) as f:
            old = json.load(f)
        # Refuse to mix two model or code set-ups in one run folder.
        for key in ("models", "git_commit", "max_tokens"):
            if old[key] != settings[key]:
                raise SystemExit(f"{out} was run with a different {key}; "
                                 "move it aside to start again.")
    else:
        with open(manifest_path, "w") as f:
            json.dump(settings, f, indent=2)

    # Resume: skip questions already in the log.
    done = set()
    if os.path.exists(log_path):
        with open(log_path) as f:
            done = {json.loads(line)["question_id"] for line in f}
    questions = load_split(args.split)
    if args.limit:
        # Seeded sample so a pilot covers several databases.
        questions = random.Random(42).sample(questions, args.limit)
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
            except openai.APIError as e:
                # A bad key, no credit or unknown model fails every question.
                if getattr(e, "status_code", None) in FATAL_STATUS:
                    pool.shutdown(cancel_futures=True)
                    raise SystemExit(f"Stopping the run: {e}")
                # Anything else (timeout, 5xx, rate limit) already went
                # through the client's retries; the next run retries it.
                failed += 1
                print(f"[{n}/{len(todo)}] q{qid} API error, not logged: {e}")
                continue
            log.write(json.dumps(row) + "\n")
            log.flush()
            print(f"[{n}/{len(todo)}] q{qid} {row['seconds']}s")

    # Write predict.json in the official BIRD format.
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
    # The plan keeps LangSmith tracing off for every run.
    os.environ["LANGSMITH_TRACING"] = "false"
    main()
