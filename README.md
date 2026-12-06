# sqAI

Multi-agent text-to-SQL system built with LangGraph, PostgreSQL (through MCP) and a Streamlit GUI. A supervisor routes each question through schema selection, SQL writing, validated execution, exploratory analysis and optional dashboard generation.

This is the publication version of the COM726 dissertation artefact. It is being rewired to run against the BIRD benchmark, so no evaluation results are included; they are re-collected in the publication run.

## Repository layout

```
sqai/                 Agent pipeline (importable package)
  graph.py              LangGraph wiring and compiled graph
  state.py              Shared AgentState
  llm.py                Model configuration
  prompts.py            All prompts, kept in one place
  supervisor.py         Routing agent
  sql_agents.py         Schema selector, SQL writer and executor
  eda_agent.py          Result analysis agent
  dashboard_agent.py    Chart planning and code generation
  dashboard_sandbox_runner.py  Isolated subprocess that runs chart code
app/                  Streamlit GUI
  main.py               Entry point and page navigation
  pipeline.py           Connects the GUI to the graph
  ui_helpers.py         Rendering and export helpers
  views/                Home and chat pages
data_prep/            Download BIRD and build the question sets
evaluation/           Scripts that produce the test results
  results/              Result files (tracked, the evidence for the paper)
data/                 Tuning and held-out question sets (raw BIRD data is local only)
docs/                 Architecture and schema diagrams
```

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
cp .env.example .env   # then fill in your keys and DATABASE_URL
```

`pip install -e .` registers the `sqai`, `app`, `evaluation` and `data_prep` packages so imports work from any folder.

## Running

```bash
# GUI
streamlit run app/main.py

# Single test question from the command line
python -m sqai.graph

# Data preparation (run from the repo root)
python -m data_prep.fetch_bird_dev
python -m data_prep.fetch_bird_train
python -m data_prep.sample_tuning_set
python -m data_prep.sample_ablation_set

# Evaluations (run from the repo root)
python -m evaluation.eval_sql_gemini
python -m evaluation.eval_sql_glm
python -m evaluation.eval_sql_llama
python -m evaluation.eval_dashboard
```

## Data

The BIRD dev and train data are downloaded into `data/bird/` (gitignored) by the `data_prep` scripts. See `docs/data_sources.md` for sources and hashes. `data/bird_tune_set.json` and `data/bird_heldout_set.json` are the tuning and held-out question sets.
