# Tuning log (BIRD train tuning set)

> Layout note (2026-12-09): the repo was reorganised after this log was
> written, so the paths below are the old ones. `baseline/`,
> `selector_test/` and `pipeline_test/` are now under `tests/tuning/`,
> `dev_test/` and `heldout_test/` under `tests/final/`. Their question
> sets are in `data/`, their notebooks in `notebooks/`, figures in
> `figures/` and results in `results/` (`results/tuning/`,
> `results/final/`, `results/ablation/`), as listed in the README.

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
  S6 added two more writer-only examples by hand, train 1770
  (restaurant) and 1854 (soccer_2016), so the tune set now keeps 195
  questions. The baseline and selector test sets were drawn from the 197
  before that and stay as saved.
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
| S5 | 2026-12-07 | 8ce1646 | The validator's result check (axis 4) now lists five precise checks, plus two rules against false rejections. Wording only, see S5 below. | The validator passed 71 of the 91 wrong runs in the selector test without a retry, and wrongly failed one right answer. | `sqai/prompts.py` |
| S6 | 2026-12-07 | b652639 | Two harder worked examples added to the writer prompt (train 1770 and 1854), one rule line added, and the opening paragraph shortened. Writer prompt only, see S6 below. | All three old examples were short and easy, and the writer kept making the mistakes the validator now checks for (S5). | `sqai/prompts.py`, `data/bird_prompt_examples.json`, `data/bird_tune_set.json`, `data_prep/sample_tuning_set.py` |
| S7 | 2026-12-07 | ea4ecb1 | Put the supervisor in front of the BIRD graph (`sql_graph`): supervisor -> writer -> executor. Only questions it routes to SQL reach the writer; a supervisor API error leaves the question out of the log to be rerun. The router model (`SQAI_ROUTER_MODEL`) is saved in each run's manifest. | The selector test ran with the supervisor on (through the chat graph), so the BIRD runs now match it. The supervisor itself is unchanged since S1. | `sqai/graph.py`, `evaluation/bird_run.py`, `sqai/state.py`, `README.md`, `.env.example` |
| S8 | 2026-12-07 | c7d279d | A test, not a pipeline change: S5 + S6 checked on a fresh 50 tune questions (`pipeline_test/`), old prompts vs new, no selector, supervisor on. See S8 below. | The S5 and S6 rules were written from the selector test failures, so a rerun on those 50 would overstate the gain. | `pipeline_test/`, `evaluation/bird_data.py`, `.gitignore` |

### S5: a stricter validator

**Motivation.** After S3 the validator sees the column names, the row
count and up to 5 rows of the first result. In the selector test (50
tune questions, 4 models, 2 conditions, 400 runs) 91 runs were wrong,
and the validator passed 71 of them on the first try. Most of these
mistakes could be seen from the question, the evidence and the first
rows alone, without the gold answer:

1. An empty result was passed, even though the prompt already had an
   empty-result example (train 765).
2. Extra helper columns were returned next to the asked ones, such as a
   label next to the rating or the rating next to the title (train
   1687, 737, 8195).
3. An integer was divided by an integer, so SQLite dropped the
   decimals (an average age of 24 instead of 24.985) (train 4970,
   8195).
4. The evidence formula was flipped: the top and bottom of a
   percentage were swapped, giving 80.0 instead of 0.17 (train 1699).
5. The filter was applied after a global maximum instead of before it,
   which returned nothing (train 765).

It also failed one right answer: qwen3.8-flash on train 1824 wrote
exactly the evidence formula (`HAVING COUNT(Season_Year) > 1`), the
validator said it did not check that the seasons were consecutive, and
the retries moved away from the right answer.

**Change.** The old axis 4 had one general sentence on empty results
and ill-fitting results. It now reads:

> 4. Result fit — Does the result look like an answer to the question?
> Go through each check below. If one clearly applies, fail with
> failure_type "semantic" and say what to change.
> a. Empty result: a row count of 0 almost always means a filter value
> does not match the data (a date or text written in another format) or
> a filter in the wrong place (see e). Fail it unless the question
> itself says there may be no match.
> b. Only the asked columns: return one column for each thing the
> question asks for, and nothing else. Fail a result with extra columns
> such as ids, names, counts, or the value used only to sort, filter or
> pick the top row, unless the question asks for that value too.
> c. Integer division: in SQLite an integer divided by an integer drops
> the decimals (7 / 2 gives 3). If the query divides with / for an
> average, ratio or percentage, and neither side is a REAL
> (CAST(... AS REAL), or a number such as 100.0 or 29.0), fail it and
> ask for CAST(... AS REAL) on the top of the division. AVG() already
> keeps the decimals.
> d. Evidence formula: if the evidence gives a formula (for example
> DIVIDE(COUNT(x WHERE ...), COUNT(y)) * 100), check that the query
> uses the same top part, bottom part and scaling, the right way round,
> and filters the bottom part the way the evidence says. Fail it if
> they are swapped or changed.
> e. Filter before the top value: when the question asks for the
> highest or lowest value within a group ("the PG movie with the
> richest actor"), the group's filter must apply before MAX, MIN or
> ORDER BY ... LIMIT. Fail a query that takes the top value over the
> whole table in a subquery and only then filters, since it finds the
> wrong row or none at all.
> Do not fail a result for anything else here: column names or
> aliases, column order, row order when no order is asked for,
> DISTINCT, or the number of decimals are all fine.

Two rules were added to the end of the rules list, to keep false
rejections down (train 1824):

> - The evidence defines what words in the question mean. A query that
> follows the evidence is right even if the question seems to ask for
> more (e.g. evidence "2 consecutive seasons refers to count(year) >
> 1" makes HAVING COUNT(year) > 1 correct). Never fail it for that.
> - A wrong failure costs a retry that can turn a right answer wrong.
> Only fail when you can point to the exact problem in the query or the
> result; when in doubt, pass it.

Check (a) to (e) map to failures 1 to 5 above. The validator prompt
grows from about 1,850 to 2,330 tokens (o200k_base tokenizer, before
the query, evidence, plan and rows are filled in).

**Not changed.** The validator still never sees the gold query or the
gold result, and it does not rewrite SQL. Axes 1 to 3 (syntax, query
plan, semantic match), the four worked examples, the output format,
the executor code, the number of rows shown (5) and the retry cap
(max_attempts = 3) are the same. The writer prompt is not touched by
this change.

**To evaluate.** Rerun the same 50 selector test questions on the same
4 models without the selector (the S4 pipeline), and compare with the
no-selector results: EX per model (McNemar on the paired questions),
how many wrong runs the validator now fails, and how many right first
answers it now wrongly fails.

### S6: harder writer examples

**Motivation.** The three writer examples (train 4956, 8165, 2752) are
all short, and none shows a percentage, a division or a top value
inside a group. These are the same mistakes S5 asks the validator to
catch, and it is cheaper if the writer gets them right the first time.

**Change.** Two examples were added to the writer prompt only (the
validator keeps its four):

- Train 1770 (restaurant, level 3, nested query): "the most popular
  restaurant serving Asian foods in San Francisco". Shows the filter
  applied inside the MAX subquery as well as outside, and only the name
  returned.
- Train 1854 (soccer_2016, level 3, three tables): "among the players
  born in 1977, what is the percentage of the players with a role as a
  captain?". Shows an evidence formula followed as written, with
  CAST(... AS REAL) on the top of the division.

Both use BIRD's gold query unchanged (it runs on the train database and
gives 'the house' and 18.90). They were picked by hand from the 97
tune questions that neither the baseline 50 nor the selector test 50
used, from the level 3 end of the complexity proxy, with evidence,
showing at least one of the S5 failure classes. None of the 91 wrong
runs in the selector test is on these questions, since they were never
in a test set. They are moved out of the tune set the same way as the
first three: `data_prep/sample_tuning_set.py` now adds them to
`data/bird_prompt_examples.json` and the tune set keeps 195 questions.
Rerunning the script gives the same held-out set as before.

One rule line was added: "Return only the columns the question asks
for. When dividing, CAST the top to REAL so the decimals are kept." The
opening paragraph was cut from five sentences to three, with no change
in meaning.

The writer prompt goes from about 830 to 1,270 tokens (o200k_base, before
the schema is filled in), so about 440 more input tokens for each writer
call: 1 call per question, up to 3 with retries.

**Not changed.** The schema selector and validator prompts, the
writer's output format, the three old examples and all code outside
the files above.

**To evaluate.** Same as S5: rerun the 50 selector test questions on
the same 4 models without the selector. S5 and S6 are separate commits
(8ce1646, b652639), so to tell their effects apart run S5 alone first
(checkout 8ce1646), then S5 + S6.

### S8: the pipeline test on a fresh 50

**What.** S5 (stricter validator) and S6 (harder writer examples) are
tested together on 50 tune questions no earlier test has used, with the
same 4 models. Two conditions, 4 x 50 x 2 = 400 question-runs:

- **before**: the sqai code of a9ef403 (S4: no selector, old validator
  and writer prompts). The runner copies `sqai/` out of that commit with
  `git archive` and loads it instead of the repo's own.
- **after**: the current code (S5 + S6, commit b652639 and later; S7
  only changes the BIRD graph, which this runner does not use).

Both go through the chat graph with no selector, as the selector test
did, so the supervisor is on in both. The runner reuses the selector
test runner (same log rows, manifest with commit check, rerun of
missing questions, supervisor API errors left out of the log).

**Why a new subset.** The S5 checks and the S6 examples were written
from the failures on the selector test 50. Rerunning on those questions
would overstate the gain, so the test uses questions the rules never
saw.

**The set.** `pipeline_test/bird_pipeline_test_set.json`, drawn by
`python -m pipeline_test.sample_pipeline_set` (seed 42). It takes the 95
tune questions not in the baseline 50 or the selector test 50 (the prompt
examples and the held-out set are already outside the tune set, and dev
uses other databases) and draws by level, with the same mix as the
baseline: 13 level 1, 22 level 2, 15 level 3. Too few questions are left
to match the database mix as well; it comes out as european_football_1
6, movie 7, olympics 8, restaurant 9, sales_in_weather 12, soccer_2016 8.
Overlap with the baseline, selector test, prompt examples and held-out
sets is 0.

Train indices: 740, 742, 743, 744, 745, 755, 770, 1673, 1675, 1689, 1690, 1701, 1749, 1752, 1765, 1783, 1817, 1830, 1841, 1865, 1971, 1979, 2003, 2024, 2757, 2780, 2783, 2785, 2792, 2793, 4931, 4947, 4977, 4985, 5002, 5006, 5042, 5064, 8137, 8138, 8177, 8190, 8193, 8198, 8199, 8202, 8204, 8208, 8212, 8216.

**To evaluate.** `pipeline_test/pipeline_analysis.ipynb`: EX per model
with an exact McNemar test and Holm correction, plus retries,
recoveries and false rejections (a right first answer sent back) per
condition. S5 and S6 change together here, so this test cannot say
which of the two caused a change.

### S9: an empty result always gets a retry

**Motivation.** A query that returns 0 rows is almost always wrong on
BIRD, but the retry only happened if the validator model failed it
(rule 4a), and the validator sometimes passed empty results.

**Change.** `executor_node` in `sqai/sql_agents.py` now sends a 0-row
result back in code, before the validator is asked, as long as an
attempt is left. The writer gets the reason as its previous error: the
query ran but returned 0 rows, so a filter value probably does not
match the data or a filter is in the wrong place. On the last attempt
an empty result goes to the validator as before. `max_attempts` stays
at 3. This also applies with the validator switched off, and it saves a
validator call on every empty result.

### S10: one row for top values

**Motivation.** For "highest", "most" and similar questions BIRD's gold
returns one row, while the writer sometimes returned every tied row.

**Change.** One writer rule: "For the highest, lowest, most or least of
something, return one row with ORDER BY ... LIMIT 1, not every tied row,
unless the question asks for all of them." The restaurant example (train
1770) showed the opposite pattern (`review = (SELECT MAX(review) ...)`),
so it now filters, sorts by review and keeps one row. It still gives
'the house' on the database. No held-out or test question was used to
write the rule or the example.

**Not tested on their own.** S9 and S10 have no before/after run on any
set; the final configuration was only checked as one condition on the
held-out set (S11). The paper must not claim they help. The evidence
for the validator and the retry comes from the dev ablation (without
validator, without retry).

The writer prompt goes from 1,272 to 1,298 tokens (o200k_base, before
the schema is filled in).

### S11: the held-out run

**What.** The 100 held-out questions (`data/bird_heldout_set.json`) on
the final pipeline: supervisor on, no selector, the S5 validator, the S6
examples, S9 and S10. Same 4 writers, one condition, 400 question-runs.
`heldout_test/run_heldout.py` reuses the selector test runner (same log
rows, manifest with the commit hash, refuses to add to a log from
another commit, reruns only missing questions) and prints a token and
cost estimate first (about 2.4M in, 0.24M out, under about $1 for the
writers). `heldout_test/build_dataset.py` reuses the pipeline test
builder and writes `heldout_test/results/heldout_dataset.csv` with the
same columns as the other stages.

**Leakage check (free, no model calls).** None of the 100 held-out
questions is one of the 5 prompt examples (by train index), none
appears in any prompt in `sqai/prompts.py`, and none shares even an
8-word run with a prompt. They do come from the same 6 train databases
as the examples, as the tune set does.

**Run once**, on the frozen commit, from the repo root:
`python -m heldout_test.run_heldout`, then
`python -m heldout_test.build_dataset`.

## How each stage is analysed

Agreed with Omar on 2026-12-07. Each tuning stage answers one question
and has one notebook with the same sections, so the stages read the same
way in the paper:

Every notebook also saves `metrics_by_condition.png`: EX and Soft F1 per
model and condition with 95% CIs (added at Omar's request, 2026-12-07).

| Stage | Notebook | Figure 1 | Figure 2 |
|---|---|---|---|
| Baseline | `baseline/baseline_analysis.ipynb` | `ex_difference.png`: change in EX without the supervisor | `supervisor_held_back.png`: questions held back, and how many were right once sent to SQL |
| Selector test | `selector_test/selector_analysis.ipynb` | `ex_difference.png`: change in EX without the selector | `selector_missed_tables.png`: questions where the selector missed a needed table |
| Pipeline test | `pipeline_test/pipeline_analysis.ipynb` | `ex_difference.png`: change in EX with the new prompts | `validator_before_after.png`: wrong first answers caught vs right ones sent back |
| Held-out 100 | not built yet (no run) | EX and Soft F1 per model with CI | Retries: wrong first answers fixed vs right ones broken |

Metrics in every notebook:

- **EX** (BIRD's own scorer), the headline.
- **Soft F1** (BIRD Mini-Dev's own function, `evaluation/official/soft_f1.py`),
  the only partial-credit measure. It replaced row-Jaccard, which no
  published BIRD work reports. A failed query scores 0.
- **Exact McNemar test** per model on the paired EX, Holm corrected
  across the 4 models.
- **Paired bootstrap 95% CI** of the EX change, resampling questions
  (10,000 resamples, seed 42). The 6 train databases are too few for a
  database-clustered bootstrap; that one is kept for the dev run.
- Soft F1 (Wilcoxon signed-rank), retries and recoveries are
  secondary and exploratory, shown as tables.

Level and database breakdowns are left out at n = 50 (4 to 12 questions
per cell) and kept for the dev run.

## Held-out checkpoints

| Date | Git commit | After change # | Held-out EX (/100) | Notes |
|---|---|---|---|---|
| | | | | |

## Frozen configuration

Facts read from the repo; the date and the freeze commit are left for
the day the freeze is made.

- Date frozen:
- Git commit: to be set at the freeze. The held-out run used 3a549d0,
  and `sqai/` has not changed since.
- Models (BIRD graph: supervisor, writer, validator; no selector):
  supervisor and validator `openai/gpt-oss-20b` on DeepInfra (bf16, low
  reasoning, no fallback hosts). Writers, thinking off, temperature 0,
  `max_tokens` 2048, `max_attempts` 3: `deepseek-flash` (DeepSeek),
  `zai-org/glm-5.3-flash` and `qwen/qwen3.8-flash` (Novita),
  `google/gemma-4-31b-it` (DeepInfra, fp8, no fallback hosts).
- Libraries: pinned in `requirements.txt`. Each run's manifest saves the
  date, the Python version and every installed library.
- Final tune EX (/197): not recorded in the repo.
- Final held-out EX (/100): deepseek-flash 85, gemma-4-31b-it 86,
  glm-5.3-flash 79, qwen3.8-flash 86 (from
  `heldout_test/results/heldout_dataset.csv`).
