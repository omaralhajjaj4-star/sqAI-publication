"""Pick the 300-question BIRD dev subset used for the ablation runs.

Headline runs use all 1,534 dev questions. The ablations (no selector,
no validator) and the repeat run use this fixed subset to save cost.

The subset is stratified by database and difficulty: every
(db_id, difficulty) group gets a share proportional to its size in dev,
so the subset has the same mix as the full set. Rounding is settled by
largest remainder so the total is exactly SUBSET_SIZE.

Run after downloading BIRD dev: python -m data_prep.sample_ablation_set
"""

import json
import random
from collections import defaultdict
from pathlib import Path

DEV_PATH = Path("data/bird/dev_20240627/dev.json")
SUBSET_PATH = Path("data/bird_ablation_set.json")
SUBSET_SIZE = 300
SEED = 42


def group_questions(dev):
    """Group dev questions by (db_id, difficulty), in a fixed order."""
    groups = defaultdict(list)
    for q in dev:
        groups[(q["db_id"], q["difficulty"])].append(q)
    return dict(sorted(groups.items()))


def allocate(groups, total):
    """Give each group a proportional share that adds up to total."""
    size = sum(len(g) for g in groups.values())
    exact = {k: len(g) * total / size for k, g in groups.items()}
    shares = {k: int(v) for k, v in exact.items()}

    # Hand the leftover places to the groups with the largest remainders
    leftover = total - sum(shares.values())
    by_remainder = sorted(exact, key=lambda k: exact[k] - shares[k],
                          reverse=True)
    for k in by_remainder[:leftover]:
        shares[k] += 1
    return shares


def main():
    """Draw the stratified ablation subset and save it."""
    dev = json.loads(DEV_PATH.read_text("utf-8"))
    groups = group_questions(dev)
    shares = allocate(groups, SUBSET_SIZE)

    rng = random.Random(SEED)
    subset = []
    for key, questions in groups.items():
        subset += rng.sample(questions, shares[key])

    subset = sorted(
        ({"question_id": q["question_id"], "db_id": q["db_id"],
          "difficulty": q["difficulty"]} for q in subset),
        key=lambda q: q["question_id"])
    SUBSET_PATH.write_text(json.dumps(subset, indent=2), "utf-8")

    levels = [q["difficulty"] for q in subset]
    print(f"Saved {len(subset)} questions to {SUBSET_PATH} "
          f"(simple/moderate/challenging: {levels.count('simple')}/"
          f"{levels.count('moderate')}/{levels.count('challenging')})")


if __name__ == "__main__":
    main()
