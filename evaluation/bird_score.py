"""Score BIRD runs with the official execution accuracy (EX).

Usage:
    python -m evaluation.bird_score evaluation/results/<run name>
    python -m evaluation.bird_score --gold <split>

Each prediction is scored by the official BIRD `execute_model` (set
match of result rows, 30 s timeout). A run prints EX by difficulty for
the final SQL and the first attempt, plus tokens per question by step,
and writes score.json into the run folder. --gold scores the gold SQL
against itself, so gold queries that fail on this machine are known.
"""

import argparse
import json
import os
import stat
from collections import defaultdict
from multiprocessing import Pool

from evaluation.bird_data import load_split, read_json
from evaluation.official.evaluation import execute_model
from sqai.database import QUERY_TIMEOUT_S, db_path

RESULTS_DIR = "evaluation/results"
# One worker, the official default: parallel queries slow each other
# down and push slow gold queries past the timeout.
SCORE_WORKERS = 1
# Print order for the difficulty groups of dev and of train.
GROUPS = ("simple", "moderate", "challenging",
          "level 1", "level 2", "level 3", "total")
WRITE_BITS = stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH


def execution_accuracy(rows: list[dict], gold: dict, key: str) -> list[int]:
    """Return 1/0 per row for the SQL stored under `key`."""
    # The official scorer opens files read-write, so remove write
    # permission first: a predicted DROP or DELETE cannot change the data.
    for path in {db_path(row["db_id"]) for row in rows}:
        os.chmod(path, os.stat(path).st_mode & ~WRITE_BITS)
    jobs = [(row[key], gold[row["question_id"]], db_path(row["db_id"]), i,
             QUERY_TIMEOUT_S) for i, row in enumerate(rows)]
    with Pool(SCORE_WORKERS) as pool:
        results = pool.starmap(execute_model, jobs)
    return [r["res"] for r in sorted(results, key=lambda r: r["sql_idx"])]


def by_difficulty(rows: list[dict], scores: list[int]) -> dict:
    """Return EX (%) and count per difficulty group and overall."""
    groups = defaultdict(list)
    for row, score in zip(rows, scores):
        groups[row["difficulty"]].append(score)
        groups["total"].append(score)
    return {name: {"n": len(s), "ex": round(100 * sum(s) / len(s), 2)}
            for name, s in groups.items()}


def print_ex(name: str, result: dict):
    """Print one EX line in a fixed group order."""
    cells = [f"{g} {result[g]['ex']}% (n={result[g]['n']})"
             for g in GROUPS if g in result]
    print(f"{name:14} " + " | ".join(cells))


def main():
    """Score a run folder, or check the gold SQL of a split."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run", nargs="?", help="run folder to score")
    parser.add_argument("--gold", help="split whose gold SQL to check")
    args = parser.parse_args()

    if args.gold:
        # Gold against gold: a failure here is a broken or slow gold query.
        questions = load_split(args.gold)
        gold = {q["question_id"]: q["SQL"] for q in questions}
        scores = execution_accuracy(questions, gold, "SQL")
        failing = [q["question_id"]
                   for q, s in zip(questions, scores) if not s]
        with open(os.path.join(RESULTS_DIR,
                               f"gold_check_{args.gold}.json"), "w") as f:
            json.dump({"split": args.gold, "n": len(questions),
                       "failing": failing}, f, indent=2)
        print(f"{len(failing)} of {len(questions)} gold queries fail: "
              f"{failing}")
        return
    if not args.run:
        parser.error("give a run folder or --gold <split>")

    log_path = os.path.join(args.run, "log.jsonl")
    if not os.path.isfile(log_path):
        raise SystemExit(f"No log.jsonl in {args.run}; run bird_run first.")
    with open(log_path) as f:
        rows = sorted((json.loads(line) for line in f),
                      key=lambda r: r["question_id"])
    split = read_json(os.path.join(args.run, "manifest.json"))["split"]
    gold = {q["question_id"]: q["SQL"] for q in load_split(split)}
    final = execution_accuracy(rows, gold, "sql")
    first = execution_accuracy(rows, gold, "first_sql")

    # Mean tokens (and OpenRouter cost) per question, by pipeline step.
    totals = defaultdict(lambda: defaultdict(float))
    for row in rows:
        for call in row["calls"]:
            usage = call.get("usage") or {}
            step = totals[call["step"]]
            step["calls"] += 1
            step["errors"] += "error" in call
            step["no_tool_call"] += not call.get("tool_call", True)
            step["input"] += usage.get("prompt_tokens", 0)
            step["output"] += usage.get("completion_tokens", 0)
            details = usage.get("completion_tokens_details") or {}
            step["reasoning"] += details.get("reasoning_tokens") or 0
            # Only OpenRouter reports cost; others are priced by hand.
            step["openrouter_usd"] += usage.get("cost") or 0

    report = {
        "final": by_difficulty(rows, final),
        "first_attempt": by_difficulty(rows, first),
        "usage_per_question": {
            step: {k: round(v / len(rows), 6) for k, v in t.items()}
            for step, t in totals.items()},
        "per_question": [
            {"question_id": r["question_id"], "ex": f, "ex_first": s}
            for r, f, s in zip(rows, final, first)],
    }
    with open(os.path.join(args.run, "score.json"), "w") as f:
        json.dump(report, f, indent=2)
    print_ex("final", report["final"])
    print_ex("first_attempt", report["first_attempt"])
    print(json.dumps(report["usage_per_question"], indent=2))


if __name__ == "__main__":
    main()
