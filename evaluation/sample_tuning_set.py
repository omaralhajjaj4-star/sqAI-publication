"""Pick the 150-question BIRD train tuning set with a fixed seed.

Only questions kept by the BIRD team's cleaned list
(bird23-train-filtered) are eligible, because roughly 30% of the
original train labels were flagged as wrong.

BIRD train has no difficulty labels, so each question gets a
complexity level from its gold SQL instead:
  1 = one table, no subquery
  2 = two tables, no subquery
  3 = three or more tables, or any subquery or set operation
Within each database, levels are taken in turn (1, 2, 3, 1, ...) so the
set is as balanced as the database allows.

Questions are identified by their 0-based position in train.json,
which is pinned by its SHA-256 in evaluation/fetch_bird_train.py.

Run after fetch_bird_train: python -m evaluation.sample_tuning_set
"""

import json
import random
from pathlib import Path

import sqlglot
from sqlglot import exp

from evaluation.tuning_config import QUESTIONS_PER_DB, SEED, TUNING_DBS

TRAIN_DIR = Path("data/bird/train")
OUT_PATH = Path("data/bird_tuning_set.json")


def load_clean_questions():
    """Return (index, question) pairs from train.json that are on the
    cleaned list."""
    train = json.loads((TRAIN_DIR / "train.json").read_text("utf-8"))
    with open(TRAIN_DIR / "train_filtered.jsonl", encoding="utf-8") as f:
        clean = {(q["db_id"], q["question"], q["SQL"])
                 for q in map(json.loads, f)}
    return [(i, q) for i, q in enumerate(train)
            if (q["db_id"], q["question"], q["SQL"]) in clean]


def complexity_level(sql):
    """Score gold SQL as 1, 2 or 3 using the rules in the docstring."""
    tree = sqlglot.parse_one(sql, read="sqlite")
    tables = {t.name.lower() for t in tree.find_all(exp.Table)}
    nested = len(list(tree.find_all(exp.Select))) > 1
    set_op = any(tree.find_all(exp.Union, exp.Intersect, exp.Except))
    if nested or set_op or len(tables) >= 3:
        return 3
    return len(tables)


def sample_database(questions, rng):
    """Take QUESTIONS_PER_DB questions, cycling through the levels."""
    by_level = {1: [], 2: [], 3: []}
    for item in questions:
        by_level[item["level"]].append(item)
    for items in by_level.values():
        rng.shuffle(items)

    if len(questions) < QUESTIONS_PER_DB:
        raise ValueError("Not enough clean questions in this database")
    chosen = []
    while len(chosen) < QUESTIONS_PER_DB:
        for level in (1, 2, 3):
            if by_level[level] and len(chosen) < QUESTIONS_PER_DB:
                chosen.append(by_level[level].pop())
    return sorted(chosen, key=lambda item: item["train_index"])


def main():
    rng = random.Random(SEED)
    questions = [
        {"train_index": i, "db_id": q["db_id"],
         "level": complexity_level(q["SQL"]), "question": q["question"]}
        for i, q in load_clean_questions() if q["db_id"] in TUNING_DBS]

    tuning_set = []
    # Databases are visited in a fixed order so the seed gives one result
    for db_id in TUNING_DBS:
        pool = [q for q in questions if q["db_id"] == db_id]
        tuning_set += sample_database(pool, rng)

    OUT_PATH.write_text(json.dumps(tuning_set, indent=2), "utf-8")
    levels = [q["level"] for q in tuning_set]
    print(f"Saved {len(tuning_set)} questions to {OUT_PATH} "
          f"(levels 1/2/3: {levels.count(1)}/{levels.count(2)}/"
          f"{levels.count(3)})")


if __name__ == "__main__":
    main()
