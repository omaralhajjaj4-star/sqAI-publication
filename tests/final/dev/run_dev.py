# Runs the BIRD dev questions through the frozen final pipeline (supervisor,
# SQL writer and validator/executor, no selector, max 3 attempts), once for
# each of the four writers. It reuses the selector test runner, so the log
# rows and the manifest are the same as in the held-out test. This makes
# real model calls, so it costs money; finished questions are skipped and
# API errors are left out of the log to be run again.
# Run from the repo root:
# python -m tests.final.dev.run_dev             (all 1,534 dev questions)
# python -m tests.final.dev.run_dev --ablation  (fixed 300-question subset)
# python -m tests.final.dev.run_dev --new-dev   (corrected dev, 2025-11-06;
#     run python -m evaluation.splice_dev1106 first, so only the questions
#     whose wording or evidence changed are run again)
# Then build the table:
# python -m tests.final.dev.build_dataset [--ablation | --new-dev]


import os
import subprocess
import sys

import tests.tuning.selector.run_selector_test as runner
from tests.tuning.baseline.run_baseline import writers
from evaluation.bird_data import load_split

# The selector test runner reads these module settings when it runs.
ablation = "--ablation" in sys.argv
runner.use_selector = False
runner.condition = "final"
runner.split = "ablation" if ablation else "dev"
runner.results_dir = ("results/ablation/full_pipeline" if ablation
                      else "results/final/dev")
# The corrected dev gets its own split and folder, next to the old ones.
if "--new-dev" in sys.argv:
    runner.split, runner.results_dir = "dev1106", "results/final/dev_1106"
# Mean cost of one question-run in USD (writer and helper), from the
# held-out logs scaled to the dev schemas, which are about twice as long.
usd_per_run = 0.001


def main():
    """Run the split once per writer, each in its own process."""
    if "one" in sys.argv:
        runner.run_writer()
        return

    # Say how big the run is before any money is spent.
    runs = len(load_split(runner.split)) * len(writers)
    print(f"{runs} question-runs on {runner.split}. Rough cost: "
          f"${runs * usd_per_run:.2f} (DeepSeek at peak time adds about "
          "a fifth; already finished questions are skipped).")
    for writer_model in writers:
        result = subprocess.run(
            [sys.executable, "-m", "tests.final.dev.run_dev", "one",
             *sys.argv[1:]],
            env={**os.environ, "SQAI_WRITER_MODEL": writer_model})
        # One writer failing (e.g. no credit) should not stop the others.
        if result.returncode:
            print(f"{writer_model} stopped early; run again to finish it.")


if __name__ == "__main__":
    # Tracing is kept off for every run, as the plan says.
    os.environ["LANGSMITH_TRACING"] = "false"
    main()
