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
- Ablations (no selector, no validator) can run on the CHESS 147 SDS, with precedent, which cuts cost by about a third. Use CHESS's released SDS ids so the subset is the same one other papers used, not a new one.
- Spider as a second benchmark is common, not mandatory. Worth adding if budget allows, because a reviewer may ask whether sqAI generalises beyond BIRD.

Venues: only BIRD (NeurIPS 2023) and MAC-SQL (COLING 2025) were confirmed on publisher pages so far. The rest are cited by arXiv id here; confirm each venue on the publisher page before it goes in the reference list.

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
- **Read-only databases:** writes are blocked twice (regex guard and `mode=ro`).
- **Annotation noise:** Jin et al. (2026) show BIRD dev has substantial annotation errors that shift rankings by up to 9 places. Cite as a limitation of the benchmark, not of sqAI.

## 5. Experimental conditions

Modelled on MAC-SQL's ablation (Wang et al., 2025: full system 59.39 EX, without selector 57.28, without refiner 54.76, GPT-4 alone 46.35), so the numbers sit side by side.

| # | Condition | Writer | Question it answers |
|---|---|---|---|
| A | Full sqAI | Model 1 | Headline result |
| B | Zero-shot | Model 1 | Does the multi-agent pipeline beat one plain call? |
| C | sqAI without schema selector (147 SDS) | Model 1 | What does schema selection add? |
| D | sqAI without validator / retries (147 SDS) | Model 1 | What does validation and self-correction add? |
| E | Full sqAI | Model 2 | Does it hold for another model? |
| F | Zero-shot | Model 2 | Pipeline gain on model 2 |

Four runs of 1,534 questions plus two ablations on the 147 SDS (section 2a). Nothing else. A no-evidence run is optional.

## 6. Metrics

| Metric | Source | Replaces |
|---|---|---|
| **EX overall and by difficulty** (simple / moderate / challenging) | Official `evaluation.py` | "Ran without error" metric |
| Retry rate and recovery rate | Per-question log | Same idea as dissertation, now on 1,534 |
| Schema-selector recall (all gold tables were selected), via `sqlglot` | Log + gold SQL | New; shows where errors start |
| No-SQL / unanswerable rate | Log | n/a |
| Tokens and API cost per question | Log | New; reviewers ask for it with multi-agent systems |

Dropped: the LLM judge for SQL (EX is deterministic and is the community standard, which also removes the single-judge criticism). VES/R-VES is reported only if wanted; it is timing-based and noisy on a laptop.

**Statistics, plainly:** report EX with a 95% Wilson confidence interval (with n=1,534 the range is about ±2.5 points). To compare two conditions on the same questions, use McNemar's test, which only counts questions where one condition was right and the other wrong. Both come from `statsmodels` in a few lines.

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
| C + D: ablations, Llama (147 SDS each) | 294 | $0.38 | n/a |
| E: full sqAI, DeepSeek | 1,534 | $0.77 | $3.68 / $1.84 |
| F: zero-shot, DeepSeek | 1,534 | n/a | $3.53 / $1.77 |
| **Total** | | **$7.04** | **$7.98 / $4.00** |
| **Left as reserve** | | **$2.96** | **$2.02 / $6.00** |

**Blunt verdict.** It fits on paper, but Novita is the tight account. If real token counts come in 1.4x above this estimate, or the Llama discount ends, Novita runs out. DeepSeek is comfortable only if every DeepSeek run is off-peak.

**What does not fit:** Spider, the dev-1106 repeat, a no-evidence run, self-consistency, and tuning separately on each writer. Prompts are tuned once on the Llama writer and frozen for both writers; state this in the method.

**Cut order if the pilot shows higher costs:** (1) tuning rounds 8 -> 5 (saves $0.78); (2) ablations C and D (saves $0.38); (3) DeepSeek tune confirmation (saves $0.15 + $0.36). Never cut A, B, E or F: they are the paper.

**Spend order:** pilot -> recompute this table from logged tokens -> tuning -> held-out -> freeze -> DeepSeek confirmation -> A, E -> B, F -> C, D. Do not touch the reserve until A, B, E and F are done; it pays for a crashed or repeated run. Run anything on DeepSeek off-peak. Turn LangSmith tracing off for these runs.

**Time:** about 10 s per question in sequence, about 4 h per full run; under 1 h with 4–8 parallel workers.

## 9. Order of work

1. Download BIRD dev, pin the hash, copy in the official `evaluation.py`, and run gold against gold.
2. `llm.py` env config + manifest.
3. `database.py` and the executor swap (SQLite, read-only, timeout).
4. `state.py`, `prompts.py`, `sql_agents.py` changes (db_id, evidence, retry fix).
5. `sql_graph` + `bird_run.py`; pilot on 20 questions.
6. `bird_baseline.py` and ablation switches (`--no-selector`, `--no-validator`).
7. Six full runs.
8. `bird_score.py`: EX, CIs, McNemar, diagnostics, cost.
9. Optional: repeat condition A on dev-1106 to show the result holds on the cleaned annotations.
10. Write-up.

## 10. Out of scope for the BIRD evaluation

- **Supervisor and clarification:** bypassed (section 3).
- **EDA agent:** BIRD scores SQL results only. The SQL-to-answer gap is future work.
- **Dashboard agent and visualisation evaluation:** not BIRD-scorable. Cut from this paper, or keep a short qualitative section clearly marked as not BIRD.

## 11. Marker criticisms, mapped

| Criticism / flaw | Fixed by |
|---|---|
| Synthetic schema, no comparison with BIRD | Original BIRD dev SQLite files, official scorer, standard protocol |
| n=20 | n=1,534, CIs, McNemar |
| Hardcoded models, no provenance | Model per role in `.env`, manifest, returned model name logged per row |
| EX = "ran without error" | Official BIRD EX (result-set match) |
| Retry cap mismatch, double increment | `MAX_RETRIES` constant, reported; bug removed |
| Single LLM judge | Removed for SQL; deterministic EX |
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
- Groq deprecations: https://console.groq.com/docs/deprecations
- Groq rate limits: https://console.groq.com/docs/rate-limits
- Novita pricing: https://novita.ai/pricing ; model pages https://novita.ai/models/model-detail/openai-gpt-oss-120b and https://novita.ai/models/model-detail/meta-llama-llama-3.3-70b-instruct
- Novita LangChain guide (base URL): https://docs.novita.ai/guides/langchain
- DeepSeek models and pricing: https://api-docs.deepseek.com/quick_start/pricing
