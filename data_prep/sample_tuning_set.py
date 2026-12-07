# Picks 300 clean train questions over six databases, splits them into
# 200 tune and 100 held-out, then moves 5 of the tune questions out to be
# the prompt examples (195 left to tune on).
# Run: python -m data_prep.sample_tuning_set


import json
import random
import statistics
from pathlib import Path

import sqlglot
from sqlglot import exp

from data_prep.tuning_config import (heldout_every, pool_size, seed,
                                     tuning_dbs)

train_dir = Path("data/bird/train")
tune_path = Path("data/bird_tune_set.json")
heldout_path = Path("data/bird_heldout_set.json")
examples_path = Path("data/bird_prompt_examples.json")


# About 30% of the original train answers were found to be wrong, so only
# questions on the cleaned list (bird23-train-filtered) are used.
def load_clean_questions():
    """Get the train questions that are on BIRD's cleaned list."""
    train = json.loads((train_dir / "train.json").read_text("utf-8"))
    with open(train_dir / "train_filtered.jsonl", encoding="utf-8") as f:
        clean = {(q["db_id"], q["question"], q["SQL"])
                 for q in map(json.loads, f)}
    return [(i, q) for i, q in enumerate(train)
            if (q["db_id"], q["question"], q["SQL"]) in clean]


# BIRD train has no difficulty labels, so each question gets a level from
# how complex its gold SQL is.
def complexity_level(sql):
    """Rate a gold query 1 (one table), 2 (two) or 3 (more, or nested)."""
    tree = sqlglot.parse_one(sql, read="sqlite")
    tables = {t.name.lower() for t in tree.find_all(exp.Table)}
    nested = len(list(tree.find_all(exp.Select))) > 1
    set_op = any(tree.find_all(exp.Union, exp.Intersect, exp.Except))
    if nested or set_op or len(tables) >= 3:
        return 3
    return len(tables)


def order_by_level(questions, rng):
    """Shuffle one database's questions, then take levels 1, 2, 3 in turn."""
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
    """Take one question from each database in turn until we have enough."""
    if sum(len(q) for q in queues) < pool_size:
        raise ValueError("Not enough clean questions for the pool")
    pool = []
    while len(pool) < pool_size:
        for queue in queues:
            if queue and len(pool) < pool_size:
                pool.append(queue.pop(0))
    return pool


def split_pool(pool):
    """Send every third question (sorted by database and level) to held-out."""
    db_rank = {db_id: n for n, db_id in enumerate(tuning_dbs)}
    pool = sorted(pool, key=lambda q: (db_rank[q["db_id"]], q["level"],
                                       q["train_index"]))
    tune, heldout = [], []
    for n, item in enumerate(pool):
        (heldout if n % heldout_every == heldout_every - 1
         else tune).append(item)
    return tune, heldout


def save(items, path):
    """Save a question list, sorted by its position in train.json."""
    items = sorted(items, key=lambda q: q["train_index"])
    # The first sets were saved with Windows line endings; keeping them means
    # a re-run gives byte-for-byte the same files (and the same hashes).
    path.write_text(json.dumps(items, indent=2), "utf-8", newline="\r\n")
    levels = [q["level"] for q in items]
    print(f"Saved {len(items)} questions to {path} (levels 1/2/3: "
          f"{levels.count(1)}/{levels.count(2)}/{levels.count(3)})")


def main():
    """Build the tune and held-out sets and save both."""
    rng = random.Random(seed)
    questions = [
        {"train_index": i, "db_id": q["db_id"],
         "level": complexity_level(q["SQL"]), "question": q["question"]}
        for i, q in load_clean_questions() if q["db_id"] in tuning_dbs]

    # Going through the databases in a fixed order keeps the result the same.
    queues = [order_by_level([q for q in questions if q["db_id"] == db],
                             rng) for db in tuning_dbs]
    tune, heldout = split_pool(pick_pool(queues))

    # One prompt example per level, taken out of the tune set so it is never
    # scored. Only questions with evidence and a gold query no longer than
    # the level's median count, so the examples stay short and clear. A new
    # generator keeps the 200/100 split above exactly as it was.
    train = dict(load_clean_questions())
    example_rng = random.Random(seed)
    examples = []
    for level in (1, 2, 3):
        pool = [q for q in tune if q["level"] == level
                and train[q["train_index"]]["evidence"]]
        median = statistics.median(len(train[q["train_index"]]["SQL"])
                                   for q in pool)
        examples.append(example_rng.choice(
            [q for q in pool
             if len(train[q["train_index"]]["SQL"]) <= median]))
    # Two harder writer examples added by hand later (tuning log, S6),
    # picked from tune questions no test set had used.
    examples += [q for q in tune if q["train_index"] in (1770, 1854)]
    tune = [q for q in tune if q not in examples]

    save(tune, tune_path)
    save(examples, examples_path)
    save(heldout, heldout_path)


if __name__ == "__main__":
    main()
