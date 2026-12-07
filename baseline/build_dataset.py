# Turns a baseline run's log into one table to analyse: one row per question
# with its scores, retries, the gold answer and ours. No model calls; it only
# runs SQL on the local databases, so it is free to re-run.
# Run from the repo root: python -m baseline.build_dataset
# (add a writer folder name, e.g. deepseek-flash, if there is more than one)


import argparse
import csv
import json
import os
import sqlite3
from collections import Counter, defaultdict

from evaluation.bird_data import load_split
from evaluation.bird_score import execution_accuracy
from sqai.database import run_query

results_dir = "baseline/results"
# Enough rows to see what went wrong without making the table unreadable.
rows_shown = 20

# Short numbers first so the table is easy to sort and filter; long text
# goes last.
columns = [
    "question_id", "db_id", "level",
    "ex", "ex_first", "outcome", "jaccard", "jaccard_first",
    "route", "attempts", "retries", "last_error", "eda_status",
    "gold_row_count", "pred_row_count",
    "calls", "input_tokens", "output_tokens", "seconds",
    "condition", "writer",
    "tables", "question", "evidence", "gold_sql", "first_sql", "final_sql",
    "gold_rows", "pred_rows", "eda_reply",
]

# What happened between the first try and the final answer.
outcomes = {(1, 1): "right_first", (0, 1): "recovered",
            (1, 0): "lost", (0, 0): "wrong_throughout"}


def fetch_rows(sql: str, db_id: str) -> list[tuple] | None:
    """Run a query and return its rows, or None if it fails or is empty."""
    if not sql.strip():
        return None
    try:
        return run_query(sql, db_id)
    except (sqlite3.Error, sqlite3.Warning):
        return None


def jaccard(gold: list[tuple] | None, pred: list[tuple] | None) -> float:
    """Share of rows the two results have in common, from 0 to 1."""
    # A query that failed has no rows to share.
    if gold is None or pred is None:
        return 0.0
    gold, pred = set(gold), set(pred)
    # Two empty results are the same answer, as EX also counts them.
    if not gold | pred:
        return 1.0
    return round(len(gold & pred) / len(gold | pred), 4)


def main():
    """Score a baseline run and save it as dataset.csv in its folder."""
    parser = argparse.ArgumentParser(
        description="Build the analysis table for a baseline run.")
    parser.add_argument("writer", nargs="?",
                        help="writer folder in baseline/results")
    args = parser.parse_args()
    writer = args.writer or sorted(os.listdir(results_dir))[0]
    out = os.path.join(results_dir, writer)

    with open(os.path.join(out, "manifest.json")) as f:
        manifest = json.load(f)
    with open(os.path.join(out, "log.jsonl")) as f:
        log = sorted((json.loads(line) for line in f),
                     key=lambda r: r["question_id"])
    # The gold SQL and the evidence come from BIRD's train.json.
    questions = {q["question_id"]: q for q in load_split("baseline")}
    gold = {qid: q["SQL"] for qid, q in questions.items()}

    # EX comes from BIRD's own scorer, for the final and the first SQL.
    ex = execution_accuracy(log, gold, "sql")
    ex_first = execution_accuracy(log, gold, "first_sql")

    table = []
    for row, score, score_first in zip(log, ex, ex_first):
        q = questions[row["question_id"]]
        gold_rows = fetch_rows(q["SQL"], row["db_id"])
        pred_rows = fetch_rows(row["sql"], row["db_id"])
        first_rows = fetch_rows(row["first_sql"], row["db_id"])
        usage = [call.get("usage") or {} for call in row["calls"]]
        table.append({
            "question_id": row["question_id"],
            "db_id": row["db_id"],
            "level": int(row["difficulty"].split()[-1]),
            "ex": score,
            "ex_first": score_first,
            "outcome": outcomes[(score_first, score)],
            "jaccard": jaccard(gold_rows, pred_rows),
            "jaccard_first": jaccard(gold_rows, first_rows),
            "route": row["route"],
            "attempts": row["attempts"],
            "retries": row["retries"],
            "last_error": row["last_error"] or "",
            "eda_status": row["eda_status"],
            # Empty means the query failed, not that it returned no rows.
            "gold_row_count": "" if gold_rows is None else len(gold_rows),
            "pred_row_count": "" if pred_rows is None else len(pred_rows),
            "calls": len(row["calls"]),
            "input_tokens": sum(u.get("prompt_tokens", 0) for u in usage),
            "output_tokens": sum(u.get("completion_tokens", 0)
                                 for u in usage),
            "seconds": row["seconds"],
            "condition": manifest["condition"],
            "writer": writer,
            "tables": json.dumps(row["tables"]),
            "question": q["question"],
            "evidence": q["evidence"],
            "gold_sql": q["SQL"],
            "first_sql": row["first_sql"],
            "final_sql": row["sql"],
            # default=str copes with the odd binary value in a cell.
            "gold_rows": json.dumps((gold_rows or [])[:rows_shown],
                                    default=str),
            "pred_rows": json.dumps((pred_rows or [])[:rows_shown],
                                    default=str),
            "eda_reply": row["eda_reply"],
        })

    dataset_path = os.path.join(out, "dataset.csv")
    with open(dataset_path, "w", newline="", encoding="utf-8") as f:
        writer_csv = csv.DictWriter(f, fieldnames=columns)
        writer_csv.writeheader()
        writer_csv.writerows(table)

    # A short summary by level, so the run can be checked at a glance.
    by_level = defaultdict(list)
    for r in table:
        by_level[f"level {r['level']}"].append(r)
        by_level["total"].append(r)
    for name in ("level 1", "level 2", "level 3", "total"):
        group = by_level[name]
        n = len(group)
        if not n:
            continue
        print(f"{name:8} n={n:3}  "
              f"EX {100 * sum(r['ex'] for r in group) / n:5.1f}%  "
              f"first {100 * sum(r['ex_first'] for r in group) / n:5.1f}%  "
              f"Jaccard {sum(r['jaccard'] for r in group) / n:.3f}")
    print("Outcomes:", dict(Counter(r["outcome"] for r in table)))
    print("Supervisor routes:", dict(Counter(r["route"] for r in table)))
    print("EDA:", dict(Counter(r["eda_status"] for r in table)))
    print(f"Saved {len(table)} rows to {dataset_path}")


if __name__ == "__main__":
    main()
