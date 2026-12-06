# Action plan: wiring sqAI to BIRD

Status: plan only, no code written yet. Facts checked on 6 December 2026; sources at the end.

## 1. The verdict in one paragraph

Do not run the full BIRD dev set (1,534 questions, SQLite only). Run **BIRD Mini-Dev, PostgreSQL version, all 500 questions**, with the evidence field, scored by the **official BIRD EX script**. It is the BIRD team's own curated dev subset, it ships official PostgreSQL gold SQL and published PostgreSQL baselines, and it fits sqAI's existing Postgres + MCP design with almost no rework. 500 is 25 times the dissertation's n=20, which kills criticism 2. Add one zero-shot baseline with the same model so the paper can show what the multi-agent pipeline actually adds.

## 2. Why "BIRD is a lot" is less of a problem than it looks

| Option | Size | Dialect | Verdict |
|---|---|---|---|
| BIRD train | 9,428 pairs, 95 DBs, 33.4 GB | SQLite | For fine-tuning only. Not needed. |
| BIRD dev (or cleaned dev-1106) | 1,534 pairs, 11 DBs | SQLite | Would mean porting the executor off Postgres MCP. 3x the cost. |
| BIRD test | hidden | n/a | Submission only. Not possible for a pipeline on paid APIs. |
| **Mini-Dev** | **500 pairs, 11 DBs** | **SQLite, MySQL, PostgreSQL** | **Use this.** |

Mini-Dev is drawn from the dev set, so the 95 training databases never need downloading. Split: 30% simple, 50% moderate, 20% challenging (about 150 / 250 / 100). Every row has `question_id`, `db_id`, `question`, `evidence`, `SQL`, `difficulty`.

**What a reviewer will accept:** "The official BIRD Mini-Dev PostgreSQL split (n=500) was used because the system executes through a PostgreSQL MCP server, and Mini-Dev is the only BIRD split with official PostgreSQL gold SQL." Honest limitation to state: results compare against Mini-Dev baselines, not the main BIRD leaderboard (which is SQLite dev/test).

## 3. Things that will bite if ignored

1. **Mini-Dev was updated on 28 October 2026** (corrected annotations, some instances replaced, all three dialects). The baseline table in the GitHub README may predate this. Pin the exact Hugging Face revision used and record it. Our own zero-shot baseline (section 6) is run on the same version, so the comparison holds regardless.
2. **Annotation errors are real.** Jin et al. (2026, PVLDB 19(5)) found a 52.8% annotation error rate in Mini-Dev and leaderboard rank shifts of up to 9 places after correction. Cite it as a limitation; it also explains why EX ceilings sit well below 100%.
3. **Two of three dissertation models are dead or dying.** Groq shut down `llama-3.3-70b-versatile` on 16 Aug 2026 and `qwen/qwen3.6-27b` (current `llm_3`) on 14 Sep 2026. GLM-4.5-Flash retirement is reported by a third-party catalogue (unconfirmed with Z.ai). The model lineup has to change anyway; see section 8.
4. **The official PostgreSQL scorer puts all 11 databases into one Postgres database** (`dbname=bird`) and has hardcoded credentials in `evaluation_utils.py`. One local edit to read `DATABASE_URL` is needed; say so in the paper.
5. **Mixed-case table names** (e.g. `"Player_Attributes"`, `"Patient"`) need double quotes in Postgres. The writer prompt must say this or many queries fail on syntax alone.

## 4. Database loading (one-off, about 30 minutes)

1. Download the Mini-Dev package (Hugging Face `birdsql/bird_mini_dev`, or the Google Drive / OSS zip linked from the GitHub repo).
2. `createdb bird` then `psql -U postgres -d bird -f MINIDEV_postgresql/BIRD_dev.sql`.
3. Point `DATABASE_URL` in `.env` at `bird`. The MCP server already reads it, so nothing else changes.
4. Build `data/bird/table_map.json`: `{db_id: [table names]}`, read once from the SQLite files' `sqlite_master` in `dev_databases/`. Check the total table count in Postgres equals the sum of the map (catches name clashes).
5. Keep the downloaded data out of git (add `data/bird/raw/` to `.gitignore`); licence is CC BY-SA 4.0, so cite and do not redistribute.

**Concept, plainly:** a database is a filing cabinet, a table is a drawer. BIRD gives 11 cabinets; the Postgres version tips all 11 into one big cabinet. So "switching database" per question becomes "only show the agent the drawers that came from that question's cabinet".

## 5. Code changes (small, one concern per file)

| File | Change |
|---|---|
| `sqai/state.py` | Add `db_id: str | None` and `evidence: str | None`. |
| `sqai/sql_agents.py` | Selector lists only `table_map[db_id]` instead of every table; bridge-table search limited to the same list. Writer gets the evidence as a hint. Retry cap becomes one constant `MAX_RETRIES`. Remove the double `retry_count` increment on writer exceptions. |
| `sqai/prompts.py` | Add an `{evidence}` slot and a "quote mixed-case identifiers" rule to `SQL_PROMPT`. |
| `sqai/llm.py` | Models read from env vars (e.g. `SQAI_SELECTOR_MODEL=groq:openai/gpt-oss-20b`, `SQAI_WRITER_MODEL=google_genai:gemini-3.5-flash-lite`) via `init_chat_model("provider:model")`. No hardcoded IDs. |
| `sqai/graph.py` | Add a second compiled graph, `sql_graph`: schema_selector → sql_writer → executor (retry loop) → END. Same nodes, no supervisor, no EDA, no dashboard. |
| `evaluation/bird_load.py` | Load the pinned Mini-Dev PostgreSQL JSON. |
| `evaluation/bird_run.py` | CLI: `python -m evaluation.bird_run --writer-model ... --limit 20`. Runs each question through `sql_graph`, writes predictions in the official format and a per-question log. Resumable (skips `question_id`s already logged), so a crash at question 340 does not cost the first 339. |
| `evaluation/bird_baseline.py` | Zero-shot baseline: one LLM call, same model, same scoped schema, no selector, no validator, no retries. |
| `evaluation/bird_score.py` | Calls the official `evaluation_ex.py` and `evaluation_f1.py` with `--sql_dialect PostgreSQL`, then adds confidence intervals and McNemar tests. |

The old `eval_sql_*.py` scripts (three near-identical copies) get replaced by the single CLI. That alone fixes criticism 3.

**Why skip the supervisor:** BIRD questions are always SQL questions. If the supervisor asks for clarification, the run produces no SQL and scores 0 for a reason unrelated to SQL quality. Say this in the method section.

## 6. Experimental conditions

Keep it to what answers a clear question.

| # | Condition | Question it answers |
|---|---|---|
| A | sqAI pipeline, writer model 1 | How well does sqAI do on BIRD? |
| B | sqAI pipeline, writer model 2 | Does the result hold across models? |
| C | Zero-shot, writer model 1 | Does the multi-agent pipeline beat one plain call? |
| D | Zero-shot, writer model 2 | Same, second model. |

All with evidence, temperature 0, same selector model. Optional E: sqAI without evidence (one model), since evidence is a known large effect in BIRD. Do not add more.

## 7. Metrics

| Metric | Source | Replaces |
|---|---|---|
| **EX** (execution accuracy: predicted and gold result sets equal, row order ignored) | Official `evaluation_ex.py` | Old "ran without error" metric, which inflated scores |
| **Soft-F1** (partial credit on result tables) | Official `evaluation_f1.py` | LLM semantic judge |
| EX by difficulty | Official script output | Old n=7/6/7 sub-splits |
| Retry rate and recovery rate (wrong on attempt 1, right after retry) | Our per-question log | Same idea as before, now on 500 |
| Schema-selector recall (gold tables ⊆ selected tables, via `sqlglot`) | Our log + gold SQL | New, cheap, shows where errors start |
| Unanswerable/no-SQL rate | Our log | n/a |

Drop R-VES (BIRD itself calls it beta, and laptop timings are noisy). Drop the LLM judge for SQL; EX is the community standard and removes the single-judge criticism. Answer quality (EDA) is out of scope for BIRD.

**Statistics, plainly:** report EX with a 95% Wilson confidence interval (the range the true accuracy probably sits in; with n=500 it is about ±4 points). Compare two conditions on the same questions with McNemar's test, which only looks at questions where one system was right and the other wrong. Both are a few lines with `statsmodels`.

## 8. Models and provenance

Recommended lineup (writer role; selector fixed to one cheap model across all runs):

1. `gemini-3.5-flash-lite` (Google) – carried over from the dissertation.
2. `openai/gpt-oss-120b` (Groq) – Groq's own named replacement for Llama 3.3 70B; open weights, so reproducible.

A third writer is optional. Two writers x (pipeline + zero-shot) is already a clean 2x2 design.

**Provenance (fixes criticism 3):** each run writes `results/bird/<run_id>/manifest.json` holding: git commit hash, Mini-Dev revision, selector and writer model strings from env, the model name the API actually returned (`response_metadata["model_name"]`), temperature, `MAX_RETRIES`, start/end time. The per-question log stores the returned model name on every call, so a silent provider switch is visible.

## 9. Cost and time estimate (rough, checked prices)

Per question: selector about 1k input tokens, writer about 4–5k (prompt + BIRD schema with sample rows + evidence), validator about 2k, plus about 40% more for retries. Call it **about 10k input and 0.5–1k output tokens per question**, so about 5M input / 0.5M output per 500-question run.

- Gemini 3.5 Flash Lite paid: $0.30 in / $2.50 out per 1M, so about **$3 per run** (batch half that). Free tier exists but daily caps would stretch a run over days.
- Groq free tier for `gpt-oss-20b` is 200K tokens/day. The selector alone needs about 500K per run, so the free tier means **2–3 days per run**. Pay for the Groq Developer tier for the runs; cost is cents to a few dollars per run (confirm in the Groq console).
- Zero-shot runs cost about a third of a pipeline run.
- **Total for conditions A–D: roughly $10–20 and 1–2 days of wall-clock time on paid tiers.**

Pilot first: `--limit 20` on one model to check formats, quoting and the scorer, before spending on 500.

## 10. Order of work

1. Load Mini-Dev into Postgres; build `table_map.json`; run the official scorer on the **gold SQL against itself** (must give 100% EX, proves the setup).
2. `llm.py` to env-based config + manifest writing.
3. `state.py`, `sql_agents.py`, `prompts.py` changes (db_id filter, evidence, quoting, retry cap fix).
4. `sql_graph` in `graph.py`.
5. `bird_run.py` + pilot on 20 questions.
6. `bird_baseline.py`.
7. Full runs A–D (optional E).
8. `bird_score.py`: EX, Soft-F1, CIs, McNemar, selector recall.
9. Paper write-up.

## 11. What stays out of the BIRD evaluation

- **Supervisor / clarification:** bypassed (section 5).
- **EDA agent:** BIRD scores SQL results only. The SQL-to-answer gap from the dissertation is a separate question; mention as future work or drop from this paper.
- **Dashboard agent and the visualisation eval:** out. Either cut from the paper or keep as a short qualitative section clearly marked as not BIRD.
- **Streamlit GUI:** untouched, still works for demos.

## 12. Marker criticisms, mapped

| Criticism / flaw | Fixed by |
|---|---|
| Synthetic schema, no comparison to BIRD | Real Mini-Dev PostgreSQL, official scorer, own zero-shot baseline on same version |
| n=20 | n=500, CIs, McNemar |
| Hardcoded models, no provenance | Env/CLI config, manifest, returned model name logged per call |
| EX = "ran without error" | Official BIRD EX (result-set match) |
| Retry cap mismatch, double increment | `MAX_RETRIES` constant, reported in the paper; bug removed |
| Single LLM judge | Removed for SQL; deterministic EX and Soft-F1 instead |
| Self-validation bias | Measured, not hidden: pipeline (with validator) vs zero-shot (without) |
| EDA/dashboard not BIRD-scorable | Explicitly out of scope |

## Sources

- BIRD Mini-Dev repo and README (sizes, dialects, 2026-10-28 update, evaluation scripts): https://github.com/bird-bench/mini_dev
- Official scorer code: `evaluation/evaluation_ex.py`, `evaluation/evaluation_utils.py` in the same repo
- Hugging Face dataset (fields, splits): https://huggingface.co/datasets/birdsql/bird_mini_dev
- BIRD site (dataset stats, dev-1106, news): https://bird-bench.github.io
- Jin, T., Choi, Y., Zhu, Y. and Kang, D. (2026) 'Pervasive annotation errors break text-to-SQL benchmarks and leaderboards', *Proceedings of the VLDB Endowment*, 19(5), pp. 931–944: https://experts.illinois.edu/en/publications/pervasive-annotation-errors-break-text-to-sql-benchmarks-and-lead/
- Groq deprecations: https://console.groq.com/docs/deprecations
- Groq rate limits: https://console.groq.com/docs/rate-limits
- Gemini API pricing: https://aistudio.google.com/docs/pricing
- GLM-4.5-Flash retirement (third-party, unconfirmed): https://freellm.net/models/z-ai-zhipu-ai/glm-4-5-flash-retirement-announced
