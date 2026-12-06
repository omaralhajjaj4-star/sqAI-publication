# Data sources

- BIRD dev set (`dev_20240627`: 1,534 questions, 11 SQLite databases), downloaded 6 Dec 2026 from the official link on https://bird-bench.github.io/ (https://bird-bench.oss-cn-beijing.aliyuncs.com/dev.zip, SHA-256 `cdd6d19faeb45a23970b98d3ef6c40a87987c95459c2cf12076897a60cf5a630`). Kept locally in `data/bird/` (gitignored).
- BIRD train (tuning only, never reported as a result), checked 6 Dec 2026. Source: https://bird-bench.oss-cn-beijing.aliyuncs.com/train.zip (8,919,543,554 bytes, Last-Modified 11 Jul 2023, ETag `1FBA2891BD215A42CE1004736AB7F47F-400`). Only part of it is downloaded, by `python -m evaluation.fetch_bird_train`, using HTTP Range requests:
  - `train.json` (9,428 questions, 69 databases, no difficulty labels), SHA-256 `abf17d3def22f56f41b3e139b94bba3fa4a986280abcbf6df2d7f30150695520`
  - `train_tables.json`, SHA-256 `85300c745b263db88a5e0cdf083e8b2427d90272e954bc8c5f92aa1dc66c836b`
  - six databases from the inner `train_databases.zip` (see `evaluation/tuning_config.py`), each checked against the archive's CRC-32. Their SHA-256 values are written to `data/bird/train/fetch_record.json` on download.
- BIRD23-train-filtered (the BIRD team's cleaned train list, 6,601 of 9,428 questions, CC BY-SA 4.0), Hugging Face `birdsql/bird23-train-filtered`, commit `4068469807b255fcfc0816bdd520946fe460d256`, file `data/train-00000-of-00001.jsonl`, SHA-256 `2ee64aa593e1adc59be7d5b9ce2395372a8ee27fdd94a3fb4d2fe09f3cd34bc8`. Every row matches a train.json row exactly (checked 6 Dec 2026).
- BIRD licence: CC BY-SA 4.0 (bird-bench.github.io). `data/bird_tune_set.json` and `data/bird_heldout_set.json` hold question text from BIRD train under the same licence.
