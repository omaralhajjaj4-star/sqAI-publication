# Turns one selector test condition into a table to analyse: the same
# columns as the baseline table, plus the tables the gold SQL uses, how many
# of them the selector chose, and how many tables the writer saw.
# No model calls, so it is free to re-run. Run from the repo root:
# python -m tests.tuning.selector.build_dataset
# python -m tests.tuning.selector.build_dataset --no-selector


import csv
import json
import os
import re
import sys
from statistics import mean

import tests.tuning.baseline.build_dataset as baseline_table
from evaluation.bird_data import load_split
from sqai.database import get_db

# Same folders and names as the runner uses.
condition = "no_selector" if "--no-selector" in sys.argv else "inclusive"
results_dir = f"results/tuning/selector_{condition}"
dataset_path = os.path.join(results_dir, f"{condition}_dataset.csv")
# The baseline's build_rows reads its folder from this module setting.
baseline_table.results_dir = results_dir

# The baseline columns, with the three new ones right after tables.
at = baseline_table.columns.index("tables") + 1
columns = (baseline_table.columns[:at]
           + ["gold_tables", "selector_recall", "n_tables"]
           + baseline_table.columns[at:])

# A table name straight after FROM or JOIN, with or without quotes.
table_after = re.compile(r"\b(?:from|join)\s+[`\"\[]?(\w+)", re.IGNORECASE)


def gold_tables(sql: str, db_id: str) -> list[str]:
    """List the database's tables that the gold SQL reads from."""
    named = {name.lower() for name in table_after.findall(sql)}
    # Keeping only real table names drops aliases and subqueries.
    return [t for t in get_db(db_id).get_usable_table_names()
            if t.lower() in named]


def main():
    """Score every model's run of this condition and save one table."""
    questions = {q["question_id"]: q for q in load_split("selector_test")}
    models = sorted(m for m in os.listdir(results_dir) if os.path.isfile(
        os.path.join(results_dir, m, "log.jsonl")))
    table = []
    for model in models:
        rows = baseline_table.build_rows(model, questions)
        for row in rows:
            gold = gold_tables(row["gold_sql"], row["db_id"])
            seen = json.loads(row["tables"]) or []
            row["gold_tables"] = json.dumps(gold)
            # Blank when the question never reached the selector.
            row["n_tables"] = len(seen) if seen else ""
            row["selector_recall"] = (
                round(len(set(gold) & set(seen)) / len(gold), 4)
                if seen and gold else "")
        baseline_table.summarise(model, rows)
        recalls = [r["selector_recall"] for r in rows
                   if r["selector_recall"] != ""]
        if recalls:
            print(f"  Selector recall {mean(recalls):.3f}, all gold tables "
                  f"chosen in {recalls.count(1)}/{len(recalls)}")
        table += rows

    with open(dataset_path, "w", newline="", encoding="utf-8") as f:
        writer_csv = csv.DictWriter(f, fieldnames=columns)
        writer_csv.writeheader()
        writer_csv.writerows(table)
    print(f"Saved {len(table)} rows ({len(models)} models) to "
          f"{dataset_path}")


if __name__ == "__main__":
    main()
