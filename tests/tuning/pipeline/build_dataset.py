# Turns one pipeline test condition into a table to analyse, with the same
# columns as the baseline table. No model calls, so it is free to re-run.
# Run from the repo root:
# python -m tests.tuning.pipeline.build_dataset before
# python -m tests.tuning.pipeline.build_dataset after


import csv
import os
import sys

import tests.tuning.baseline.build_dataset as baseline_table
from evaluation.bird_data import load_split

# Same split, folders and names as the runner uses; the held-out builder
# changes these before it calls main.
split = "pipeline_test"
condition = "before" if "before" in sys.argv else "after"
results_dir = f"results/tuning/pipeline_{condition}"
dataset_path = os.path.join(results_dir, f"{condition}_dataset.csv")
# The baseline's build_rows reads its folder from this module setting.
baseline_table.results_dir = results_dir


def main():
    """Score every model's run of this condition and save one table."""
    questions = {q["question_id"]: q for q in load_split(split)}
    models = sorted(m for m in os.listdir(results_dir) if os.path.isfile(
        os.path.join(results_dir, m, "log.jsonl")))
    table = []
    for model in models:
        rows = baseline_table.build_rows(model, questions)
        baseline_table.summarise(model, rows)
        table += rows

    with open(dataset_path, "w", newline="", encoding="utf-8") as f:
        writer_csv = csv.DictWriter(f, fieldnames=baseline_table.columns)
        writer_csv.writeheader()
        writer_csv.writerows(table)
    print(f"Saved {len(table)} rows ({len(models)} models) to "
          f"{dataset_path}")


if __name__ == "__main__":
    main()
