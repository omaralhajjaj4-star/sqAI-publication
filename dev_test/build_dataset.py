# Turns the dev run into one table to analyse, with the same columns as the
# other stages. EX comes from BIRD's official scorer (30 s timeout). No
# model calls, so it is free to re-run.
# Run from the repo root: python -m dev_test.build_dataset [--ablation]


import sys

import baseline.build_dataset as baseline_table
import pipeline_test.build_dataset as table

# Point the pipeline test's table builder at the dev or ablation run.
name = "ablation" if "--ablation" in sys.argv else "dev"
table.split = name
table.results_dir = baseline_table.results_dir = (
    "dev_test/results_ablation" if name == "ablation" else "dev_test/results")
table.dataset_path = f"{table.results_dir}/{name}_dataset.csv"


if __name__ == "__main__":
    table.main()
