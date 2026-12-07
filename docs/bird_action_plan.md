# Action plan: evaluating sqAI on BIRD

Status: plan only, no code written yet. Facts checked on 6 December 2026; sources at the end.
Revision 7 (6 Dec 2026, sections 7–8): Gemma 4 31B added as a fourth writer, via OpenRouter pinned to DeepInfra fp8, thinking off.
Revision 6 (6 Dec 2026, sections 7–8): three writers (GLM 5.3 Flash, DeepSeek V4.1 Flash, Qwen3.8 Flash); gpt-oss-20b helper (router, selector, validator) via OpenRouter pinned to DeepInfra bf16, reasoning low.
Revision 2: PostgreSQL / Mini-Dev route dropped. The evaluation now follows the standard BIRD protocol on the original SQLite files.

## 1. The protocol in one paragraph

Run sqAI on the **full BIRD dev set (1,534 questions, 11 SQLite databases)**, **with the oracle evidence** in the prompt, and score it with the **official BIRD `evaluation.py` (execution accuracy, EX)** at the official 30 s timeout. This is the setup used by the BIRD authors (Li et al., 2023) and by the multi-agent systems sqAI will be compared against, such as MAC-SQL (Wang et al., 2025), and by recent replication work (Beskorovainyi, 2026). The BIRD test set is hidden and only scored through submission, so dev is the standard split for papers.

## 2. Why dev, and why not the other splits

| Split | Size | Verdict |
|---|---|---|
| Train | 9,428 pairs, 69 DBs | No training, but a 300-question slice (200 tune / 100 held-out, 6 DBs, ~110 MB of the 8.9 GB zip) is used to tune prompts so dev stays untouched. See `docs/tuning_log.md`. |
| **Dev** | **1,534 pairs, 11 DBs** | **Use this.** The split published papers report. |
| Dev-1106 (cleaned, Nov 2025) | dev with refined questions, evidence and SQL | Newer and cleaner, but almost none of the comparison papers use it. Optional second run (see section 9). |
| Mini-Dev | 500 pairs | A subset. Not what comparable papers report. Dropped. |
| Test | hidden | Submission only. Out of scope. |

"BIRD is a lot" only applies to train (33.4 GB with all 95 databases). The dev package is 11 databases; train never has to be downloaded.

**Version to pin:** the current dev package from the BIRD site (`dev_20240627`, the one used by Beskorovainyi, 2026). Record the file hash in the run manifest.

## 2a. What published papers evaluate on (verified against each paper, 6 Dec 2026)

| Paper (arXiv) | BIRD split | BIRD Qs / DBs | Evidence | Other benchmarks | Subset used? |
|---|---|---|---|---|---|
| BIRD, Li et al. 2023 (2305.03111) | dev + test | 1,534 / 11 dev; 1,789 / 15 test | Both with and without | n/a | No |
| DIN-SQL, Pourreza & Rafiei 2023 (2304.11015) | dev + test | full dev | Yes (as hint) | Spider dev 1,034 / 20 DBs, test 2,147 / 34 | Ablations on Spider dev only |
| DAIL-SQL, Gao et al. 2023 (2308.15363) | none | n/a | n/a | Spider dev 1,034, Spider-Realistic 508 | No |
| MAC-SQL, Wang et al. 2025 (2312.11242) | dev + test | full dev | Yes | Spider dev 1,034, test | No; ablations on full BIRD dev |
| CodeS, Li et al. 2024 (2402.16347) | dev + test | 1,534 dev | Both with and without | Spider dev 1,034, Spider-DK/Syn/Realistic, Dr.Spider | No |
| CHESS, Talaei et al. 2024 (2405.16755) | dev + test | full dev | Yes | Spider test | **147-question subsample (SDS, 10% per DB) for ablations only** |
| MCS-SQL, Lee et al. (2405.07467) | dev + test | full dev | Yes | Spider dev + test | No; ablations on full BIRD dev |
| E-SQL, Caferoğlu & Ulusoy (2409.16751) | dev + test | 1,534 dev; 1,789 test | Yes | Spider test 2,147 | No |
| CHASE-SQL, Pourreza et al. (2410.01943) | dev + test | full dev | Yes | Spider test | No; ablations on full BIRD dev |
| XiYan-SQL, Gao et al. 2024 (2411.08599) | dev | 1,534 / 11 | Not stated | Spider test, SQL-Eval (PostgreSQL, 304), NL2GQL | No |
| Alpha-SQL, Li et al. (2502.17248) | dev | 1,534 | Yes (hint) | Spider dev 1,034 | **Same 147 SDS for ablations only** |
| OmniSQL, Li et al. (2503.02240) | dev | 1,534 | Yes | Spider dev/test, Spider2.0-SQLite 135, EHRSQL, ScienceBenchmark, Spider-DK/Syn/Realistic | No |
| Arctic-Text2SQL-R1, Yao et al. 2025 (2505.20315) | dev + test | 1,534 dev | Yes | Spider test 2,147, Spider2.0-SQLite, Spider-DK, EHRSQL, ScienceBenchmark | No |
| Beskorovainyi 2026 (2606.29733) | dev (dev_20240627) | 1,534 | Yes | none | No |

**Takeaway:** every BIRD paper checked reports the **full original dev set: 1,534 questions, 11 SQLite databases, with evidence**, scored by EX. None uses Mini-Dev or dev-1106 for its headline number. The only accepted shortcut is the **147-question SDS subset, and only for ablations** (CHESS; Alpha-SQL). Most papers also report **Spider** (dev 1,034 / 20 DBs, or test 2,147 / 34 DBs) as a second benchmark.

**What this changes in the plan:**
- Headline runs (full sqAI and zero-shot, both models) stay on the full 1,534.
- Ablations run on a fixed 300-question subset of dev, not the CHESS 147 SDS (decided 6 Dec 2026; see section 5).
- Spider as a second benchmark is common, not mandatory. Worth adding if budget allows, because a reviewer may ask whether sqAI generalises beyond BIRD.

Venues: only BIRD (NeurIPS 2023) and MAC-SQL (COLING 2025) were confirmed on publisher pages so far. The rest are cited by arXiv id here; confirm each venue on the publisher page before it goes in the reference list.

## 2b. How recent papers test their systems (Dec 2024 to Dec 2026, checked against each paper, 6 Dec 2026)

Section 2a covers *what* papers run on. This covers *how* they score and report it. Eight papers, chosen for being recent, peer-reviewed where possible, and close to sqAI (multi-agent or LLM pipelines).

| Paper | Venue | BIRD split | Other benchmarks | Metrics | Ablation | CIs / significance | Error analysis | Models |
|---|---|---|---|---|---|---|---|---|
| MAC-SQL (Wang et al., 2025) | COLING 2025 | dev + test | Spider dev + test | EX, VES, EM; EX by difficulty; tokens per full run (~10M BIRD dev) | Selector, decomposer, refiner (full dev, by difficulty); 0/1/2-shot; oracle schema | None | Gold error 30%, semantically correct 14%, schema linking 2%; 8 types in a figure | GPT-4, GPT-3.5-Turbo, SQL-Llama 7B |
| CHASE-SQL (Pourreza et al., 2025a) | ICLR 2025 | dev + test | Spider test | EX only; selector accuracy; upper bound | Selector, value retrieval, fixer, each CoT path, synthetic examples | None | Correct 72.9%, right query not picked 10.4%, no correct candidate 6.7%, wrong gold 10.0% | Gemini 1.5 Pro, Claude 3.5 Sonnet, Mistral Large; tuned Gemini Flash selector |
| OpenSearch-SQL (Xie et al., 2025) | SIGMOD 2025 | dev + test | Spider test | EX, R-VES (test); EX by difficulty; time and tokens per module | 11 modules removed one at a time (Mini-Dev) | None | Qualitative hallucination types, no percentages | GPT-4o, GPT-4, GPT-4o-mini |
| Alpha-SQL (Li et al., 2025a) | ICML 2025 | dev (1,534) | Spider dev | EX only | 5 actions removed one at a time (147 SDS) | None | None of its own | Qwen2.5-Coder 7B/14B/32B, Phi-4 |
| OmniSQL (Li et al., 2025b) | PVLDB 18(11) | dev (1,534) | Spider dev/test, Spider2.0-SQLite, EHRSQL, ScienceBenchmark, Spider-DK/Syn/Realistic | EX, test-suite accuracy; greedy vs majority vote of 8 | Training data mix, data scale, LoRA vs full | None | None | OmniSQL 7B/14B/32B (Qwen2.5-Coder) |
| Reasoning-SQL (Pourreza et al., 2025b) | COLM 2025 | dev + test | Spider, Spider-DK, Spider-Syn | EX, EX on filtered schema, syntax-valid rate, schema Jaccard; EX by difficulty; cost per question | Each reward term; SFT vs RL | None | None | Qwen2.5-Coder 3B/7B/14B; Gemini for schema linking |
| GBV-SQL (Chen et al., 2026) | ACL 2026 | dev (1,534) + 577 gold-error subset | Spider dev + test | EX, VES; EX by difficulty | Planner, generator, CoT, back-translation validator, checker | None (temperature 0) | 3-level taxonomy (SQL / question / database side); 37.6% of dev items had gold errors; two annotators, Cohen's kappa 0.86 | DeepSeek-V3, GPT-4o |
| Beskorovainyi (2026) | arXiv preprint | dev (1,534, dev_20240627) | None | EX; tokens and calls per question; p95 latency; gained / lost items; contamination probe | Schema linking (lexical, embedding), self-correction, self-consistency | **Exact McNemar with Holm correction; database-clustered bootstrap 95% CI; rerun flip counts** | Executes-but-wrong vs fails vs gold failure (5 gold queries fail) | Qwen2.5-Coder, CodeLlama, Llama 3.1 8B, Llama 3.3 70B |

Plain meanings: **EX** = predicted rows match the gold rows. **VES / R-VES** = EX weighted by how fast the query runs compared with the gold query. **EM** = the SQL text matches the gold SQL. **Test-suite accuracy** = EX checked on several altered copies of the database, so lucky matches fail. **Oracle schema** = the system is handed the correct tables, giving an upper bound for the selector. **Cohen's kappa** = agreement between two human labellers beyond chance (1 = perfect). **Clustered bootstrap** = resampling whole databases, not single questions, because questions on the same database succeed or fail together.

**What is standard (must report):** EX on the full 1,534 dev, EX by difficulty, comparison with published systems on the same split, and a remove-one-component ablation (8/8 papers ablate).

**Common extras:** VES or R-VES (3/8), Spider as a second benchmark (7/8), an error analysis with a "gold is wrong" category (4/8), cost or tokens (4/8), oracle or upper-bound runs (2/8).

**Rare:** confidence intervals and significance tests (1/8, a 2026 preprint). The plan's CIs and McNemar test go beyond the norm, which helps with criticism 2.

**Gaps a reviewer would flag in sections 5 and 6** (fixes 1, 2, 3, 5 and 6 adopted on 6 Dec 2026; VES and Spider stay out, see section 8):
1. **Wilson CIs assume questions are independent.** They are not: 1,534 questions sit in 11 databases. Use a database-clustered bootstrap (Beskorovainyi, 2026); keep McNemar for paired comparisons and add Holm correction when several are run.
2. **No error analysis.** Add a hand-labelled sample of wrong answers (e.g. 100) with a gold-error category, labelled by two people with Cohen's kappa (as in GBV-SQL). This also answers the single-judge criticism.
3. **Ablations on the 147 SDS cannot be put beside MAC-SQL's**, which ran on full dev by difficulty. The SDS has only 12 challenging questions, so per-difficulty ablation numbers on it mean little. Either run ablations on full dev or report SDS ablations overall only.
4. **VES is dropped.** MAC-SQL, the main anchor, reports it. Fine to leave out, but say why in the paper (timing noise), not just in the plan.
5. **Retry "recovery rate" is not a standard metric.** Report it as gained / lost items from the correction step (Beskorovainyi, 2026) plus the no-validator ablation (CHASE-SQL's fixer ablation is the precedent).
6. **API non-determinism.** Temperature 0 on hosted APIs still flips answers (up to 3.65% for Llama 3.3 70B). A second pass on a subset, reporting flip counts, covers this cheaply.
7. **Spider** is reported by 7/8. Still optional, but expect the question.

## 3. What changes in sqAI (SQLite instead of Postgres MCP)

**Concept, plainly:** a SQLite database is a single file. BIRD gives one file per database (`dev_databases/<db_id>/<db_id>.sqlite`). So "switching database per question" just means opening a different file. No server, no MCP, nothing to install.

| File | Change |
|---|---|
| `sqai/database.py` (new) | Three small functions: `get_db(db_id)` returns a cached LangChain `SQLDatabase` for that file; `explain(sql, db_id)` runs `EXPLAIN QUERY PLAN`; `run_query(sql, db_id)` runs the query on a **read-only** connection (`file:...?mode=ro`) with a 30 s timeout. Replaces every MCP call. |
| `sqai/sql_agents.py` | Use `database.py` instead of the global Postgres `db` and `call_mcp_tool`. Delete the restricted `eval()` on MCP output (rows now come back as Python tuples). Retry cap becomes one constant `max_attempts` (3 attempts in all, set in `sqai/state.py`); remove the double `retry_count` increment on writer exceptions. Bridge-table search uses SQLite foreign keys (works the same through SQLAlchemy). |
| `sqai/state.py` | Add `db_id` and `evidence`. |
| `sqai/prompts.py` | `SQL_PROMPT` gets an `{evidence}` slot and says "SQLite dialect". Validator prompt says "SQLite query plan" instead of Postgres EXPLAIN. |
| `sqai/llm.py` | Done 6 Dec 2026: one model per role from `.env` (`SQAI_ROUTER_MODEL`, `SQAI_SELECTOR_MODEL`, `SQAI_WRITER_MODEL`, `SQAI_VALIDATOR_MODEL`, `SQAI_CODER_MODEL`, format `provider:model`). No hardcoded IDs (section 7). |
| `sqai/graph.py` | Add `sql_graph`: schema_selector → sql_writer → executor (retry loop) → END. Same nodes; no supervisor, EDA or dashboard. |
| `evaluation/bird_run.py` | CLI: `python -m evaluation.bird_run --condition full --limit 20`. Runs dev questions through `sql_graph`, writes `predict_dev.json` in the official format (`sql\t----- bird -----\tdb_id`) plus a per-question log. Resumable after a crash. Small thread pool to run several questions at once. |
| `evaluation/bird_baseline.py` | Zero-shot baseline: one LLM call, same model, full schema, evidence, no selector, validator or retries. |
| `evaluation/bird_score.py` | Calls the official `evaluation.py` unchanged, then adds confidence intervals, McNemar tests and the diagnostics in section 6. |
| `data_prep/sample_ablation_set.py` | Picks the 300-question ablation subset (section 5) and saves the ids to `data/bird_ablation_set.json`. Run once, commit the json. |
| `evaluation/official/` | Copy of BIRD's `evaluation.py`, untouched, with its source URL and licence noted. |

**Wiring to many databases (11 dev, 6 train).** sqAI never holds a connection to "the" database. Every BIRD question already carries its database name (`db_id`, for example `california_schools`) in the JSON. The path is:

1. The runner reads one question and puts `db_id` and `evidence` into the graph state, with the folder for the split (`SQAI_DB_ROOT`, e.g. `data/bird/dev_20240627/dev_databases` or `data/bird/train/train_databases`).
2. `database.get_db(db_id)` opens `<root>/<db_id>/<db_id>.sqlite` read-only and caches it, so each of the 11 files is opened once per run, not once per question.
3. Schema selector: lists that database's tables from `get_db(db_id)` and picks the relevant ones; bridge tables come from that file's foreign keys.
4. SQL writer: gets the scoped schema of that database only.
5. Executor: `explain(sql, db_id)` and `run_query(sql, db_id)` hit the same file.

Minimum code change: the module-level `db` in `sql_agents.py` becomes `get_db(state["db_id"])` in the three nodes that use it; nothing else in the agents changes. Train and dev use the same code; only `SQAI_DB_ROOT` differs. Parallel workers are safe because each opens its own read-only connection.

The three near-identical `eval_sql_*.py` scripts are replaced by the one CLI. The Streamlit GUI keeps working by pointing it at any `.sqlite` file.

**Why skip the supervisor in evaluation:** every BIRD question is a SQL question. If the supervisor asks a clarifying question, no SQL comes out and the item scores 0 for a reason that has nothing to do with SQL quality. State this in the method section.

**Update (2026-12-07):** the clarification route has been removed (see `docs/tuning_log.md`, change S1). The supervisor now only routes to SQL or a plain reply.

**Why the paper loses nothing by dropping MCP:** MCP was only a transport for EXPLAIN and execution. The validation idea (plan check + LLM verdict) stays; only the plumbing changes.

## 4. Protocol details reviewers check

- **Evidence:** included, as in the standard "with knowledge" setting. Optional: one run without evidence for the one-model ablation, since the BIRD paper reports both.
- **Temperature 0, one sample per question** (no self-consistency). Say so; the BIRD leaderboard groups systems by number of candidates.
- **Official scorer untouched.** EX = 1 if the set of predicted rows equals the set of gold rows (row order and duplicates ignored), 0 on error or timeout.
- **Timeout:** 30 s, the default in the official script.
- **Gold sanity check first:** score the gold SQL against itself. A few dev gold queries are known to fail (Beskorovainyi, 2026, reports five); report how many and leave them counted as wrong, the same as everyone else.
- **Read-only databases:** writes are blocked by opening every file with `mode=ro`.
- **Annotation noise:** Jin et al. (2026) show BIRD dev has substantial annotation errors that shift rankings by up to 9 places. Cite as a limitation of the benchmark, not of sqAI.

## 5. Experimental conditions

**Headline runs (full dev, 1,534 questions):**

| # | Condition | Writer | Question it answers |
|---|---|---|---|
| A | Full sqAI | Each writer in section 7 | Headline result per writer |
| B | Writer alone (zero-shot) | Each writer | Does the multi-agent pipeline beat one plain call? |

Model 1 below means the primary writer used for tuning and ablations (section 8).

**Ablation subset, ablation table, repeat run and statistics in this section and section 6: approved by Omar on 6 Dec 2026.**

**Ablation subset.** 300 dev questions, stratified by database and difficulty (each database x difficulty group gets its proportional share), seed 42, ids in `data/bird_ablation_set.json`. Expect about 181 simple, 91 moderate and 28 challenging. Why 300: it holds about twice the challenging questions of the 147 SDS; the extra runs cost about $1.10 on the primary writer (section 8).

**Ablation table (model 1, on the 300).** Modelled on MAC-SQL (Wang et al., 2025: full 59.39, without selector 57.28, without refiner 54.76, GPT-4 alone 46.35).

| Row | Condition | Where it comes from | Extra cost |
|---|---|---|---|
| 1 | Full pipeline | Run A, rows for the 300 | None |
| 2 | Minus schema selector (writer gets the full schema) | New run C | ~$0.44 |
| 3 | Minus retry (first attempt only) | Run A, first-attempt SQL scored | None |
| 4 | Minus validator (retries only on execution errors) | New run D | ~$0.25 |
| 5 | Writer alone | Run B, rows for the 300 | None |
| R | Repeat of row 1 | New run A2 | ~$0.42 |

Rows 1 and 3 come from the same run, because the first attempt is identical up to the first retry; this needs the first-attempt SQL saved on every log row. Report the ablation table overall only, plus a by-difficulty column marked as descriptive (28 challenging questions is too few to test).

**Repeat run (API non-determinism).** Run A2 is run A again on the 300, same settings. Report the share of questions whose EX flipped. Any ablation gap smaller than that flip rate is described as within run-to-run noise.

Nothing else. A no-evidence run is optional.

## 6. Metrics

| Metric | Source | Replaces |
|---|---|---|
| **EX overall and by difficulty** (simple / moderate / challenging) | Official `evaluation.py` | "Ran without error" metric |
| Retry rate, and questions **gained / lost** by retries (first attempt vs final, scored by EX) | Per-question log | "Recovery rate" |
| Error categories on 100 hand-labelled failures, with Cohen's kappa | Two annotators | Single LLM judge |
| Flip rate between run A and A2 | Repeat run | New |
| Schema-selector recall (all gold tables were selected), via `sqlglot` | Log + gold SQL | New; shows where errors start |
| Tokens and API cost per question | Log | New; reviewers ask for it with multi-agent systems |

Dropped: the LLM judge for SQL (EX is deterministic and is the community standard, which also removes the single-judge criticism). VES/R-VES is reported only if wanted; it is timing-based and noisy on a laptop.

**Statistics, plainly:**
- **95% CI for EX: database-clustered bootstrap.** Questions on one database succeed or fail together, so resample the 11 databases (not single questions) with replacement 10,000 times, seed 0, and take the 2.5th and 97.5th percentiles (Beskorovainyi, 2026). Expect it to be wider than a plain binomial interval; that is the honest width.
- **Comparing two conditions on the same questions: exact McNemar test**, which counts only questions where one condition was right and the other wrong. Holm correction across the set of comparisons in a table, because running several tests raises the chance of one false positive.
- All of it is `numpy` plus `statsmodels`, inside `bird_score.py`.

**Error analysis (100 failures).** Take 100 wrong answers from run A, spread across difficulty in proportion, seed 42. Two people label each one independently with one category: gold answer wrong, wrong table or column, wrong join, wrong filter or value, wrong aggregation / grouping / ordering, evidence misread, SQL error or timeout, other. Categories merged from MAC-SQL, CHASE-SQL and GBV-SQL (section 2b). Report Cohen's kappa (agreement beyond chance, 1 = perfect; above 0.6 is usually called substantial), then settle disagreements by discussion and report the final counts. Needs a second annotator who knows SQL.

## 7. Models and provenance (revision 7, 6 Dec 2026)

Budget: $10 Novita, $10 DeepSeek, $10 OpenRouter (helper and Gemma). Groq and Google not needed. Lineup decided by Omar on 6 Dec 2026: four writers, one helper. Gemini 3.5 Flash-Lite and gpt-oss-120b dropped for now (budget).

| Role | Model | Provider | Price in / out per 1M | Tools + structured output |
|---|---|---|---|---|
| Helper: router (supervisor, GUI only), schema selector, SQL validator | `openai/gpt-oss-20b`, pinned to DeepInfra, bf16, reasoning low, no fallbacks | OpenRouter | $0.03 / $0.14 | DeepInfra lists function calling and JSON; not yet tested through OpenRouter |
| Writer 1 | `zai-org/glm-5.3-flash`, thinking off if supported | Novita | $0.15 / $0.50 | Both listed |
| Writer 2 | `deepseek-flash` (V4.1-Flash-1017), thinking off, off-peak only | DeepSeek | $0.15 / $0.60 off-peak ($0.30 / $1.20 peak) | Tool calls and JSON listed |
| Writer 3 | `qwen/qwen3.8-flash`, thinking off | Novita | $0.15 / $0.47 | Both listed |
| Writer 4 | `google/gemma-4-31b-it`, pinned to DeepInfra, fp8, thinking off, no fallbacks | OpenRouter | $0.20 / $0.40 | Tools, JSON and reasoning listed for the DeepInfra fp8 endpoint |
| EDA / dashboard (coder) | Not part of BIRD runs | Set in `.env` when the GUI is used | | |

**Thinking off for every writer**, so the four are compared on the same footing. DeepSeek: `thinking: {type: disabled}` (DeepSeek docs). Novita: `enable_thinking: false`, which Novita documents for Qwen3.8 Flash; Novita says always-on reasoning models ignore it, and GLM 5.3 Flash's behaviour is not stated. The pilot checks whether GLM returns reasoning tokens; if it does, report GLM as "thinking on (cannot be disabled)". Gemma: `reasoning: {effort: none}` (OpenRouter docs).

**Self-validation.** The helper (OpenAI gpt-oss) is a different family from all four writers, so no writer has its SQL checked by its own family. In particular, the Google-family writer (Gemma) is not checked by a Google-family helper.

**Host and precision must be reported.** OpenRouter routes the same model to different hosts at different precisions, which can change outputs. Every helper call sends `provider: {order: [deepinfra], quantizations: [bf16], allow_fallbacks: false, require_parameters: true}`, so it either runs on DeepInfra at bf16 with every requested parameter or fails. The paper's method section must state: gpt-oss-20b, served by DeepInfra via OpenRouter, bf16, reasoning effort low. Gemma calls send the same pin with `quantizations: [fp8]` (DeepInfra's standard endpoint, not its fp4 "turbo" one); state: Gemma 4 31B, served by DeepInfra via OpenRouter, fp8, thinking off.

**Published anchors.** None of the four writers has a published BIRD dev number found so far. The comparison is within the paper, plus the architecture anchor MAC-SQL + GPT-4, 59.39 dev EX (Wang et al., 2025).

**Model settings (fixes criticism 3).** One line per role in `.env`, format `provider:model`:

```
SQAI_ROUTER_MODEL=openrouter:openai/gpt-oss-20b
SQAI_SELECTOR_MODEL=openrouter:openai/gpt-oss-20b
SQAI_VALIDATOR_MODEL=openrouter:openai/gpt-oss-20b
SQAI_WRITER_MODEL=deepseek:deepseek-flash
SQAI_CODER_MODEL=novita:qwen/qwen3.8-flash
```

Writer values: `novita:zai-org/glm-5.3-flash`, `deepseek:deepseek-flash`, `novita:qwen/qwen3.8-flash`, `openrouter_writer:google/gemma-4-31b-it`. `llm.py` turns each line into a temperature-0 model; all three providers speak the OpenAI API, so each is a base URL, a key (`OPENROUTER_API_KEY`, `NOVITA_API_KEY`, `DEEPSEEK_API_KEY`) and fields sent on every call (thinking off for the writers, the host pin for OpenRouter). `openrouter_writer` is OpenRouter with the Gemma pin instead of the helper's. No model name is written in code.

**Provenance.** The BIRD runner writes `manifest.json` per run (git commit, dev hash, the five model settings, temperature, `max_attempts`) and stores, on every result row, the model name the API actually returned (`response_metadata["model_name"]`). DeepSeek has already moved `deepseek-v4-flash` onto V4.1-Flash behind the same name, so this matters.

**Must check in the pilot:** every writer returns parseable tool calls (more than about 5% failures means a prompt or method fix before tuning); GLM thinking really off; Gemma accepted through the pinned fp8 route with `effort: none` and returns no reasoning tokens; gpt-oss-20b returns valid tool calls and JSON through the pinned route, with `reasoning: {effort: low}` accepted (a refusal from `require_parameters` means DeepInfra does not support that parameter; if it is reasoning, drop it and expect the higher cost below); the selector's table recall.

## 8. Cost and time (prices checked 6 Dec 2026)

**Sources.** OpenRouter providers page and DeepInfra model page for gpt-oss-20b (DeepInfra standard $0.03 / $0.14, bf16); OpenRouter reasoning-tokens guide (reasoning billed as output). Novita model pages for GLM 5.3 Flash and Qwen3.8 Flash (no date shown: confirm in the console). DeepSeek official pricing page. OpenRouter endpoints list for Gemma 4 31B (DeepInfra fp8 $0.20 / $0.40).

**Calls per question (from `sql_agents.py`):** selector 1, writer 1, validator 1; 40% retry, so 1.4 writer and 1.4 validator calls. Zero-shot is one writer call with the full schema.

**Tokens per call (estimate):** selector 1.5k in / 0.3k out; validator 1.5k in / 0.5k out (reasoning low, counted as output); writer 4k in / 0.4k out (thinking off); zero-shot 6k in / 0.4k out.

**Cost per question:** helper $0.00025 (OpenRouter) on every full-pipeline question. The router role does not run in the BIRD evaluation, so it costs nothing here. Writers, full / zero-shot: GLM $0.0011 / $0.0011; Qwen $0.0011 / $0.0011; DeepSeek off-peak $0.0012 / $0.0011; Gemma $0.0013 / $0.0014.

**Primary writer** (tuning, held-out and the ablations C, D, A2 on the 300): DeepSeek, because its account has the most headroom.

| Step | Questions | OpenRouter | Novita | DeepSeek off-peak |
|---|---|---|---|---|
| Pilot, 4 writers | 4 x 20 | $0.04 | $0.04 | $0.02 |
| Tuning, DeepSeek, max 8 rounds | 8 x 200 | $0.40 | n/a | $1.88 |
| Held-out checkpoints, max 3 | 3 x 100 | $0.07 | n/a | $0.35 |
| Full sqAI, each writer | 4 x 1,534 | $3.59 | $3.41 | $1.80 |
| Zero-shot, each writer | 4 x 1,534 | $2.09 | $3.36 | $1.75 |
| C, D, A2 on the 300 (DeepSeek) | 900 | $0.15 | n/a | $1.08 |
| **Total** | | **$6.34** | **$6.81** | **$6.89** |
| **Reserve** (each account at $10) | | **$3.66** | **$3.19** | **$3.11** |

The OpenRouter column is the helper on every full-pipeline run ($2.17) plus Gemma as a writer ($4.17: $2.06 full, $2.09 zero-shot, $0.03 pilot).

About $20 in all. If DeepInfra rejects low reasoning and gpt-oss runs at its default (about 1k reasoning tokens per call), the helper rises to about $5.15, OpenRouter to about $9.30 and the total to about $23; it still fits, but with under $1 OpenRouter reserve. If GLM's thinking cannot be switched off, GLM costs about $6.21 instead of $3.43 and Novita rises to about $9.59, with almost no reserve.

**Blunt verdict.** It fits with roughly 30% reserve on Novita and DeepSeek, but only if every DeepSeek run is off-peak (peak doubles DeepSeek to about $13.79, which does not fit), and GLM's thinking really turns off.

**What does not fit:** Spider, the dev-1106 repeat, a no-evidence run, self-consistency, tuning separately per writer, and a fifth writer. Prompts are tuned once on DeepSeek and frozen for all four writers; state this in the method.

**Cut order if the pilot shows higher costs:** (1) tuning rounds 8 -> 5 (saves ~$0.16 OpenRouter + $0.71 DeepSeek); (2) A2 down to 150 questions; (3) ablation D. Never cut the full and zero-shot runs: they are the paper.

**Spend order:** pilot all writers -> recompute this table from logged tokens -> tuning -> held-out -> freeze -> full runs -> zero-shot runs -> ablations. Keep each account's reserve until the full and zero-shot runs are done. DeepSeek off-peak only (01:00–04:00 and 06:00–10:00 UTC weekdays are peak). LangSmith tracing off.

**Time:** about 10 s per question in sequence, about 4 h per full run; under 1 h with 4–8 parallel workers.

## 9. Order of work

1. Download BIRD dev, pin the hash, copy in the official `evaluation.py`, and run gold against gold.
2. `llm.py` env config + manifest.
3. `database.py` and the executor swap (SQLite, read-only, timeout).
4. `state.py`, `prompts.py`, `sql_agents.py` changes (db_id, evidence, retry fix).
5. `sql_graph` + `bird_run.py`; pilot on 20 questions.
6. `bird_baseline.py`, ablation switches (`--no-selector`, `--no-validator`), and `sample_ablation_set.py` run once; commit `data/bird_ablation_set.json`.
7. A full and a zero-shot run per writer, then C, D and A2 on the 300 (primary writer).
8. `bird_score.py`: EX, clustered bootstrap CIs, McNemar + Holm, gained / lost, flip rate, cost.
9. Hand error analysis of 100 failures, two annotators, kappa.
10. Optional: repeat condition A on dev-1106 to show the result holds on the cleaned annotations.
11. Write-up.

## 10. Out of scope for the BIRD evaluation

- **Supervisor and clarification:** bypassed (section 3).
- **EDA agent:** BIRD scores SQL results only. The SQL-to-answer gap is future work.
- **Dashboard agent and visualisation evaluation:** not BIRD-scorable. Cut from this paper, or keep a short qualitative section clearly marked as not BIRD.

## 11. Marker criticisms, mapped

| Criticism / flaw | Fixed by |
|---|---|
| Synthetic schema, no comparison with BIRD | Original BIRD dev SQLite files, official scorer, standard protocol |
| n=20 | n=1,534 headline, 300 ablation subset, clustered bootstrap CIs, McNemar + Holm |
| Hardcoded models, no provenance | Model per role in `.env`, manifest, returned model name logged per row |
| EX = "ran without error" | Official BIRD EX (result-set match) |
| Retry cap mismatch, double increment | `max_attempts` constant (3), reported; bug removed |
| Single LLM judge | Removed for SQL; deterministic EX; error analysis by two human annotators with kappa |
| Self-validation bias | Validator is a fixed model, never the writer; condition D measures what it adds |
| Restricted `eval()` on MCP output | Gone with MCP |
| EDA/dashboard not BIRD-scorable | Explicitly out of scope |

## Sources

- Li, J. et al. (2023) 'Can LLM already serve as a database interface? A BIg bench for large-scale database grounded text-to-SQLs', *NeurIPS 2023*. https://arxiv.org/abs/2305.03111
- Official BIRD code and evaluation script: https://github.com/AlibabaResearch/DAMO-ConvAI/tree/main/bird (`llm/src/evaluation.py`, `llm/run/run_evaluation.sh`)
- BIRD site (dataset stats, dev-1106 note, leaderboard): https://bird-bench.github.io
- BIRD dev-1106 dataset card: https://huggingface.co/datasets/birdsql/bird_sql_dev_20251106
- Wang, B. et al. (2025) 'MAC-SQL: A multi-agent collaborative framework for text-to-SQL', *COLING 2025*. https://aclanthology.org/2025.coling-main.36
- Beskorovainyi, V. (2026) 'How far do on-premises open LLMs get on text-to-SQL? A cross-family size and technique frontier on BIRD', arXiv:2606.29733. https://arxiv.org/abs/2606.29733
- Jin, T., Choi, Y., Zhu, Y. and Kang, D. (2026) 'Pervasive annotation errors break text-to-SQL benchmarks and leaderboards', *Proceedings of the VLDB Endowment*, 19(5), pp. 931–944.
- Chen, D., Wang, X., Ren, S., Ma, Q., Zhao, P. and Liu, A. (2026) 'GBV-SQL: Guided generation and SQL2Text back-translation validation for multi-agent Text2SQL', in *Proceedings of the 64th Annual Meeting of the Association for Computational Linguistics (Volume 1: Long Papers)*, pp. 18391–18406. https://aclanthology.org/2026.acl-long.837.pdf
- Li, B., Zhang, J., Fan, J., Xu, Y., Chen, C., Tang, N. and Luo, Y. (2025a) 'Alpha-SQL: Zero-shot text-to-SQL using Monte Carlo tree search', in *Proceedings of the 42nd International Conference on Machine Learning*, PMLR 267. https://proceedings.mlr.press/v267/li25dt.html
- Li, H. et al. (2025b) 'OmniSQL: Synthesizing high-quality text-to-SQL data at scale', *Proceedings of the VLDB Endowment*, 18(11), pp. 4695–4709. doi:10.14778/3749646.3749723
- Pourreza, M. et al. (2025a) 'CHASE-SQL: Multi-path reasoning and preference optimized candidate selection in text-to-SQL', in *International Conference on Learning Representations (ICLR 2025)*. https://proceedings.iclr.cc/paper_files/paper/2025/hash/974ff7b5bf08dbf9400b5d599a39c77f-Abstract-Conference.html
- Pourreza, M. et al. (2025b) 'Reasoning-SQL: Reinforcement learning with SQL tailored partial rewards for reasoning-enhanced text-to-SQL', in *Conference on Language Modeling (COLM 2025)*. https://research.google/pubs/reasoning-sql-reinforcement-learning-with-partial-rewards-for-reasoning-enhanced-text-to-sql/ (arXiv:2503.23157)
- Xie, X., Xu, G., Zhao, L. and Guo, R. (2025) 'OpenSearch-SQL: Enhancing text-to-SQL with dynamic few-shot and consistency alignment', *Proceedings of the ACM on Management of Data (SIGMOD 2025)*. doi:10.1145/3725330
- OpenRouter gpt-oss-20b providers: https://openrouter.ai/openai/gpt-oss-20b/providers ; provider routing: https://openrouter.ai/docs/guides/routing/provider-selection ; reasoning tokens: https://openrouter.ai/docs/guides/best-practices/reasoning-tokens
- DeepInfra gpt-oss-20b (bf16, function calling, JSON): https://deepinfra.com/openai/gpt-oss-20b
- OpenRouter Gemma 4 31B endpoints: https://openrouter.ai/google/gemma-4-31b-it/providers
- Groq deprecations: https://console.groq.com/docs/deprecations
- Groq rate limits: https://console.groq.com/docs/rate-limits
- Novita pricing: https://novita.ai/pricing ; model pages https://novita.ai/models/model-detail/openai-gpt-oss-120b and https://novita.ai/models/model-detail/meta-llama-llama-3.3-70b-instruct
- Novita LangChain guide (base URL): https://docs.novita.ai/guides/langchain
- DeepSeek models and pricing: https://api-docs.deepseek.com/quick_start/pricing
