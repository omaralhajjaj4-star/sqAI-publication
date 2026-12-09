# Runs the 100 held-out questions through the final pipeline (supervisor,
# SQL writer and validator/executor, no selector), once for each of the
# four baseline writers: 400 question-runs, one condition. It reuses the
# selector test runner, so the log rows and the manifest (with its commit
# check) are the same as in the other stages. This makes real model calls,
# so it costs money; finished questions are skipped.
# Run from the repo root: python -m tests.final.heldout.run_heldout
# Then build the table: python -m tests.final.heldout.build_dataset


import os
import subprocess
import sys

import tests.tuning.selector.run_selector_test as runner
from tests.tuning.baseline.run_baseline import writers
from evaluation.bird_data import load_split

# The selector test runner reads these module settings when it runs.
runner.use_selector = False
runner.condition = "final"
runner.split = "heldout"
runner.results_dir = "results/final/heldout"
# Highest writer prices per million tokens (DeepSeek at peak, see
# docs/bird_action_plan.md section 8), so the cost shown is an upper bound.
usd_in_per_m = 0.30
usd_out_per_m = 1.20


def main():
    """Run the held-out set once per writer, each in its own process."""
    if "one" in sys.argv:
        runner.run_writer()
        return

    # Say how big the run is before any money is spent.
    runs = len(load_split(runner.split)) * len(writers)
    tokens_in = runs * runner.tokens_in_per_run / 1e6
    tokens_out = runs * runner.tokens_out_per_run / 1e6
    print(f"{runs} question-runs. Rough tokens: {tokens_in:.1f}M in, "
          f"{tokens_out:.2f}M out, under about "
          f"${tokens_in * usd_in_per_m + tokens_out * usd_out_per_m:.2f} "
          "for the writers (already finished questions are skipped).")
    for writer_model in writers:
        result = subprocess.run(
            [sys.executable, "-m", "tests.final.heldout.run_heldout", "one"],
            env={**os.environ, "SQAI_WRITER_MODEL": writer_model})
        # One writer failing (e.g. no credit) should not stop the others.
        if result.returncode:
            print(f"{writer_model} stopped early; run again to finish it.")


if __name__ == "__main__":
    # Tracing is kept off for every run, as the plan says.
    os.environ["LANGSMITH_TRACING"] = "false"
    main()
