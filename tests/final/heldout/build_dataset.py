# Turns the held-out run into one table to analyse, with the same columns
# as the other stages. No model calls, so it is free to re-run.
# Run from the repo root: python -m tests.final.heldout.build_dataset


import tests.tuning.baseline.build_dataset as baseline_table
import tests.tuning.pipeline.build_dataset as table

# Point the pipeline test's table builder at the held-out run.
table.split = "heldout"
table.results_dir = baseline_table.results_dir = "results/final/heldout"
table.dataset_path = "results/final/heldout/heldout_dataset.csv"


if __name__ == "__main__":
    table.main()
