"""Run sqAI on BIRD dev questions and log every answer.

Usage:
    python -m evaluation.bird_run --condition full --limit 20

Writes to evaluation/results/<run name>/:
    manifest.json     settings needed to reproduce the run
    log.jsonl         one row per question (resumable after a crash)
    predict_dev.json  final SQL in the official BIRD format
"""

import argparse
import hashlib
import json
import os
import random
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from langchain_core.messages import HumanMessage

from evaluation.bird_baseline import zero_shot
from evaluation.call_log import CallLog, add_hosts
from sqai.database import DB_ROOT
from sqai.graph import sql_graph
from sqai.llm import MODELS
from sqai.sql_agents import MAX_RETRIES

DEV_JSON = "data/bird/dev_20240627/dev.json"
RESULTS_DIR = "evaluation/results"
CONDITIONS = ("full", "zero_shot", "no_selector", "no_validator")


def run_graph(item: dict, condition: str, config: dict) -> dict:
    """Answer one question with the pipeline; return the SQL fields."""
    state = {
        "messages": [HumanMessage(content=item["question"])],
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
    return {
        "first_sql": first_sql or "",
        "sql": final.get("sql_query") or "",
        "retries": final.get("retry_count", 0),
        "tables": (final.get("schema_metadata") or {}).get("tables"),
        "last_error": final.get("sql_error"),
    }


def answer(item: dict, condition: str) -> dict:
    """Answer one question and return its log row; never raises."""
    log = CallLog()
    config = {"callbacks": [log]}
    start = time.monotonic()
    try:
        if condition == "zero_shot":
            sql = zero_shot(item, config)
            fields = {"first_sql": sql, "sql": sql, "retries": 0}
        else:
            fields = run_graph(item, condition, config)
    except Exception as e:
        fields = {"first_sql": "", "sql": "",
                  "crash": f"{type(e).__name__}: {e}"}
    return {
        "question_id": item["question_id"],
        "db_id": item["db_id"],
        "difficulty": item["difficulty"],
        **fields,
        "seconds": round(time.monotonic() - start, 1),
        "calls": add_hosts(log.calls),
    }


def pick_questions(args) -> list[dict]:
    """Return the dev questions this run covers."""
    with open(DEV_JSON) as f:
        questions = json.load(f)
    if args.ids:
        with open(args.ids) as f:
            wanted = set(json.load(f))
        questions = [q for q in questions if q["question_id"] in wanted]
    if args.limit:
        # Seeded sample so a pilot covers several databases.
        questions = random.Random(42).sample(questions, args.limit)
    return sorted(questions, key=lambda q: q["question_id"])


def manifest(args) -> dict:
    """Return the settings that define this run."""
    with open(DEV_JSON, "rb") as f:
        dev_hash = hashlib.sha256(f.read()).hexdigest()
    commit = subprocess.run(["git", "rev-parse", "HEAD"],
                            capture_output=True, text=True).stdout.strip()
    return {
        "condition": args.condition,
        "models": MODELS,
        "temperature": 0,
        "max_retries": MAX_RETRIES,
        "dev_json_sha256": dev_hash,
        "db_root": DB_ROOT,
        "limit": args.limit,
        "ids": args.ids,
        "git_commit": commit,
    }


def run_dir(args) -> str:
    """Name the run after its condition, writer and question set."""
    writer = MODELS["writer"].split(":", 1)[1].split("/")[-1]
    name = f"{args.condition}_{writer}"
    if args.ids:
        name += "_" + os.path.splitext(os.path.basename(args.ids))[0]
    if args.limit:
        name += f"_n{args.limit}"
    return os.path.join(RESULTS_DIR, name)


def write_predictions(out: str):
    """Write predict_dev.json in the official BIRD format."""
    with open(os.path.join(out, "log.jsonl")) as f:
        rows = sorted((json.loads(line) for line in f),
                      key=lambda r: r["question_id"])
    predictions = {
        str(r["question_id"]): f"{r['sql']}\t----- bird -----\t{r['db_id']}"
        for r in rows}
    with open(os.path.join(out, "predict_dev.json"), "w") as f:
        json.dump(predictions, f, indent=2)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--condition", choices=CONDITIONS, default="full")
    parser.add_argument("--limit", type=int,
                        help="seeded random sample of this many questions")
    parser.add_argument("--ids", help="JSON list of question_ids to run")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    out = run_dir(args)
    os.makedirs(out, exist_ok=True)
    manifest_path = os.path.join(out, "manifest.json")
    settings = manifest(args)
    if os.path.exists(manifest_path):
        # Refuse to mix two model set-ups in one run folder.
        with open(manifest_path) as f:
            if json.load(f)["models"] != settings["models"]:
                raise SystemExit(f"{out} was run with other models.")
    else:
        with open(manifest_path, "w") as f:
            json.dump(settings, f, indent=2)

    # Resume: skip questions already in the log.
    log_path = os.path.join(out, "log.jsonl")
    done = set()
    if os.path.exists(log_path):
        with open(log_path) as f:
            done = {json.loads(line)["question_id"] for line in f}
    todo = [q for q in pick_questions(args) if q["question_id"] not in done]
    print(f"{out}: {len(done)} done, {len(todo)} to run")

    with ThreadPoolExecutor(args.workers) as pool, \
            open(log_path, "a") as log:
        futures = [pool.submit(answer, q, args.condition) for q in todo]
        for n, future in enumerate(as_completed(futures), 1):
            row = future.result()
            log.write(json.dumps(row) + "\n")
            log.flush()
            print(f"[{n}/{len(todo)}] q{row['question_id']} "
                  f"{row['seconds']}s")

    write_predictions(out)


if __name__ == "__main__":
    main()
