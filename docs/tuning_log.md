# Tuning log (BIRD train tuning set)

Every prompt or model change made before the BIRD dev run goes here, so
the paper can report exactly how sqAI was tuned and show that dev was
never used for it.

## Rules

- Questions come from BIRD train only (6 databases, cleaned list), picked
  by `evaluation/sample_tuning_set.py` with seed 42: 300 in total, split
  into 200 tune (`data/bird_tune_set.json`) and 100 held-out
  (`data/bird_heldout_set.json`). Never look at dev questions or dev
  scores while tuning.
- Tune set: run after every change. One change per row, same model,
  temperature 0, scored with the official BIRD execution accuracy (EX).
- Held-out set: run only at checkpoints (after a batch of kept changes,
  at most about 3 times in total, and once on the final configuration).
  Never use held-out failures to design a change. If held-out EX drops
  while tune EX rises, the change is overfitting: revert it.
- With 200 questions, one EX score has a 95% interval of about +/-7
  points (+/-10 for the 100 held-out). Treat gains under about 5 points
  as noise unless McNemar's test on the paired questions says otherwise.
- Freeze prompts and settings (record the git commit) before the first
  dev run. No changes after that.

## Baseline

| Date | Git commit | Writer model | Selector model | Tune EX (/200) | Held-out EX (/100) | Notes |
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
- Final tune EX (/200):
- Final held-out EX (/100):
