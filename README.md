# sqAI (publication version)

Multi-agent text-to-SQL system built with LangGraph, PostgreSQL (via MCP) and a Streamlit UI.
This repo is the publication copy of the COM726 dissertation artefact. It is being rewired to run against the BIRD benchmark, so no test results are included; they get re-collected in the publication run.

## Setup
1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` and fill in your keys and `DATABASE_URL`.
3. Run the UI with `streamlit run app.py`.

## Layout
- `app.py`, `views/`, `ui_helpers.py`, `pipeline.py`: Streamlit GUI
- `graph.py`, `state.py`, `llm.py`, `prompts.py`, `supervisor.py`, `sql_agents.py`, `eda_agent.py`, `dashboard_agent.py`, `dashboard_sandbox_runner.py`: agent pipeline
- `tests_*.py`: LangSmith evaluation harness
- `data/bird_selected_20.csv`, `test_questions(AutoRecovered).xlsx`, `GOLD_SQL.sql`: dissertation question set and gold SQL (to be replaced by BIRD)
