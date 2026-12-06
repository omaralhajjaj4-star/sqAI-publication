"""Load the BIRD questions for one split in a single shape.

Every question comes back as a dict with question_id, db_id, question,
evidence, SQL (gold) and difficulty. Splits:
    dev       all 1,534 dev questions (headline runs)
    ablation  the fixed 300-question dev subset (ablation runs)
    tune      200 train questions for prompt tuning
    heldout   100 train questions to check tuning is not overfitted
BIRD train has no difficulty labels, so tune and held-out questions use
the complexity level from data_prep/sample_tuning_set.py ("level 1-3").
"""

import json
import os

DEV_JSON = "data/bird/dev_20240627/dev.json"
TRAIN_JSON = "data/bird/train/train.json"
ABLATION_JSON = "data/bird_ablation_set.json"
TUNE_JSON = "data/bird_tune_set.json"
HELDOUT_JSON = "data/bird_heldout_set.json"

# Files each split is built from, hashed into every run manifest.
SPLIT_FILES = {
    "dev": [DEV_JSON],
    "ablation": [DEV_JSON, ABLATION_JSON],
    "tune": [TRAIN_JSON, TUNE_JSON],
    "heldout": [TRAIN_JSON, HELDOUT_JSON],
}

# The script that creates each file, named in the error if it is missing.
MAKERS = {
    DEV_JSON: "data_prep.fetch_bird_dev",
    TRAIN_JSON: "data_prep.fetch_bird_train",
    ABLATION_JSON: "data_prep.sample_ablation_set",
    TUNE_JSON: "data_prep.sample_tuning_set",
    HELDOUT_JSON: "data_prep.sample_tuning_set",
}


def read_json(path: str):
    """Read a JSON file, or stop with the command that creates it."""
    if not os.path.isfile(path):
        raise SystemExit(f"Missing {path}; run python -m {MAKERS[path]} "
                         "from the repo root.")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_split(split: str) -> list[dict]:
    """Return every question in a split, sorted by question_id."""
    if split == "dev":
        questions = read_json(DEV_JSON)
    elif split == "ablation":
        wanted = {q["question_id"] for q in read_json(ABLATION_JSON)}
        questions = [q for q in read_json(DEV_JSON)
                     if q["question_id"] in wanted]
    elif split in ("tune", "heldout"):
        # The sets store train.json positions; evidence and gold SQL
        # come from there.
        train = read_json(TRAIN_JSON)
        questions = []
        for item in read_json(SPLIT_FILES[split][1]):
            source = train[item["train_index"]]
            if source["question"] != item["question"]:
                raise SystemExit(f"train.json does not match the question "
                                 f"set at index {item['train_index']}; "
                                 "re-run data_prep.fetch_bird_train.")
            questions.append({
                "question_id": item["train_index"],
                "db_id": item["db_id"],
                "question": item["question"],
                "evidence": source["evidence"],
                "SQL": source["SQL"],
                "difficulty": f"level {item['level']}",
            })
    else:
        raise ValueError(f"Unknown split '{split}'")
    return sorted(questions, key=lambda q: q["question_id"])
