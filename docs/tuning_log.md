# Tuning log (BIRD train tuning set)

Every prompt or model change made before the BIRD dev run goes here, so
the paper can report exactly how sqAI was tuned and show that dev was
never used for it.

## Rules

- Tune only on the 150 questions in `data/bird_tuning_set.json`
  (BIRD train, 6 databases, picked by `evaluation/sample_tuning_set.py`,
  seed 42). Never look at dev questions or dev scores while tuning.
- One change per row. Re-run the full 150 after each change, same model,
  temperature 0.
- Score with the official BIRD execution accuracy (EX).
- With 150 questions, one EX score has a 95% interval of about +/-8
  points. Treat gains under about 5 points as noise unless McNemar's
  test on the paired questions says otherwise.
- Freeze prompts and settings (record the git commit) before the first
  dev run. No changes after that.

## Baseline

| Date | Git commit | Writer model | Selector model | EX (/150) | Notes |
|---|---|---|---|---|---|
| | | | | | |

## Changes

| # | Date | Git commit | Model | Change | Reason (which failures it targets) | EX before | EX after | McNemar p | Kept? |
|---|---|---|---|---|---|---|---|---|---|
| 1 | | | | | | | | | |

## Frozen configuration

- Date frozen:
- Git commit:
- Models:
- Final tuning-set EX:
