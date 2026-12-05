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
evaluation/           LangSmith evaluation harnesses
data/                 Question set and gold SQL
docs/                 Architecture and schema diagrams
results/              Evaluation outputs (gitignored, created on first run)
```

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
cp .env.example .env   # then fill in your keys and DATABASE_URL
```

`pip install -e .` registers the `sqai`, `app` and `evaluation` packages so imports work from any folder.

## Running

```bash
# GUI
streamlit run app/main.py

# Single test question from the command line
python -m sqai.graph

# Evaluations (run from the repo root)
python -m evaluation.eval_sql_gemini
python -m evaluation.eval_sql_glm
python -m evaluation.eval_sql_llama
python -m evaluation.eval_dashboard
```

## Data

The current question set (`data/test_questions.xlsx`, `data/gold_sql.sql`, `data/bird_selected_20.csv`) is the 20 BIRD-adapted questions from the dissertation. It will be replaced by the official BIRD dev set.
