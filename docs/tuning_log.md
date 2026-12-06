# Tuning log (BIRD train tuning set)

Every prompt or model change made before the BIRD dev run goes here, so
the paper can report exactly how sqAI was tuned and show that dev was
never used for it.

## Rules

- Questions come from BIRD train only (6 databases, cleaned list), picked
  by `data_prep/sample_tuning_set.py` with seed 42: 300 in total, split
  into 200 tune and 100 held-out (`data/bird_heldout_set.json`). Never
  look at dev questions or dev scores while tuning.
- Prompt examples: the same script then picks 3 of the 200 tune
  questions (seed 42, one per complexity level, only questions with
  evidence and a gold query no longer than the level's median) and
  moves them to `data/bird_prompt_examples.json`. They are the worked
  examples in all three prompts (the level is never shown), so they are
  taken out of `data/bird_tune_set.json`, which keeps 197 questions.
  Train indices 4956 (olympics), 8165 (sales_in_weather) and 2752
  (european_football_1). None come from dev or held-out. For 2752 the
  writer and validator examples use a cleaner query than BIRD's gold
  (same answer on the database: 13, Ajax).
- Tune set: run after every change. One change per row, same model,
  temperature 0, scored with the official BIRD execution accuracy (EX).
- Held-out set: run only at checkpoints (after a batch of kept changes,
  at most about 3 times in total, and once on the final configuration).
  Never use held-out failures to design a change. If held-out EX drops
  while tune EX rises, the change is overfitting: revert it.
- With 197 questions, one EX score has a 95% interval of about +/-7
  points (+/-10 for the 100 held-out). Treat gains under about 5 points
  as noise unless McNemar's test on the paired questions says otherwise.
- Freeze prompts and settings (record the git commit) before the first
  dev run. No changes after that.

## Baseline

| Date | Git commit | Writer model | Selector model | Tune EX (/197) | Held-out EX (/100) | Notes |
|---|---|---|---|---|---|---|
| | | | | | | |

## Changes

| # | Date | Git commit | Model | Change | Reason (which failures it targets) | Tune EX before | Tune EX after | McNemar p | Kept? |
|---|---|---|---|---|---|---|---|---|---|
| 1 | | | | | | | | | |

## Held-out checkpoints

| Date | Git commit | After change # | Held-out EX (/100) | Notes |
|---|---|---|---|---|
| | | | | |

## Frozen configuration

- Date frozen:
- Git commit:
- Models:
- Final tune EX (/197):
- Final held-out EX (/100):
