# Turns the dev run into one table to analyse, with the same columns as the
# other stages. EX comes from BIRD's official scorer (30 s timeout). No
# model calls, so it is free to re-run.
# Run from the repo root:
# python -m tests.final.dev.build_dataset [--ablation | --new-dev]


import sys

import tests.tuning.baseline.build_dataset as baseline_table
import tests.tuning.pipeline.build_dataset as table

# Point the pipeline test's table builder at the dev or ablation run.
name = "ablation" if "--ablation" in sys.argv else "dev"
table.split = name
table.results_dir = baseline_table.results_dir = (
    "results/ablation/full_pipeline" if name == "ablation"
    else "results/final/dev")
# The corrected dev is scored against its own, new gold SQL.
if "--new-dev" in sys.argv:
    name = table.split = "dev1106"
    table.results_dir = baseline_table.results_dir = "results/final/dev_1106"
table.dataset_path = f"{table.results_dir}/{name}_dataset.csv"


if __name__ == "__main__":
    table.main()
