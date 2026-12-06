# Action plan: evaluating sqAI on BIRD

Status: plan only, no code written yet. Facts checked on 6 December 2026; sources at the end.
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

## 7. Models and provenance

Groq has shut down `llama-3.3-70b-versatile` (16 Aug 2026) and `qwen/qwen3.6-27b` (14 Sep 2026, the current `llm_3`). A third-party catalogue reports that GLM-4.5-Flash is being retired (not confirmed with Z.ai). So the dissertation lineup cannot be reused.

Recommended:
1. **Model 1: `gemini-3.5-flash-lite`**, carried over from the dissertation.
2. **Model 2: an open-weights model** (e.g. `openai/gpt-oss-120b` on Groq, Groq's named replacement for Llama 3.3 70B). Open weights let others reproduce it.
3. **Selector:** one cheap model, fixed across all conditions.

**Provenance (fixes criticism 3):** each run writes `results/bird/<run_id>/manifest.json` with the git commit, dev package hash, model strings, the model name each API actually returned (`response_metadata["model_name"]`), temperature, `MAX_RETRIES`, and start and end time. The per-question log records the returned model name on every call.

## 8. Cost and time (estimate, prices checked 6 Dec 2026)

**Prices used (per 1M tokens, input / output):**
- Gemini 3.5 Flash-Lite: $0.30 / $2.50 (output includes thinking tokens). Google AI Studio pricing page.
- `openai/gpt-oss-120b` on Groq: $0.33 / $0.71. `openai/gpt-oss-20b` (selector): $0.17 / $0.36. Groq raised these on 1 Dec 2026 (third-party price tracker; confirm in the Groq console before paying).

**Tokens per question (estimate, from the prompt sizes in `prompts.py`):** selector about 0.8k in; writer about 1k + scoped schema (2–5k) in; validator about 1.5k in; retries add about 40% to writer + validator. Zero-shot sends the full schema (4–9k). Output is 0.3–0.5k per call, plus 0–1k of reasoning tokens depending on the model. The low and high cases below cover that range. Real numbers come from the 20-question pilot.

| Run | Questions | Low | High |
|---|---|---|---|
| Full sqAI, Gemini | 1,534 | $5.80 | $18.50 |
| Zero-shot, Gemini | 1,534 | $3.50 | $9.60 |
| Full sqAI, gpt-oss-120b | 1,534 | $4.40 | $9.50 |
| Zero-shot, gpt-oss-120b | 1,534 | $2.90 | $6.50 |
| Ablation: no selector (Gemini) | 147 | $0.60 | $2.00 |
| Ablation: no validator (Gemini) | 147 | $0.30 | $0.80 |
| **Total** | | **about $17** | **about $47** |
| **Budget with 25% for pilots and re-runs** | | **about $22** | **about $59** |

Optional extras: a dev-1106 repeat of full sqAI on Gemini costs $6–18; Spider dev (full sqAI + zero-shot, Gemini) costs about $5–16.

**Cheapest credible option:** the plan as it stands, which comes to about $20–60. Running the zero-shot baselines through the batch APIs (50% off on both Google and Groq) saves a few dollars more. The multi-agent runs cannot use batch, because each call needs the previous call's answer. Free tiers are not credible: Groq's free 200K tokens a day would stretch each run over a week. Turn LangSmith tracing off for these runs, since the harness writes its own logs, so LangSmith adds nothing to the bill.

**Time:** about 10 s per question in sequence, so about 4 h per full run; with 4–8 parallel workers, under 1 h. All runs fit in a weekend.

Always pilot first with `--limit 20` and check the real token counts against this table before spending on the full runs.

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
| Hardcoded models, no provenance | Env/CLI config, manifest, returned model name logged |
| EX = "ran without error" | Official BIRD EX (result-set match) |
| Retry cap mismatch, double increment | `MAX_RETRIES` constant, reported; bug removed |
| Single LLM judge | Removed for SQL; deterministic EX |
| Self-validation bias | Measured by condition D (no validator) |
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
- Gemini API pricing: https://aistudio.google.com/docs/pricing
