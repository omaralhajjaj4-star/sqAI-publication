# Picks a fresh 50 of the tune questions for the selector test: none of the
# 50 baseline questions, with the same database and level mix as them.
# Run from the repo root: python -m selector_test.sample_selector_set


import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from data_prep.tuning_config import seed

# Input: the 197 tune questions and the 50 already used for the baseline.
tune_path = Path("data/bird_tune_set.json")
baseline_path = Path("baseline/bird_baseline_set.json")
# Questions that must never be in the new set, to check against at the end.
examples_path = Path("data/bird_prompt_examples.json")
heldout_path = Path("data/bird_heldout_set.json")
# Output: the 50 picked for the selector test.
selector_path = Path("selector_test/bird_selector_test_set.json")


def main():
    """Draw the 50 selector test questions and save them.

    Each (database, level) group gives as many questions as it gave to the
    baseline 50, so both sets have the same mix. They are drawn at random
    from the 147 tune questions the baseline did not use.
    """
    tune = json.loads(tune_path.read_text("utf-8"))
    baseline = json.loads(baseline_path.read_text("utf-8"))
    used = {q["train_index"] for q in baseline}

    # Group the unused questions by database and level, in a fixed order so
    # the seeded draw gives the same questions on every run.
    groups = defaultdict(list)
    for q in tune:
        if q["train_index"] not in used:
            groups[(q["db_id"], q["level"])].append(q)
    groups = dict(sorted(groups.items()))

    # Each group's share is its count in the baseline 50.
    shares = Counter((q["db_id"], q["level"]) for q in baseline)

    rng = random.Random(seed)
    picked = []
    for key, questions in groups.items():
        picked += rng.sample(questions, shares[key])

    # Save in train.json order, with Windows line endings like the baseline
    # set, so re-runs match byte for byte.
    picked.sort(key=lambda q: q["train_index"])
    selector_path.write_text(json.dumps(picked, indent=2), "utf-8",
                             newline="\r\n")

    # Print the mix and check the new set shares nothing with the others.
    levels = Counter(q["level"] for q in picked)
    print(f"Saved {len(picked)} questions to {selector_path}")
    print("Levels:", dict(sorted(levels.items())))
    print("Databases:", dict(sorted(Counter(q["db_id"]
                                            for q in picked).items())))
    ids = {q["train_index"] for q in picked}
    for name, path in (("baseline", baseline_path),
                       ("prompt examples", examples_path),
                       ("held-out", heldout_path)):
        other = {q["train_index"] for q in json.loads(path.read_text("utf-8"))}
        print(f"Overlap with {name}: {len(ids & other)}")


if __name__ == "__main__":
    main()
