# Turns the held-out run into one table to analyse, with the same columns
# as the other stages. No model calls, so it is free to re-run.
# Run from the repo root: python -m heldout_test.build_dataset


import baseline.build_dataset as baseline_table
import pipeline_test.build_dataset as table

# Point the pipeline test's table builder at the held-out run.
table.split = "heldout"
table.results_dir = baseline_table.results_dir = "heldout_test/results"
table.dataset_path = "heldout_test/results/heldout_dataset.csv"


if __name__ == "__main__":
    table.main()
