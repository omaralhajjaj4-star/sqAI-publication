# The dashboard agent plans three charts, writes the Plotly code for them,
# and runs that code in a separate process so bad code can't crash the app.

import json
import logging
import os
import subprocess
import sys
import tempfile

import pandas as pd
from langchain_core.messages import AIMessage
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from sqai.llm import make_llm, read_setting
from sqai.prompts import dashboard_code_prompt, dashboard_plan_prompt
from sqai.state import AgentState

# Built here, not in llm.py, so the BIRD runs don't need this setting.
coder_llm = make_llm(read_setting("SQAI_CODER_MODEL"))

# The sandbox script sits next to this file.
runner_path = os.path.join(os.path.dirname(__file__),
                           "dashboard_sandbox_runner.py")

# A failed chart run gets one more go before the agent gives up.
max_chart_attempts = 2


class DashboardPlan(BaseModel):
    """The shape of the plan, kept apart so a retry only redoes the code."""

    charts: list[dict] = Field(
        description="Exactly 3 chart specifications, each a dict with keys: "
                    "'chart_type' (e.g. 'bar', 'line', 'scatter', "
                    "'histogram', 'pie'), 'title' (str), 'columns_used' "
                    "(list[str], must exist in the dataset), 'rationale' "
                    "(str, why this chart and type fit this data).")


class DashboardCodeOutput(BaseModel):
    """The shape of the generated chart code."""

    code: str = Field(
        description="A single Python script using Plotly (plotly.express as "
                    "px and/or plotly.graph_objects as go) that produces "
                    "exactly the charts specified in the plan, assigned to "
                    "variables named fig1, fig2, fig3 (matching the order "
                    "of the plan's charts list). No markdown fences, no "
                    "explanation, no fig.show() calls, no file I/O, no "
                    "imports beyond pandas, plotly.express, and "
                    "plotly.graph_objects.")


# The chains are built once here since only their inputs change.
plan_chain = ChatPromptTemplate.from_template(dashboard_plan_prompt) | (
    coder_llm.with_structured_output(DashboardPlan, method="json_mode"))
code_chain = ChatPromptTemplate.from_template(dashboard_code_prompt) | (
    coder_llm.with_structured_output(DashboardCodeOutput, method="json_mode"))


def run_sandboxed(df: pd.DataFrame, code: str,
                  timeout: int = 15) -> tuple[list[dict] | None, str | None]:
    """Run the chart code in a subprocess; give back figures or an error."""
    df_file = code_file = None
    try:
        # The data and code go to the runner through temp files.
        fd, df_file = tempfile.mkstemp(suffix=".pkl")
        os.close(fd)
        df.to_pickle(df_file)
        fd, code_file = tempfile.mkstemp(suffix=".py")
        os.close(fd)
        with open(code_file, "w") as f:
            f.write(code)

        try:
            proc = subprocess.run([sys.executable, runner_path, df_file,
                                   code_file],
                                  capture_output=True, text=True,
                                  timeout=timeout)
        except subprocess.TimeoutExpired:
            return None, (f"Chart generation timed out after {timeout} "
                          "seconds; the code may loop forever or do "
                          "something very slow.")

        # The runner prints JSON either way: figures, or an error.
        try:
            output = json.loads(proc.stdout)
        except json.JSONDecodeError:
            return None, ("Sandbox produced unreadable output: "
                          f"{proc.stdout[:500]}")
        if proc.returncode != 0:
            return None, output.get("error", proc.stdout[:500])
        if not isinstance(output, list) or len(output) != 3:
            count = len(output) if isinstance(output, list) else 0
            return None, ("Dashboard code must produce exactly three Plotly "
                          f"figures; it produced {count}.")
        return output, None
    finally:
        # Clean up the temp files whatever happened.
        for path in (df_file, code_file):
            if path and os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass


def dashboard_node(state: AgentState) -> AgentState:
    """Plan three charts, write their code and run it in the sandbox."""
    try:
        df = state["result_df"]
        columns = ", ".join(df.columns)
        dtypes = "\n".join(f"{c}: {t}"
                           for c, t in df.dtypes.astype(str).items())

        if state.get("chart_code") is None:
            # First go: make the plan, then write code for it.
            plan = plan_chain.invoke({
                "eda_summary": json.dumps(state.get("eda_summary") or {},
                                          indent=2, default=str),
                "columns": columns,
                "dtypes": dtypes,
                "user_query": state["question"],
            })
            result = code_chain.invoke({
                "plan": json.dumps(plan.charts, indent=2, default=str),
                "columns": columns,
                "dtypes": dtypes,
                "previous_code": "",
                "previous_error": "",
            })
        else:
            # Retry: keep the plan and just fix the code that failed.
            result = code_chain.invoke({
                "plan": "",
                "columns": columns,
                "dtypes": dtypes,
                "previous_code": state["chart_code"],
                "previous_error": state.get("chart_error") or "",
            })

        figures, error = run_sandboxed(df, result.code)
        state["chart_code"] = result.code
        state["chart_error"] = error
        if error is None:
            state["chart_figures"] = figures
            state["messages"] = [AIMessage(
                content=f"I've generated a dashboard with {len(figures)} "
                        "visualisations for this data.")]
        else:
            state["chart_retry_count"] = state.get("chart_retry_count", 0) + 1
    except Exception as e:
        logging.warning("Dashboard node failed: %s", e)
        state["chart_retry_count"] = state.get("chart_retry_count", 0) + 1
        state["messages"] = [AIMessage(
            content="Sorry, I couldn't generate the dashboard for this "
                    "data. Please try again.")]
    return state


def route_after_dashboard(state: AgentState) -> str:
    """Done, out of attempts, or try the code again."""
    if state.get("chart_figures") is not None:
        return "success"
    if state.get("chart_retry_count", 0) >= max_chart_attempts:
        return "end"
    return "retry"
