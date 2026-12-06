import json
import sys
from pathlib import Path
import pandas as pd
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from langsmith import Client
from openevals.llm import create_llm_as_judge
from langchain_core.messages import HumanMessage
import sqai.dashboard_agent as dashboard_agent
from sqai.dashboard_agent import dashboard_node, route_after_dashboard
from sqai.prompts import CLARIFICATION_REPLY_PROMPT, DASHBOARD_EVAL_PROMPT
from sqai.graph import graph
# Reuse the judge model from the SQL evaluation harness.
from evaluation.eval_sql_gemini import llm_judge

load_dotenv()

# Create the LangSmith client.
client = Client()

DATASET_NAME = "sqai-dashboard-eval"

# Anchored to this file, the cwd is not reliably the repo root.
# Question set lives in the repo-level data folder.
QUESTIONS_FILE = Path(__file__).resolve().parents[1] / "data" / "test_questions.xlsx"
# Results are tracked in git: they are the evidence for the paper.
EXPORT_DIR = Path(__file__).resolve().parent / "results"

# Cache generated rows separately from judge scores.
ROWS_FILE = EXPORT_DIR / "dashboard_rows.csv"
RESULTS_FILE = EXPORT_DIR / "dashboard-eval.csv"

# The dashboard agent plans exactly this many charts per question.
CHARTS_PER_QUESTION = 3

# Grade each chart using its plan and generated code.
INPUT_COLUMNS = ["question_id", "question", "chart_index"]
OUTPUT_COLUMNS = ["chart_type", "columns_used", "rationale", "chart_code",
                  "chart_retry_count", "render_failed", "chart_error"]

# Use chart_error as judge context but exclude it from exports.
RESULT_COLUMNS = INPUT_COLUMNS + [
    "chart_type", "columns_used", "rationale",
    "chart_code", "chart_retry_count", "render_failed",
    "encoding_appropriateness", "rationale_soundness", "reasoning",
]


# Record plans because dashboard_node does not store them.
_planned = []


class _RecordingChain:
    """Pass-through proxy over plan_chain that keeps a copy of the plan.

    dashboard_node looks plan_chain up as a module global at call time,
    so swapping the attribute is enough. The real chain, prompt, node,
    and routing all still run — nothing about the agent changes.
    """

    def __init__(self, inner):
        self._inner = inner

    def invoke(self, *args, **kwargs):
        plan = self._inner.invoke(*args, **kwargs)
        _planned.append(plan.charts)
        return plan


dashboard_agent.plan_chain = _RecordingChain(dashboard_agent.plan_chain)


# Generate reasoning before scores to reduce post-hoc justification.
class DashboardEvalOutput(BaseModel):
    """Judge verdict on one planned chart."""
    reasoning: str = Field(
        description="The analytic task identified for this chart and the "
                    "anchor-table line applied to it, naming the chart "
                    "type chosen and why it does or does not fit.")
    encoding_appropriateness: float = Field(
        ge=0.0, le=1.0,
        description="1.0 for the best-fit chart type for the identified "
                    "task, 0.5 for neither best nor significantly worse, "
                    "0.0 for significantly worse. See the prompt.")
    rationale_soundness: bool = Field(
        description="True only if the stated rationale is grounded in "
                    "properties this result set actually has.")


# Enforce score ranges through the output schema.
dashboard_evaluator = create_llm_as_judge(
    prompt=DASHBOARD_EVAL_PROMPT,
    judge=llm_judge,
    output_schema=DashboardEvalOutput,
)


def _clarification_reply(question: str, clarification: str) -> str:
    """Stand in for the user for one clarification round.

    DeepSeek rather than one of the pipeline's own models: it keeps the
    simulated user independent of the system under test, and off the
    Groq free-tier TPM budget the graph is already spending.
    """
    prompt = CLARIFICATION_REPLY_PROMPT.format(
        question=question, clarification=clarification)
    return llm_judge.invoke([HumanMessage(content=prompt)]).content.strip()


def _run_question(question: str) -> tuple[dict, list[dict]]:
    """Run one question end to end and return (final state, chart plan)."""
    _planned.clear()

    state = graph.invoke({
        "messages": [HumanMessage(content=question)],
        "route": "unclassified",
        "retry_count": 0,
        "chart_retry_count": 0,
        # The loop below guarantees dashboard generation.
        "wants_dashboard": True,
    })

    # Stop after one clarification to avoid simulated-user loops.
    if state.get("route") == "needs_clarification":
        reply = _clarification_reply(question, state["messages"][-1].content)
        # Pass state because the graph has no checkpointer.
        state = graph.invoke({
            **state,
            "messages": state["messages"] + [HumanMessage(content=reply)],
            "wants_dashboard": True,
        })

    # Run the dashboard directly because the supervisor resets its flag.
    if state.get("sql_result") is not None:
        # Use the same retry limit as the compiled graph.
        while route_after_dashboard(state) == "retry":
            state = dashboard_node(state)

    return state, _planned[0] if _planned else []


def _flatten_charts(question_id: int, question: str, state: dict,
                    plan: list[dict]) -> list[dict]:
    """Expand one run into 3 rows, one per planned chart."""
    # Share generated code and retry details across all charts.
    shared = {
        "chart_code": state.get("chart_code"),
        "chart_retry_count": state.get("chart_retry_count", 0),
        "render_failed": state.get("chart_figures") is None,
        "chart_error": state.get("chart_error"),
    }

    rows = []
    for i in range(CHARTS_PER_QUESTION):
        # Emit three empty chart rows if planning fails.
        chart = plan[i] if i < len(plan) else {}
        rows.append({
            "question_id": question_id,
            "question": question,
            "chart_index": i + 1,
            "chart_type": chart.get("chart_type"),
            # Serialize lists so they survive CSV round trips.
            "columns_used": json.dumps(chart.get("columns_used")),
            "rationale": chart.get("rationale"),
            **shared,
        })
    return rows


def gather(offset: int = 0) -> pd.DataFrame:
    """Run every question through the pipeline and flatten to 60 rows.

    Serial by necessity: llm_3 plans and codes the charts on Groq's free
    tier, where concurrent runs trip the 8k TPM ceiling. Any failure
    comes back as a normal row so one bad question does not abort the
    other nineteen.
    """
    questions = pd.read_excel(QUESTIONS_FILE)["QUESTION"].tolist()

    rows = []
    for question_id, question in enumerate(questions):
        if question_id < offset:
            continue
        print(f"[{question_id + 1}/{len(questions)}] {question[:70]}", flush=True)
        try:
            state, plan = _run_question(question)
        except Exception as e:
            state, plan = {"chart_error": f"{type(e).__name__}: {e}"}, []
        rows.extend(_flatten_charts(question_id, question, state, plan))

    return pd.DataFrame(rows)


def seed_dataset(rows: pd.DataFrame):
    """Upload the flattened charts, reusing the dataset if it exists.

    upload_dataframe only creates, so a second call 409s once the
    dataset is there. Checking first makes this safe to re-run.
    """
    if client.has_dataset(dataset_name=DATASET_NAME):
        dataset = client.read_dataset(dataset_name=DATASET_NAME)
        print(f"dataset: {dataset.name} ({dataset.id}) already exists")
        return dataset

    dataset = client.upload_dataframe(
        df=rows,
        name=DATASET_NAME,
        input_keys=INPUT_COLUMNS,
        output_keys=OUTPUT_COLUMNS,
        description="Charts planned by the dashboard agent, three per "
                    "gold-standard question, for evaluating visualization "
                    "choice.",
    )

    print(f"dataset: {dataset.name} ({dataset.id})")
    print(f"uploaded {len(rows)} rows")
    return dataset


def judge(rows: pd.DataFrame) -> pd.DataFrame:
    """Score every row and append the judge's two verdicts.

    No evaluate() call: the rows were frozen when the pipeline ran during
    gathering, so there is nothing left to execute and a target function
    would only echo the dataset back at itself.
    """
    scored = []
    for _, row in rows.iterrows():
        # Convert row values to JSON-safe Python types.
        record = json.loads(row.to_frame().T.to_json(orient="records"))[0]
        inputs = {c: record[c] for c in INPUT_COLUMNS}
        outputs = {c: record[c] for c in OUTPUT_COLUMNS}

        try:
            result = dashboard_evaluator(inputs=inputs, outputs=outputs)
            scored.append({
                "encoding_appropriateness": result.encoding_appropriateness,
                "rationale_soundness": result.rationale_soundness,
                "reasoning": result.reasoning,
            })
        except Exception as e:
            # A judge failure stays visible as a null score, not a zero.
            scored.append({
                "encoding_appropriateness": None,
                "rationale_soundness": None,
                "reasoning": f"{type(e).__name__}: {e}",
            })
        print(f"judged {len(scored)}/{len(rows)}", flush=True)

    return pd.concat([rows.reset_index(drop=True), pd.DataFrame(scored)],
                     axis=1)


if __name__ == "__main__":
    # Resume from an index while keeping cached earlier rows.
    offset = int(sys.argv[1]) if len(sys.argv) > 1 else 0

    EXPORT_DIR.mkdir(exist_ok=True)

    if ROWS_FILE.exists() and not offset:
        rows = pd.read_csv(ROWS_FILE)
        print(f"loaded {len(rows)} gathered rows from {ROWS_FILE.name}")
    else:
        rows = gather(offset)
        if offset and ROWS_FILE.exists():
            done = pd.read_csv(ROWS_FILE)
            rows = pd.concat([done[done["question_id"] < offset], rows])
        rows.to_csv(ROWS_FILE, index=False)
        print(f"gathered {len(rows)} rows -> {ROWS_FILE.name}")

    seed_dataset(rows)

    results = judge(rows)
    results[RESULT_COLUMNS].to_csv(RESULTS_FILE, index=False)
    print(f"wrote {len(results)} scored rows -> {RESULTS_FILE}")
