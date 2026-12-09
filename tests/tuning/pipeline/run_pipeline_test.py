# Runs the 50 pipeline test questions through the supervisor, SQL writer and
# validator/executor (no selector), once for each of the four baseline
# writers, and logs one row per question. It reuses the selector test
# runner. This makes real model calls, so it costs money; finished
# questions are skipped.
# before: the sqai code of a9ef403 (S4), with the old validator and writer
# prompts. after: the sqai code as it is now (S5 validator, S6 writer).
# Run from the repo root, once per condition:
# python -m tests.tuning.pipeline.run_pipeline_test before
# python -m tests.tuning.pipeline.run_pipeline_test after
# Then build each table with tests.tuning.pipeline.build_dataset.


import io
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import tests.tuning.selector.run_selector_test as runner
import sqai
from tests.tuning.baseline.run_baseline import writers
from evaluation.bird_data import load_split

condition = "before" if "before" in sys.argv else "after"
# The before run loads sqai from a copy of this commit instead of the repo.
before_commit = "a9ef403"
before_dir = Path("tests/tuning/pipeline/before_code").resolve()

# The selector test runner reads these module settings when it runs.
runner.use_selector = False
runner.condition = condition
runner.split = "pipeline_test"
runner.results_dir = f"results/tuning/pipeline_{condition}"


def main():
    """Run this condition once per writer, each in its own process."""
    if "one" in sys.argv:
        # Stop before any spend if the before run got the wrong code.
        if condition == "before" and before_dir not in Path(
                sqai.__file__).parents:
            raise SystemExit(f"sqai was loaded from {sqai.__file__}, not "
                             f"from {before_dir}.")
        runner.run_writer()
        return

    env = dict(os.environ)
    if condition == "before":
        # Copy sqai as it was at the old commit, once.
        if not before_dir.is_dir():
            archive = subprocess.run(["git", "archive", before_commit, "sqai"],
                                     capture_output=True, check=True).stdout
            tarfile.open(fileobj=io.BytesIO(archive)).extractall(
                before_dir, filter="data")
        # Without the safe path the repo's own sqai would be found first.
        env["PYTHONSAFEPATH"] = "1"
        env["PYTHONPATH"] = os.pathsep.join([str(before_dir), os.getcwd()])

    # Say how big the run is before any money is spent.
    runs = len(load_split(runner.split)) * len(writers)
    print(f"Condition {condition}: {runs} question-runs "
          f"({2 * runs} for both conditions). Rough tokens: "
          f"{runs * runner.tokens_in_per_run / 1e6:.1f}M in, "
          f"{runs * runner.tokens_out_per_run / 1e6:.2f}M out (already "
          "finished questions are skipped).")
    for writer_model in writers:
        result = subprocess.run(
            [sys.executable, "-m",
             "tests.tuning.pipeline.run_pipeline_test", "one", condition],
            env={**env, "SQAI_WRITER_MODEL": writer_model})
        # One writer failing (e.g. no credit) should not stop the others.
        if result.returncode:
            print(f"{writer_model} stopped early; run again to finish it.")


if __name__ == "__main__":
    # Tracing is kept off for every run, as the plan says.
    os.environ["LANGSMITH_TRACING"] = "false"
    main()
