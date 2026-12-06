"""Pick the BIRD train tuning pool and split it into tune and held-out.

Only questions kept by the BIRD team's cleaned list
(bird23-train-filtered) are eligible, because roughly 30% of the
original train labels were flagged as wrong.

BIRD train has no difficulty labels, so each question gets a
complexity level from its gold SQL instead:
  1 = one table, no subquery
  2 = two tables, no subquery
  3 = three or more tables, or any subquery or set operation

Steps, all driven by one fixed seed:
1. Within each database, shuffle the questions and order them by
   cycling through the levels (1, 2, 3, 1, ...).
2. Take questions from the databases in turn until POOL_SIZE are
   picked, so each database gets a near-equal share.
3. Sort the pool by database and level and send every third question
   to the held-out set. This gives exactly 100 held-out questions
   spread evenly over databases and levels; the other 200 are for
   tuning.

Questions are identified by their 0-based position in train.json,
which is pinned by its SHA-256 in data_prep/fetch_bird_train.py.

Run after fetch_bird_train: python -m data_prep.sample_tuning_set
"""

import json
import random
from pathlib import Path

import sqlglot
from sqlglot import exp

from data_prep.tuning_config import (HELDOUT_EVERY, POOL_SIZE, SEED,
                                     TUNING_DBS)

TRAIN_DIR = Path("data/bird/train")
TUNE_PATH = Path("data/bird_tune_set.json")
HELDOUT_PATH = Path("data/bird_heldout_set.json")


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


def order_by_level(questions, rng):
    """Shuffle one database's questions and interleave the levels."""
    by_level = {1: [], 2: [], 3: []}
    for item in questions:
        by_level[item["level"]].append(item)
    for items in by_level.values():
        rng.shuffle(items)

    ordered = []
    while any(by_level.values()):
        for level in (1, 2, 3):
            if by_level[level]:
                ordered.append(by_level[level].pop())
    return ordered


def pick_pool(queues):
    """Take one question from each database in turn until POOL_SIZE."""
    if sum(len(q) for q in queues) < POOL_SIZE:
        raise ValueError("Not enough clean questions for the pool")
    pool = []
    while len(pool) < POOL_SIZE:
        for queue in queues:
            if queue and len(pool) < POOL_SIZE:
                pool.append(queue.pop(0))
    return pool


def split_pool(pool):
    """Send every HELDOUT_EVERY-th question (by database and level) to
    the held-out set."""
    db_rank = {db_id: n for n, db_id in enumerate(TUNING_DBS)}
    pool = sorted(pool, key=lambda q: (db_rank[q["db_id"]], q["level"],
                                       q["train_index"]))
    tune, heldout = [], []
    for n, item in enumerate(pool):
        (heldout if n % HELDOUT_EVERY == HELDOUT_EVERY - 1
         else tune).append(item)
    return tune, heldout


def save(items, path):
    """Write a question list sorted by train.json position."""
    items = sorted(items, key=lambda q: q["train_index"])
    path.write_text(json.dumps(items, indent=2), "utf-8")
    levels = [q["level"] for q in items]
    print(f"Saved {len(items)} questions to {path} (levels 1/2/3: "
          f"{levels.count(1)}/{levels.count(2)}/{levels.count(3)})")


def main():
    """Build the tune and held-out sets and save them."""
    rng = random.Random(SEED)
    questions = [
        {"train_index": i, "db_id": q["db_id"],
         "level": complexity_level(q["SQL"]), "question": q["question"]}
        for i, q in load_clean_questions() if q["db_id"] in TUNING_DBS]

    # Databases are visited in a fixed order so the seed gives one result
    queues = [order_by_level([q for q in questions if q["db_id"] == db],
                             rng) for db in TUNING_DBS]
    tune, heldout = split_pool(pick_pool(queues))
    save(tune, TUNE_PATH)
    save(heldout, HELDOUT_PATH)


if __name__ == "__main__":
    main()
