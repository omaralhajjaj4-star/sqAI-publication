# Picks a fresh 50 of the tune questions for the pipeline test: none of the
# baseline 50 or the selector test 50, with the same level mix as them
# (13 / 22 / 15). The S5 and S6 prompt rules were written from failures on
# the selector test set, so they are checked on questions they never saw.
# Run from the repo root: python -m pipeline_test.sample_pipeline_set


import json
import random
from collections import Counter
from pathlib import Path

from data_prep.tuning_config import seed

# Input: the 195 tune questions and the two sets already used.
tune_path = Path("data/bird_tune_set.json")
used_paths = [Path("baseline/bird_baseline_set.json"),
              Path("selector_test/bird_selector_test_set.json")]
# Questions that must never be in the new set, to check against at the end.
other_paths = used_paths + [Path("data/bird_prompt_examples.json"),
                            Path("data/bird_heldout_set.json")]
# Output: the 50 picked for the pipeline test.
pipeline_path = Path("pipeline_test/bird_pipeline_test_set.json")


def main():
    """Draw the 50 pipeline test questions and save them."""
    tune = json.loads(tune_path.read_text("utf-8"))
    used = {q["train_index"] for path in used_paths
            for q in json.loads(path.read_text("utf-8"))}
    unused = [q for q in tune if q["train_index"] not in used]
    # Each level gives as many questions as it gave to the baseline 50.
    shares = Counter(q["level"] for q in
                     json.loads(used_paths[0].read_text("utf-8")))

    # Too few questions are left to match the database mix as well, so only
    # the level is fixed; the tune order and the seed make the draw repeat.
    rng = random.Random(seed)
    picked = []
    for level in sorted(shares):
        picked += rng.sample([q for q in unused if q["level"] == level],
                             shares[level])

    # Save in train.json order, with Windows line endings like the other
    # sets, so re-runs match byte for byte.
    picked.sort(key=lambda q: q["train_index"])
    pipeline_path.write_text(json.dumps(picked, indent=2), "utf-8",
                             newline="\r\n")

    # Print the mix and check the new set shares nothing with the others.
    # Dev needs no check: the tune set only uses train databases.
    print(f"Saved {len(picked)} of {len(unused)} unused questions to "
          f"{pipeline_path}")
    print("Levels:", dict(sorted(Counter(q["level"] for q in picked)
                                 .items())))
    print("Databases:", dict(sorted(Counter(q["db_id"]
                                            for q in picked).items())))
    ids = {q["train_index"] for q in picked}
    for path in other_paths:
        other = {q["train_index"] for q in json.loads(path.read_text("utf-8"))}
        print(f"Overlap with {path}: {len(ids & other)}")


if __name__ == "__main__":
    main()
