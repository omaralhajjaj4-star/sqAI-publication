# Action plan: evaluating sqAI on BIRD

Status: plan only, no code written yet. Facts checked on 6 December 2026; sources at the end.
Revision 3 (models and budget, section 7–8): Novita + DeepSeek replace Gemini + Groq.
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
| `sqai/sql_agents.py` | Use `database.py` instead of the global Postgres `db` and `call_mcp_tool`. Delete the restricted `eval()` on MCP output (rows now come back as Python tuples). Retry cap becomes one constant `MAX_RETRIES`; remove the double `retry_count` increment on writer exceptions. Bridge-table search uses SQLite foreign keys (works the same through SQLAlchemy). |
| `sqai/state.py` | Add `db_id` and `evidence`. |
| `sqai/prompts.py` | `SQL_PROMPT` gets an `{evidence}` slot and says "SQLite dialect". Validator prompt says "SQLite query plan" instead of Postgres EXPLAIN. |
| `sqai/llm.py` | Models from env vars (`SQAI_SELECTOR_MODEL`, `SQAI_WRITER_MODEL`, format `provider:model`). No hardcoded IDs. |
| `sqai/graph.py` | Add `sql_graph`: schema_selector → sql_writer → executor (retry loop) → END. Same nodes; no supervisor, EDA or dashboard. |
| `evaluation/bird_run.py` | CLI: `python -m evaluation.bird_run --condition full --limit 20`. Runs dev questions through `sql_graph`, writes `predict_dev.json` in the official format (`sql\t----- bird -----\tdb_id`) plus a per-question log. Resumable after a crash. Small thread pool to run several questions at once. |
| `evaluation/bird_baseline.py` | Zero-shot baseline: one LLM call, same model, full schema, evidence, no selector, validator or retries. |
| `evaluation/bird_score.py` | Calls the official `evaluation.py` unchanged, then adds confidence intervals, McNemar tests and the diagnostics in section 6. |
| `evaluation/sample_ablation_set.py` | Picks the 300-question ablation subset (section 5) and saves the ids to `data/bird_ablation_set.json`. Run once, commit the json. |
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
| A | Full sqAI | Model 1 | Headline result |
| B | Writer alone (zero-shot) | Model 1 | Does the multi-agent pipeline beat one plain call? |
| E | Full sqAI | Model 2 | Does it hold for another model? |
| F | Writer alone (zero-shot) | Model 2 | Pipeline gain on model 2 |

**Ablation subset, ablation table, repeat run and statistics in this section and section 6: approved by Omar on 6 Dec 2026.**

**Ablation subset.** 300 dev questions, stratified by database and difficulty (each database x difficulty group gets its proportional share), seed 42, ids in `data/bird_ablation_set.json`. Expect about 181 simple, 91 moderate and 28 challenging. Why 300: it holds about twice the challenging questions of the 147 SDS, while the extra runs (about $1.10) still leave $1.70 of Novita reserve for a crashed or repeated run (section 8).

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
| No-SQL / unanswerable rate | Log | n/a |
| Tokens and API cost per question | Log | New; reviewers ask for it with multi-agent systems |

Dropped: the LLM judge for SQL (EX is deterministic and is the community standard, which also removes the single-judge criticism). VES/R-VES is reported only if wanted; it is timing-based and noisy on a laptop.

**Statistics, plainly:**
- **95% CI for EX: database-clustered bootstrap.** Questions on one database succeed or fail together, so resample the 11 databases (not single questions) with replacement 10,000 times, seed 0, and take the 2.5th and 97.5th percentiles (Beskorovainyi, 2026). Expect it to be wider than a plain binomial interval; that is the honest width.
- **Comparing two conditions on the same questions: exact McNemar test**, which counts only questions where one condition was right and the other wrong. Holm correction across the set of comparisons in a table, because running several tests raises the chance of one false positive.
- All of it is `numpy` plus `statsmodels`, inside `bird_score.py`.

**Error analysis (100 failures).** Take 100 wrong answers from run A, spread across difficulty in proportion, seed 42. Two people label each one independently with one category: gold answer wrong, wrong table or column, wrong join, wrong filter or value, wrong aggregation / grouping / ordering, evidence misread, SQL error or timeout, other. Categories merged from MAC-SQL, CHASE-SQL and GBV-SQL (section 2b). Report Cohen's kappa (agreement beyond chance, 1 = perfect; above 0.6 is usually called substantial), then settle disagreements by discussion and report the final counts. Needs a second annotator who knows SQL.

## 7. Models and provenance (revision 3, 6 Dec 2026)

Budget: $10 on Novita AI and $10 on the DeepSeek platform. Nothing on Groq or Google, so the Gemini / Groq lineup in revision 2 is dropped.

| Role | Model | Provider | Why |
|---|---|---|---|
| Supervisor (GUI only) + schema selector | `openai/gpt-oss-20b` | Novita | Small routing jobs; a 70B-class model is overkill. Function calling and structured output listed. Fixed in every condition. The pilot checks its table recall against gpt-oss-120b. |
| SQL validator | `openai/gpt-oss-120b` | Novita | Fixed in every condition, so it is never the same model as the writer. Removes the self-validation bias the marker flagged. |
| Writer 1 | `meta-llama/llama-3.3-70b-instruct` | Novita | Carried over from the dissertation, and has a published BIRD dev anchor: 54.69 EX zero-shot, 55.67 with self-correction (Beskorovainyi, 2026, full dev, with evidence). |
| Writer 2 | `deepseek-flash` (served as DeepSeek-V4.1-Flash-1017) | DeepSeek | A current model on a second provider. No published BIRD dev number found, so it is compared only within the paper. |
| EDA / dashboard (coder) | `openai/gpt-oss-120b` | Novita | GUI only, not used in the BIRD runs (section 10). |

Architecture anchor (not same model): MAC-SQL + GPT-4, 59.39 dev EX (Wang et al., 2025).

**Un-hardcoding (fixes criticism 3).** One model per role, read from `.env` (already loaded by `python-dotenv`):

```
SQAI_ROUTER_MODEL=novita:openai/gpt-oss-20b
SQAI_VALIDATOR_MODEL=novita:openai/gpt-oss-120b
SQAI_WRITER_MODEL=novita:meta-llama/llama-3.3-70b-instruct
SQAI_CODER_MODEL=novita:openai/gpt-oss-120b
```

`llm.py` has one small function, `make_llm(setting)`, which splits `provider:model` and calls `init_chat_model`. Both providers speak the OpenAI API, so each is just a base URL and a key (`NOVITA_API_KEY`, `DEEPSEEK_API_KEY`). Implemented 6 Dec 2026. Temperature 0 everywhere. No model name is written in code. Switching writer for a run is one line in `.env`.

**Provenance.** The BIRD runner writes `manifest.json` per run (git commit, dev hash, the four env strings, temperature, `MAX_RETRIES`) and stores, on every result row, the model name the API actually returned (`response_metadata["model_name"]`) for each call. This matters in practice: DeepSeek silently moved `deepseek-v4-flash` onto V4.1-Flash, so the requested name and the served model can differ.

**Must check in the pilot:** Novita lists function calling for Llama 3.3 70B but not structured output. sqAI's writer uses `method="function_calling"`, so it should work, but if more than about 5% of pilot calls fail to parse, swap writer 1 for `openai/gpt-oss-120b`.

## 8. Cost and time (prices checked 6 Dec 2026)

**Prices (per 1M tokens, input / output; revised 6 Dec 2026 for the gpt-oss-20b selector):**
- Novita `openai/gpt-oss-20b`: $0.04 / $0.15. `openai/gpt-oss-120b`: $0.05 / $0.25. `meta-llama/llama-3.3-70b-instruct`: $0.108 / $0.32 (20% promotional discount; $0.135 / $0.40 without it). From Novita model pages; the page date was not shown, so confirm in the Novita console before the pilot.
- DeepSeek `deepseek-flash`: $0.30 / $1.20 peak, $0.15 / $0.60 off-peak (cache hits far cheaper). Peak is 01:00–04:00 and 06:00–10:00 UTC, Monday to Friday. Everything else, including weekends, is half price.

**Calls per question (from `sql_agents.py`):** selector 1, writer 1, validator 1. One retry adds writer + validator again; assume 40% of questions retry, so 1.4 writer and 1.4 validator calls. Zero-shot is one writer call with the full schema.

**Tokens per call (estimate, prompt sizes from `prompts.py`):** selector 1.5k in / 0.6k out (gpt-oss reasoning included); writer 4k in (0.9k prompt + 2–3k scoped schema + evidence) / 0.4k out; validator 1.5k in / 0.7k out; zero-shot 6k in / 0.4k out.

**Cost per question:** selector $0.00015 (gpt-oss-20b) + validator $0.00035 (gpt-oss-120b) = $0.0005 (Novita). Writer Llama $0.0008. Writer DeepSeek $0.0024 peak, $0.0012 off-peak. Zero-shot Llama $0.0008, zero-shot DeepSeek $0.0023 peak, $0.0012 off-peak.

| Step | Questions | Novita | DeepSeek (peak / off-peak) |
|---|---|---|---|
| Pilot, both writers | 20 + 20 | $0.05 | $0.05 / $0.03 |
| Tuning, Llama writer, max 8 rounds | 8 x 200 | $2.08 | n/a |
| Held-out checkpoints, Llama, max 3 | 3 x 100 | $0.39 | n/a |
| Confirm frozen prompts on DeepSeek (tune + held-out once) | 300 | $0.15 | $0.72 / $0.36 |
| A: full sqAI, Llama | 1,534 | $1.99 | n/a |
| B: zero-shot, Llama | 1,534 | $1.23 | n/a |
| C: minus selector, Llama (300 subset) | 300 | $0.44 | n/a |
| D: minus validator, Llama (300 subset) | 300 | $0.23 | n/a |
| A2: repeat of A, Llama (300 subset) | 300 | $0.39 | n/a |
| E: full sqAI, DeepSeek | 1,534 | $0.77 | $3.68 / $1.84 |
| F: zero-shot, DeepSeek | 1,534 | n/a | $3.53 / $1.77 |
| **Total** | | **$7.72** | **$7.98 / $4.00** |
| **Left as reserve** | | **$2.28** | **$2.02 / $6.00** |

Ablation costs: C has no selector but the writer reads the full schema (~6k tokens in); D drops the validator and most retries. Rows 1, 3 and 5 of the ablation table cost nothing (section 5).

**Blunt verdict.** It fits on paper, but Novita is the tight account. If real token counts come in 1.3x above this estimate, or the Llama discount ends, Novita runs out. DeepSeek is comfortable only if every DeepSeek run is off-peak.

**What does not fit:** Spider, the dev-1106 repeat, a no-evidence run, self-consistency, and tuning separately on each writer. Prompts are tuned once on the Llama writer and frozen for both writers; state this in the method.

**Cut order if the pilot shows higher costs:** (1) tuning rounds 8 -> 5 (saves $0.78); (2) repeat run A2 down to 150 questions (saves $0.20); (3) ablation D (saves $0.23); (4) DeepSeek tune confirmation (saves $0.15 + $0.36). Never cut A, B, E or F: they are the paper.

**Spend order:** pilot -> recompute this table from logged tokens -> tuning -> held-out -> freeze -> DeepSeek confirmation -> A, E -> B, F -> C, D, A2. Do not touch the reserve until A, B, E and F are done; it pays for a crashed or repeated run. Run anything on DeepSeek off-peak. Turn LangSmith tracing off for these runs.

**Time:** about 10 s per question in sequence, about 4 h per full run; under 1 h with 4–8 parallel workers.

## 9. Order of work

1. Download BIRD dev, pin the hash, copy in the official `evaluation.py`, and run gold against gold.
2. `llm.py` env config + manifest.
3. `database.py` and the executor swap (SQLite, read-only, timeout).
4. `state.py`, `prompts.py`, `sql_agents.py` changes (db_id, evidence, retry fix).
5. `sql_graph` + `bird_run.py`; pilot on 20 questions.
6. `bird_baseline.py`, ablation switches (`--no-selector`, `--no-validator`), and `sample_ablation_set.py` run once; commit `data/bird_ablation_set.json`.
7. Four full runs (A, B, E, F), then C, D and A2 on the 300.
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
| Retry cap mismatch, double increment | `MAX_RETRIES` constant, reported; bug removed |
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
- Groq deprecations: https://console.groq.com/docs/deprecations
- Groq rate limits: https://console.groq.com/docs/rate-limits
- Novita pricing: https://novita.ai/pricing ; model pages https://novita.ai/models/model-detail/openai-gpt-oss-120b and https://novita.ai/models/model-detail/meta-llama-llama-3.3-70b-instruct
- Novita LangChain guide (base URL): https://docs.novita.ai/guides/langchain
- DeepSeek models and pricing: https://api-docs.deepseek.com/quick_start/pricing
