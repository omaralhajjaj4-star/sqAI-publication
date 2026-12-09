# sqAI

Multi-agent text-to-SQL pipeline built with LangGraph and evaluated on the BIRD benchmark. Each question goes through schema selection, SQL writing and validated execution on its own read-only SQLite database, with up to two retries (three attempts in all) when validation or execution fails.

This is the publication version of the COM726 dissertation artefact. BIRD scores SQL only, so the runs use `sql_graph` in `graph.py`: supervisor, SQL writer and executor. The dissertation's EDA and dashboard agents are kept in `chat_graph.py` for the full chat flow and never run during BIRD evaluation. The Streamlit GUI remains in git history up to commit `ef7ae16`.

## Repository layout

```
sqai/                 Agent pipeline (importable package)
  graph.py              LangGraph wiring: supervisor -> writer -> executor (full schema)
  chat_graph.py         Full chat flow: supervisor -> SQL agents -> EDA -> dashboard
  supervisor.py         Routes each message to SQL or a chat reply
  eda_agent.py          Summarises the query result (chat graph only)
  dashboard_agent.py    Plans and builds three Plotly charts (chat graph only)
  dashboard_sandbox_runner.py  Runs the chart code in its own process
  state.py              State shared by the nodes
  llm.py                One model per role, read from .env
  prompts.py            All prompts, kept in one place
  sql_agents.py         Schema selector, SQL writer and executor
  database.py           Read-only access to the BIRD SQLite files
data_prep/            Download BIRD and build the question sets
baseline/             The 50-question baseline set, its sampler, the
                      run (all models, with or without the supervisor)
                      and the dataset.csv / no_supervisor_dataset.csv builder
evaluation/           BIRD runner and scorer
  bird_data.py          Loads a split (dev, ablation, tune, heldout, baseline)
  bird_run.py           Runs a condition on a split and logs every answer
  bird_baseline.py      Zero-shot baseline (writer alone)
  bird_score.py         Official execution accuracy by difficulty
  call_log.py           Records model, host and tokens of every call
  official/             BIRD's evaluation.py, unchanged
  results/              Result files (tracked, the evidence for the paper)
data/                 Tuning and held-out question sets (raw BIRD data is local only)
docs/                 Plan, data sources and tuning log
```

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
cp .env.example .env   # then fill in your keys
```

## Running (from the repo root)

```bash
# Data preparation
python -m data_prep.fetch_bird_dev
python -m data_prep.fetch_bird_train
python -m data_prep.sample_tuning_set
python -m data_prep.sample_ablation_set

# Check which gold queries fail on this machine
python -m evaluation.bird_score --gold tune

# Run a condition (full, zero_shot, no_validator, react) on a split
python -m evaluation.bird_run --split tune --condition full

# Score the run
python -m evaluation.bird_score evaluation/results/tune_full_deepseek-flash
```

Set `SQAI_WRITER_MODEL` in `.env`, or in the shell for one run, to switch writer. A run resumes where it stopped when the same command is run again.

## Data

The BIRD dev and train data are downloaded into `data/bird/` (gitignored) by the `data_prep` scripts. See `docs/data_sources.md` for sources and hashes. `data/bird_tune_set.json` and `data/bird_heldout_set.json` are the tuning and held-out question sets.
