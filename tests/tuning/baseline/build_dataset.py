# Turns every model's baseline log into one table to analyse: one row per
# question and model, with its scores, retries, the gold answer and ours.
# No model calls; it only runs SQL on the local databases, so it is free to
# re-run. Run from the repo root:
# python -m tests.tuning.baseline.build_dataset
# For the no-supervisor run add its folder:
# python -m tests.tuning.baseline.build_dataset \
#     results/tuning/baseline_no_supervisor


import csv
import json
import os
import sqlite3
import sys
from collections import Counter, defaultdict

from evaluation.bird_data import check_complete, load_split
from evaluation.bird_score import execution_accuracy
from evaluation.official.soft_f1 import calculate_f1_score
from sqai.database import run_query

# Each condition has its own folder; the no-supervisor table gets its own
# name so the two files are never mixed up.
results_dir = sys.argv[1] if len(sys.argv) > 1 else "results/tuning/baseline"
dataset_name = ("no_supervisor_dataset.csv" if "no_supervisor" in results_dir
                else "dataset.csv")
dataset_path = os.path.join(results_dir, dataset_name)
# Enough rows to see what went wrong without making the table unreadable.
rows_shown = 20

# Short numbers first so the table is easy to sort and filter; long text
# goes last.
columns = [
    "model", "question_id", "db_id", "level",
    "ex", "ex_first", "outcome", "soft_f1", "soft_f1_first",
    "route", "attempts", "retries", "last_error",
    "gold_row_count", "pred_row_count", "first_row_count",
    "calls", "input_tokens", "output_tokens",
    "supervisor_tokens", "selector_tokens", "writer_tokens",
    "validator_tokens", "seconds",
    "condition",
    "tables", "question", "evidence", "gold_sql", "first_sql", "final_sql",
    "gold_rows", "pred_rows",
]

# What happened between the first try and the final answer.
outcomes = {(1, 1): "right_first", (0, 1): "recovered",
            (1, 0): "lost", (0, 0): "wrong_throughout"}

# The agent behind each logged step, for the tokens-per-agent columns.
agents = {"supervisor": "supervisor", "schema_selector": "selector",
          "sql_writer": "writer", "executor": "validator"}
# Dev labels its difficulty in words; the train splits use "level 1" to 3.
dev_levels = {"simple": 1, "moderate": 2, "challenging": 3}


def fetch_rows(sql: str, db_id: str) -> list[tuple] | None:
    """Run a query and return its rows, or None if it fails."""
    if not sql.strip():
        return None
    try:
        return run_query(sql, db_id)
    except (sqlite3.Error, sqlite3.Warning):
        return None


def soft_f1(gold: list[tuple] | None, pred: list[tuple] | None) -> float:
    """BIRD's Soft F1 (partial credit cell by cell), from 0 to 1."""
    # A failed query scores 0, as in the official script.
    if gold is None or pred is None:
        return 0.0
    return round(calculate_f1_score(pred, gold), 4)


def build_rows(model: str, questions: dict) -> list[dict]:
    """Score one model's run and return its rows of the table."""
    out = os.path.join(results_dir, model)
    with open(os.path.join(out, "manifest.json")) as f:
        manifest = json.load(f)
    with open(os.path.join(out, "log.jsonl")) as f:
        log = sorted((json.loads(line) for line in f),
                     key=lambda r: r["question_id"])
    # A missing row would quietly score over fewer questions.
    check_complete(log, list(questions.values()))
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
        # The first DeepSeek run still had EDA; its calls are left out so the
        # cost compares fairly across models.
        calls = [c for c in row["calls"] if c["step"] != "eda"]
        usage = [call.get("usage") or {} for call in calls]
        table.append({
            "model": model,
            "question_id": row["question_id"],
            "db_id": row["db_id"],
            "level": (dev_levels.get(row["difficulty"])
                      or int(row["difficulty"].split()[-1])),
            "ex": score,
            "ex_first": score_first,
            "outcome": outcomes[(score_first, score)],
            "soft_f1": soft_f1(gold_rows, pred_rows),
            "soft_f1_first": soft_f1(gold_rows, first_rows),
            "route": row["route"],
            "attempts": row["attempts"],
            "retries": row["retries"],
            "last_error": row["last_error"] or "",
            # Empty means the query failed, not that it returned no rows.
            "gold_row_count": "" if gold_rows is None else len(gold_rows),
            "pred_row_count": "" if pred_rows is None else len(pred_rows),
            # Blank here tells a first query that crashed from one the
            # validator read and sent back.
            "first_row_count": "" if first_rows is None else len(first_rows),
            "calls": len(calls),
            "input_tokens": sum(u.get("prompt_tokens", 0) for u in usage),
            "output_tokens": sum(u.get("completion_tokens", 0)
                                 for u in usage),
            # Input plus output tokens of each agent, summed over its calls.
            **{f"{agent}_tokens": sum(
                u.get("prompt_tokens", 0) + u.get("completion_tokens", 0)
                for c, u in zip(calls, usage)
                if agents.get(c["step"]) == agent)
               for agent in agents.values()},
            "seconds": row["seconds"],
            "condition": manifest["condition"],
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
        })
    return table


def summarise(model: str, table: list[dict]):
    """Print one model's scores by level, to check the run at a glance."""
    print(model)
    by_level = defaultdict(list)
    for r in table:
        by_level[f"level {r['level']}"].append(r)
        by_level["total"].append(r)
    for name in ("level 1", "level 2", "level 3", "total"):
        group = by_level[name]
        n = len(group)
        if not n:
            continue
        print(f"  {name:8} n={n:3}  "
              f"EX {100 * sum(r['ex'] for r in group) / n:5.1f}%  "
              f"first {100 * sum(r['ex_first'] for r in group) / n:5.1f}%  "
              f"Soft F1 {sum(r['soft_f1'] for r in group) / n:.3f}")
    print("  Outcomes:", dict(Counter(r["outcome"] for r in table)))
    print("  Supervisor routes:", dict(Counter(r["route"] for r in table)))


def main():
    """Score every model's run and save them all in one table."""
    # The gold SQL and the evidence come from BIRD's train.json.
    questions = {q["question_id"]: q for q in load_split("baseline")}
    # Every model folder that has a log, in a fixed order.
    models = sorted(w for w in os.listdir(results_dir) if os.path.isfile(
        os.path.join(results_dir, w, "log.jsonl")))
    table = []
    for model in models:
        rows = build_rows(model, questions)
        summarise(model, rows)
        table += rows

    with open(dataset_path, "w", newline="", encoding="utf-8") as f:
        writer_csv = csv.DictWriter(f, fieldnames=columns)
        writer_csv.writeheader()
        writer_csv.writerows(table)
    print(f"Saved {len(table)} rows ({len(models)} models) to "
          f"{dataset_path}")


if __name__ == "__main__":
    main()
