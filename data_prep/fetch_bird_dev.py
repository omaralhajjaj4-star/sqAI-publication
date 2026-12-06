# Downloads the BIRD dev set (dev_20240627), checks its hash and unpacks it.
# Run from the repo root: python -m data_prep.fetch_bird_dev


import json
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path

from data_prep.fetch_bird_train import chunk_size, sha256_of

dev_zip_url = "https://bird-bench.oss-cn-beijing.aliyuncs.com/dev.zip"
dev_zip_sha256 = (
    "cdd6d19faeb45a23970b98d3ef6c40a87987c95459c2cf12076897a60cf5a630")

out_dir = Path("data/bird")
dev_dir = out_dir / "dev_20240627"

# How many dev questions there should be at each difficulty.
expected_counts = {"simple": 925, "moderate": 464, "challenging": 145}
expected_dbs = 11


def download(url, path):
    """Download a big file to disk a piece at a time."""
    with urllib.request.urlopen(url, timeout=60) as response, \
            open(path, "wb") as out:
        for block in iter(lambda: response.read(chunk_size), b""):
            out.write(block)


def extract(zip_path, target):
    """Unzip an archive, skipping the junk __MACOSX folders."""
    with zipfile.ZipFile(zip_path) as archive:
        members = [m for m in archive.namelist()
                   if not m.startswith("__MACOSX")]
        archive.extractall(target, members)


def check_dev_set():
    """Stop if the questions or databases are not what we expect."""
    questions = json.loads((dev_dir / "dev.json").read_text("utf-8"))
    counts = Counter(q["difficulty"] for q in questions)
    if dict(counts) != expected_counts:
        raise RuntimeError(f"Unexpected question counts: {dict(counts)}")

    db_root = dev_dir / "dev_databases"
    db_ids = {q["db_id"] for q in questions}
    missing = [d for d in db_ids
               if not (db_root / d / f"{d}.sqlite").is_file()]
    if len(db_ids) != expected_dbs or missing:
        raise RuntimeError(f"Databases missing or wrong count: {missing}")
    print(f"  {len(questions)} questions {dict(counts)}, "
          f"{len(db_ids)} databases OK")


def main():
    """Download the dev set, unpack it and check it."""
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / "dev.zip"

    print("Step 1: download dev.zip (346 MB)")
    download(dev_zip_url, zip_path)
    actual = sha256_of(zip_path)
    if actual != dev_zip_sha256:
        raise RuntimeError(f"dev.zip: SHA-256 {actual} does not match")
    print("  dev.zip: SHA-256 OK")

    print("Step 2: unpack dev.zip and dev_databases.zip")
    extract(zip_path, out_dir)
    inner_zip = dev_dir / "dev_databases.zip"
    extract(inner_zip, dev_dir)
    # The zip files are not needed once everything is unpacked.
    inner_zip.unlink()
    zip_path.unlink()

    print("Step 3: check the dev set")
    check_dev_set()


if __name__ == "__main__":
    main()
