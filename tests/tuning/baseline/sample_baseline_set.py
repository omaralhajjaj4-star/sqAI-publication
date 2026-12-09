# Picks 50 of the 197 tune questions to measure the baseline on, with the
# same database and level mix as the tune set. The other 147 stay free for
# checking fixes. Run from the repo root:
# python -m tests.tuning.baseline.sample_baseline_set


import json
import random
from collections import defaultdict
from pathlib import Path

# allocate() shares out a fixed number of places between groups in
# proportion to their size; the ablation sampler uses it the same way.
from data_prep.sample_ablation_set import allocate
from data_prep.tuning_config import seed

# Input: the 197 tune questions. Output: the 50 picked for the baseline.
tune_path = Path("data/bird_tune_set.json")
baseline_path = Path("data/bird_baseline_set.json")
baseline_size = 50


def main():
    """Draw the 50 baseline questions and save them.

    The tune questions are split into groups by database and level, each
    group gets its fair share of the 50, and that many are drawn from it at
    random. A fixed seed means every run picks the same 50.
    """
    tune = json.loads(tune_path.read_text("utf-8"))

    # Grouping by database and level spreads the draw over both at once.
    groups = defaultdict(list)
    for q in tune:
        groups[(q["db_id"], q["level"])].append(q)

    # Sorting the groups fixes the order they are drawn from, so the seeded
    # draw gives the same questions on every run.
    groups = dict(sorted(groups.items()))

    # How many questions each group gives, adding up to 50.
    shares = allocate(groups, baseline_size)

    # Draw each group's share at random, without picking a question twice.
    rng = random.Random(seed)
    baseline = []
    for key, questions in groups.items():
        baseline += rng.sample(questions, shares[key])

    # Save in train.json order, the same order as the tune set file.
    baseline.sort(key=lambda q: q["train_index"])

    # Windows line endings, like the tune set, so re-runs match byte for byte.
    baseline_path.write_text(json.dumps(baseline, indent=2), "utf-8",
                             newline="\r\n")

    # Print the level mix as a quick check of the spread.
    levels = [q["level"] for q in baseline]
    print(f"Saved {len(baseline)} questions to {baseline_path} (levels "
          f"1/2/3: {levels.count(1)}/{levels.count(2)}/{levels.count(3)})")


if __name__ == "__main__":
    main()
