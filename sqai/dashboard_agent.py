from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import AIMessage
from pydantic import BaseModel, Field
from sqai.llm import coder_llm
from sqai.prompts import DASHBOARD_PLAN_PROMPT, DASHBOARD_CODE_PROMPT
from sqai.state import AgentState
import json
import logging
import os
import subprocess
import sys
import tempfile
import pandas as pd

# Locate the sandbox runner beside this module.
_RUNNER = os.path.join(os.path.dirname(__file__), "dashboard_sandbox_runner.py")


# Separate planning from code generation to reduce token use on retries.
class DashboardPlan(BaseModel):
    charts: list[dict] = Field(
        description="Exactly 3 chart specifications, each a dict with keys: "
                    "'chart_type' (e.g. 'bar', 'line', 'scatter', 'histogram', 'pie'), "
                    "'title' (str), 'columns_used' (list[str], must exist in the dataset), "
                    "'rationale' (str, why this chart and type fit this data).")


# Define the structured code response.
class DashboardCodeOutput(BaseModel):
    code: str = Field(
        description="A single Python script using Plotly (plotly.express as px "
                    "and/or plotly.graph_objects as go) that produces exactly the "
                    "charts specified in the plan, assigned to variables named "
                    "fig1, fig2, fig3 (matching the order of the plan's charts list). "
                    "No markdown fences, no explanation, no fig.show() calls, no file "
                    "I/O, no imports beyond pandas, plotly.express, and plotly.graph_objects.")


# Build chains once because only their inputs change.
plan_prompt = ChatPromptTemplate.from_template(DASHBOARD_PLAN_PROMPT)
plan_chain = plan_prompt | coder_llm.with_structured_output(DashboardPlan, method="json_mode")

code_prompt = ChatPromptTemplate.from_template(DASHBOARD_CODE_PROMPT)
code_chain = code_prompt | coder_llm.with_structured_output(DashboardCodeOutput, method="json_mode")


def run_sandboxed(df: pd.DataFrame, code: str, timeout: int = 15) -> tuple[list[dict] | None, str | None]:
    """Run the generated code in a subprocess and return (figures, error).

    Exactly one side is None: figures on success, an error string on
    failure. The df and code go to the runner via temp files, cleaned
    up no matter what.
    """
    df_file = code_file = None
    try:
        # Create and close each temporary file before writing to it.
        fd, df_file = tempfile.mkstemp(suffix=".pkl")
        os.close(fd)
        df.to_pickle(df_file)

        fd, code_file = tempfile.mkstemp(suffix=".py")
        os.close(fd)
        with open(code_file, "w") as f:
            f.write(code)

        try:
            proc = subprocess.run(
                [sys.executable, _RUNNER, df_file, code_file],
                capture_output=True, text=True, timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return (None, f"Chart generation timed out after {timeout} seconds — "
                          "the generated code may contain an infinite loop or an "
                          "extremely expensive operation.")

        # The runner returns errors as JSON with a non-zero exit code.
        if proc.returncode != 0:
            try:
                return (None, json.loads(proc.stdout).get("error", proc.stdout[:500]))
            except (ValueError, json.JSONDecodeError):
                return (None, f"Sandbox produced unreadable output: {proc.stdout[:500]}")

        try:
            figures = json.loads(proc.stdout)
        except (ValueError, json.JSONDecodeError):
            return (None, f"Sandbox produced unreadable output: {proc.stdout[:500]}")

        if not isinstance(figures, list) or len(figures) != 3:
            count = len(figures) if isinstance(figures, list) else 0
            return (
                None,
                "Dashboard code must produce exactly three Plotly figures; "
                f"it produced {count}.",
            )
        return (figures, None)
    finally:
        for path in (df_file, code_file):
            if path and os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass


def dashboard_node(state: AgentState) -> AgentState:
    """Plan 3 charts, generate Plotly code, run it sandboxed.

    First entry (chart_code is None) plans then codes; a retry skips
    planning and just corrects the previous code from its error, so the
    plan LLM call happens once. Degrades to a message on any failure.
    """
    try:
        df = state["sql_result"]
        columns = list(df.columns)
        dtypes = "\n".join(f"{c}: {t}" for c, t in df.dtypes.astype(str).items())
        # Use the stored request because EDA already added its reply.
        user_query = state["nl_query"]

        if state.get("chart_code") is None:
            # Plan before generating the first chart code.
            plan = plan_chain.invoke({
                "eda_summary": json.dumps(state.get("eda_summary") or {}, indent=2, default=str),
                "columns": ", ".join(columns),
                "dtypes": dtypes,
                "user_query": user_query,
            })
            result = code_chain.invoke({
                "plan": json.dumps(plan.charts, indent=2, default=str),
                "columns": ", ".join(columns),
                "dtypes": dtypes,
                "previous_code": "",
                "previous_error": "",
            })
        else:
            # Fix the previous code without creating another plan.
            result = code_chain.invoke({
                "plan": "",
                "columns": ", ".join(columns),
                "dtypes": dtypes,
                "previous_code": state["chart_code"],
                "previous_error": state.get("chart_error") or "",
            })

        figures, error = run_sandboxed(df, result.code)

        if error is None:
            state["chart_figures"] = figures
            state["chart_code"] = result.code
            state["chart_error"] = None
            state["messages"] = [AIMessage(
                content=f"I've generated a dashboard with {len(figures)} visualizations for this data.")]
        else:
            # Save the failed code and error for the next retry.
            state["chart_error"] = error
            state["chart_code"] = result.code
            state["chart_retry_count"] = state.get("chart_retry_count", 0) + 1
    except Exception as e:
        logging.warning("Dashboard node failed: %s", e)
        state["chart_retry_count"] = state.get("chart_retry_count", 0) + 1
        state["messages"] = [AIMessage(
            content="Sorry, I couldn't generate the dashboard for this data. Please try again.")]

    return state


def route_after_dashboard(state: AgentState) -> str:
    """Success, give up after 3 tries, or loop back for another try."""
    if state.get("chart_figures") is not None:
        return "success"
    if state.get("chart_retry_count", 0) >= 2:
        return "end"
    return "retry"
