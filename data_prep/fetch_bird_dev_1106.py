# Downloads the corrected BIRD dev questions (dev_20251106) from Hugging
# Face, checks their hash and saves them next to the old dev set. The
# databases are not in this download; see the README of the dataset.
# Run from the repo root: python -m data_prep.fetch_bird_dev_1106


import json
import shutil
from collections import Counter
from pathlib import Path

from huggingface_hub import hf_hub_download

from data_prep.fetch_bird_train import sha256_of

repo_id = "birdsql/bird_sql_dev_20251106"
# Pinned to one commit of the dataset, so the file can never change.
revision = "3c11fb193e5439b338e23677fa0aae11e8b85db9"
file_name = "data/dev_20251106-00000-of-00001.json"
file_sha256 = (
    "ffd8018378ddb1a8794753e0a31cfc81862ff7318a5184c22f3dc4ce03a03feb")

dev_json = Path("data/bird/dev_20251106/dev.json")
# Same 1,534 questions as the old dev, with 86 moved up in difficulty.
expected_counts = {"simple": 860, "moderate": 443, "challenging": 231}


def main():
    """Download the new dev questions, check them and save them."""
    path = hf_hub_download(repo_id, file_name, repo_type="dataset",
                           revision=revision)
    actual = sha256_of(path)
    if actual != file_sha256:
        raise RuntimeError(f"{file_name}: SHA-256 {actual} does not match")

    questions = json.loads(Path(path).read_text("utf-8"))
    counts = dict(Counter(q["difficulty"] for q in questions))
    if counts != expected_counts:
        raise RuntimeError(f"Unexpected question counts: {counts}")

    dev_json.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, dev_json)
    print(f"Saved {len(questions)} questions {counts} to {dev_json}")


if __name__ == "__main__":
    main()
