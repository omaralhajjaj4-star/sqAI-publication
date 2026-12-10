# Loads the questions for one split, all in the same shape:
# question_id, db_id, question, evidence, SQL (the gold answer) and difficulty.

import json
import os
import random

dev_json = "data/bird/dev_20240627/dev.json"
dev1106_json = "data/bird/dev_20251106/dev.json"
train_json = "data/bird/train/train.json"
ablation_json = "data/bird_ablation_set.json"
tune_json = "data/bird_tune_set.json"
heldout_json = "data/bird_heldout_set.json"
baseline_json = "data/bird_baseline_set.json"
selector_test_json = "data/bird_selector_test_set.json"
pipeline_test_json = "data/bird_pipeline_test_set.json"

# dev: all 1,534 dev questions. ablation: the fixed 300 dev questions.
# tune: 195 train questions to tune prompts on. heldout: 100 train
# questions to check the tuning did not just fit the tune set. baseline:
# 50 of the tune questions to measure the baseline on. selector_test: 50
# other tune questions for the with/without selector test. pipeline_test:
# 50 more tune questions for the old vs new prompts test (S8).
# dev1106: the same 1,534 questions from the corrected dev released on
# 2025-11-06.
# Each split lists the files it is built from, and runs save their hashes.
split_files = {
    "dev": [dev_json],
    "ablation": [dev_json, ablation_json],
    "dev1106": [dev1106_json],
    "tune": [train_json, tune_json],
    "heldout": [train_json, heldout_json],
    "baseline": [train_json, baseline_json],
    "selector_test": [train_json, selector_test_json],
    "pipeline_test": [train_json, pipeline_test_json],
}

# How many questions each split must have, so a short file stops the run.
split_sizes = {"dev": 1534, "ablation": 300, "dev1106": 1534, "tune": 195,
               "heldout": 100, "baseline": 50, "selector_test": 50,
               "pipeline_test": 50}

# Which script makes each file, so a missing file can say how to get it.
makers = {
    dev_json: "data_prep.fetch_bird_dev",
    dev1106_json: "data_prep.fetch_bird_dev_1106",
    train_json: "data_prep.fetch_bird_train",
    ablation_json: "data_prep.sample_ablation_set",
    tune_json: "data_prep.sample_tuning_set",
    heldout_json: "data_prep.sample_tuning_set",
    baseline_json: "tests.tuning.baseline.sample_baseline_set",
    selector_test_json: "tests.tuning.selector.sample_selector_set",
    pipeline_test_json: "tests.tuning.pipeline.sample_pipeline_set",
}


def read_json(path: str):
    """Load a JSON file, or say which script creates it if it is missing."""
    if not os.path.isfile(path):
        raise SystemExit(f"Missing {path}; run python -m {makers[path]} "
                         "from the repo root.")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_split(split: str, limit: int | None = None) -> list[dict]:
    """Return every question in a split, sorted by question_id."""
    if split in ("dev", "dev1106"):
        questions = read_json(split_files[split][0])
    elif split == "ablation":
        wanted = {q["question_id"] for q in read_json(ablation_json)}
        questions = [q for q in read_json(dev_json)
                     if q["question_id"] in wanted]
    elif split in ("tune", "heldout", "baseline", "selector_test",
                   "pipeline_test"):
        # These files only point at rows of train.json, so the evidence
        # and gold SQL are looked up there.
        train = read_json(train_json)
        questions = []
        for item in read_json(split_files[split][1]):
            source = train[item["train_index"]]
            # If the question text differs, train.json is a different copy.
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
                # BIRD train has no difficulty labels, so the level from
                # sample_tuning_set (1 to 3) stands in for it.
                "difficulty": f"level {item['level']}",
            })
    else:
        raise ValueError(f"Unknown split '{split}'")
    if len(questions) != split_sizes[split]:
        raise SystemExit(f"{split} has {len(questions)} questions, expected "
                         f"{split_sizes[split]}; rebuild its data files.")
    questions.sort(key=lambda q: q["question_id"])
    # Same random pick every time, spread over several databases.
    return random.Random(42).sample(questions, limit) if limit else questions


def check_complete(rows: list[dict], questions: list[dict]):
    """Stop unless the log has exactly one row for every question."""
    ids = sorted(r["question_id"] for r in rows)
    wanted = sorted(q["question_id"] for q in questions)
    if ids != wanted:
        missing = sorted(set(wanted) - set(ids))
        raise SystemExit(f"The log has {len(ids)} rows for {len(wanted)} "
                         f"questions (missing: {missing[:10]}); run the same "
                         "command again until none are left.")
