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

## Changes for the selector test (2026-12-07)

These three changes were designed from the 50 baseline questions
(`baseline/bird_baseline_set.json`) and are tested on a fresh 50 from the
tune set (`selector_test/bird_selector_test_set.json`, no overlap with the
baseline, prompt examples or held-out). They change the pipeline the old
baseline results in `baseline/results` and `baseline/results_no_supervisor`
were made with; those results stay as recorded, and the new results are
only compared with each other. All three apply to both selector test
conditions (inclusive selector and no selector).

| # | Date | Git commit | Change | Why | Files |
|---|---|---|---|---|---|
| S1 | 2026-12-07 | a896574 | Removed the supervisor's clarification route. It can now only send a message to sql_question or conversational. | The clarification route wrongly held back 23 of 200 baseline runs, and 21 of those were right once sent to SQL. | `sqai/supervisor.py`, `sqai/prompts.py`, `sqai/chat_graph.py`, `sqai/state.py` |
| S2 | 2026-12-07 | 7fcb825 | The schema selector prompt now aims for more tables rather than fewer: when unsure include the table, always include bridge tables, prefer a superset. Wording only, no column names. The examples follow the new rule. | The selector missed a table the gold SQL needed in 13 of the 52 SQL failures. | `sqai/prompts.py` |
| S3 | 2026-12-07 | a6dafc2 | The executor now runs the query first and gives the validator the column names, row count and up to 5 rows (values cut to 50 characters). An empty or ill-fitting result can send it back for another try; an SQL error still does. The cap stays at max_attempts = 3. | The validator never saw any rows, and nothing reacted to an empty result. | `sqai/sql_agents.py`, `sqai/database.py`, `sqai/prompts.py` |
| S4 | 2026-12-07 | a9ef403 | Removed the schema selector from the BIRD graph (`sql_graph`); the writer now reads the full schema. The chat graph and the selector test runners keep it, so their results can still be rerun. | On the 50 selector test questions, EX without the selector vs with it: deepseek-flash 0.76 vs 0.74, gemma-4-31b-it 0.82 vs 0.78, glm-5.3-flash 0.78 vs 0.72, qwen3.8-flash 0.84 vs 0.74. No difference was significant, but none got worse and the runs used fewer tokens. The largest dev schema is about 4.7k tokens. | `sqai/graph.py`, `sqai/sql_agents.py`, `evaluation/bird_run.py`, `README.md` |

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
