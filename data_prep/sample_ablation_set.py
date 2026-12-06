# Picks the fixed 300 dev questions for the ablation runs, with the same
# database and difficulty mix as dev. Run from the repo root.


import json
import random
from collections import defaultdict
from pathlib import Path

dev_path = Path("data/bird/dev_20240627/dev.json")
subset_path = Path("data/bird_ablation_set.json")
subset_size = 300
seed = 42


def group_questions(dev):
    """Group the dev questions by database and difficulty."""
    groups = defaultdict(list)
    for q in dev:
        groups[(q["db_id"], q["difficulty"])].append(q)
    return dict(sorted(groups.items()))


def allocate(groups, total):
    """Give each group its fair share of the places, adding up to total."""
    size = sum(len(g) for g in groups.values())
    exact = {k: len(g) * total / size for k, g in groups.items()}
    shares = {k: int(v) for k, v in exact.items()}

    # Rounding down leaves a few places spare; they go to the groups that
    # lost the most in the rounding.
    leftover = total - sum(shares.values())
    by_remainder = sorted(exact, key=lambda k: exact[k] - shares[k],
                          reverse=True)
    for k in by_remainder[:leftover]:
        shares[k] += 1
    return shares


def main():
    """Draw the 300 questions and save them."""
    dev = json.loads(dev_path.read_text("utf-8"))
    groups = group_questions(dev)
    shares = allocate(groups, subset_size)

    rng = random.Random(seed)
    subset = []
    for key, questions in groups.items():
        subset += rng.sample(questions, shares[key])

    subset = sorted(
        ({"question_id": q["question_id"], "db_id": q["db_id"],
          "difficulty": q["difficulty"]} for q in subset),
        key=lambda q: q["question_id"])
    subset_path.write_text(json.dumps(subset, indent=2), "utf-8")

    levels = [q["difficulty"] for q in subset]
    print(f"Saved {len(subset)} questions to {subset_path} "
          f"(simple/moderate/challenging: {levels.count('simple')}/"
          f"{levels.count('moderate')}/{levels.count('challenging')})")


if __name__ == "__main__":
    main()
