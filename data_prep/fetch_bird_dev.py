"""Download the BIRD dev set (dev_20240627) into data/bird/.

The official dev.zip is 346 MB, so it is downloaded whole. The script:

1. downloads dev.zip and checks its SHA-256 against docs/data_sources.md;
2. unpacks it into data/bird/dev_20240627/;
3. unpacks the inner dev_databases.zip next to dev.json, giving
   dev_databases/<db_id>/<db_id>.sqlite;
4. checks the question counts and that all 11 databases are present.

Run from the repo root: python -m data_prep.fetch_bird_dev
"""

import json
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path

from data_prep.fetch_bird_train import CHUNK, sha256_of

DEV_ZIP_URL = "https://bird-bench.oss-cn-beijing.aliyuncs.com/dev.zip"
DEV_ZIP_SHA256 = (
    "cdd6d19faeb45a23970b98d3ef6c40a87987c95459c2cf12076897a60cf5a630")

OUT_DIR = Path("data/bird")
DEV_DIR = OUT_DIR / "dev_20240627"

# Expected size of the dev set, by difficulty
EXPECTED_COUNTS = {"simple": 925, "moderate": 464, "challenging": 145}
EXPECTED_DBS = 11


def download(url, path):
    """Stream a large file to disk in chunks."""
    with urllib.request.urlopen(url, timeout=60) as response, \
            open(path, "wb") as out:
        for block in iter(lambda: response.read(CHUNK), b""):
            out.write(block)


def extract(zip_path, target):
    """Unpack a zip, skipping the __MACOSX folders macOS adds."""
    with zipfile.ZipFile(zip_path) as archive:
        members = [m for m in archive.namelist()
                   if not m.startswith("__MACOSX")]
        archive.extractall(target, members)


def check_dev_set():
    """Stop the script if the questions or databases are not as expected."""
    questions = json.loads((DEV_DIR / "dev.json").read_text("utf-8"))
    counts = Counter(q["difficulty"] for q in questions)
    if dict(counts) != EXPECTED_COUNTS:
        raise RuntimeError(f"Unexpected question counts: {dict(counts)}")

    db_root = DEV_DIR / "dev_databases"
    db_ids = {q["db_id"] for q in questions}
    missing = [d for d in db_ids
               if not (db_root / d / f"{d}.sqlite").is_file()]
    if len(db_ids) != EXPECTED_DBS or missing:
        raise RuntimeError(f"Databases missing or wrong count: {missing}")
    print(f"  {len(questions)} questions {dict(counts)}, "
          f"{len(db_ids)} databases OK")


def main():
    """Download, unpack and check the dev set."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = OUT_DIR / "dev.zip"

    print("Step 1: download dev.zip (346 MB)")
    download(DEV_ZIP_URL, zip_path)
    actual = sha256_of(zip_path)
    if actual != DEV_ZIP_SHA256:
        raise RuntimeError(f"dev.zip: SHA-256 {actual} does not match")
    print("  dev.zip: SHA-256 OK")

    print("Step 2: unpack dev.zip and dev_databases.zip")
    extract(zip_path, OUT_DIR)
    inner_zip = DEV_DIR / "dev_databases.zip"
    extract(inner_zip, DEV_DIR)
    # The archives are no longer needed once unpacked
    inner_zip.unlink()
    zip_path.unlink()

    print("Step 3: check the dev set")
    check_dev_set()


if __name__ == "__main__":
    main()
