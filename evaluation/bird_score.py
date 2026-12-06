"""Score a BIRD run with the official execution accuracy (EX).

Usage:
    python -m evaluation.bird_score evaluation/results/<run name>

Each prediction is scored by the official BIRD `execute_model` (set
match of result rows, 30 s timeout). Prints EX by difficulty for the
final SQL and the first attempt, plus tokens per question by step, and
writes score.json into the run folder.
"""

import json
import os
import sys
from collections import defaultdict
from multiprocessing import Pool

from evaluation.official.evaluation import execute_model
from sqai.database import QUERY_TIMEOUT_S, db_path

DEV_JSON = "data/bird/dev_20240627/dev.json"
LEVELS = ("simple", "moderate", "challenging")


def execution_accuracy(rows: list[dict], gold: dict, key: str) -> list[int]:
    """Return 1/0 per row for the SQL stored under `key`."""
    jobs = [(row[key], gold[row["question_id"]], db_path(row["db_id"]), i,
             QUERY_TIMEOUT_S) for i, row in enumerate(rows)]
    with Pool() as pool:
        results = pool.starmap(execute_model, jobs)
    return [r["res"] for r in sorted(results, key=lambda r: r["sql_idx"])]


def by_difficulty(rows: list[dict], scores: list[int]) -> dict:
    """Return EX (%) and count per difficulty and overall."""
    groups = defaultdict(list)
    for row, score in zip(rows, scores):
        groups[row["difficulty"]].append(score)
        groups["total"].append(score)
    return {level: {"n": len(s), "ex": round(100 * sum(s) / len(s), 2)}
            for level, s in groups.items() if s}


def usage_per_question(rows: list[dict]) -> dict:
    """Return mean tokens (and OpenRouter cost) per question by step."""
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
    return {step: {k: round(v / len(rows), 6) for k, v in t.items()}
            for step, t in totals.items()}


def main():
    out = sys.argv[1]
    with open(os.path.join(out, "log.jsonl")) as f:
        rows = sorted((json.loads(line) for line in f),
                      key=lambda r: r["question_id"])
    with open(DEV_JSON) as f:
        gold = {q["question_id"]: q["SQL"] for q in json.load(f)}

    final = execution_accuracy(rows, gold, "sql")
    first = execution_accuracy(rows, gold, "first_sql")
    report = {
        "final": by_difficulty(rows, final),
        "first_attempt": by_difficulty(rows, first),
        "usage_per_question": usage_per_question(rows),
        "per_question": [
            {"question_id": r["question_id"], "ex": f, "ex_first": s}
            for r, f, s in zip(rows, final, first)],
    }
    with open(os.path.join(out, "score.json"), "w") as f:
        json.dump(report, f, indent=2)

    for name in ("final", "first_attempt"):
        cells = [f"{lvl} {v['ex']}% (n={v['n']})"
                 for lvl in (*LEVELS, "total")
                 if (v := report[name].get(lvl))]
        print(f"{name:14} " + " | ".join(cells))
    print(json.dumps(report["usage_per_question"], indent=2))


if __name__ == "__main__":
    main()
