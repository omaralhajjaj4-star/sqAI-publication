import os
import sys
import json
from pathlib import Path
import pandas as pd
import sqlglot
from sqlglot import exp
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from langsmith import Client
from langsmith.evaluation import evaluate
from openevals.llm import create_llm_as_judge
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage
from sqai.prompts import SQL_EVAL_PROMPT, ANSWER_EVAL_PROMPT
from sqai.graph import graph

load_dotenv()

# Create the LangSmith client.
client = Client()

# Keep dataset names model-independent across model runs.
DATASET_NAME = "sqai-text2sql-eval"

# Anchored to this file, the cwd is not reliably the repo root.
# Question set lives in the repo-level data folder.
QUESTIONS_FILE = Path(__file__).resolve().parents[1] / "data" / "test_questions.xlsx"

# Pair each user question with its reference SQL.
INPUT_COLUMNS = ["QUESTION"]
OUTPUT_COLUMNS = ["SQL", "DIFFICULTY"]


# Upload evaluation examples to LangSmith.
def seed_dataset():
    """Upload the workbook's columns, reusing the dataset if it exists.

    upload_dataframe only creates, so a second call 409s once the
    dataset is there. Checking first makes this safe to re-run.
    """
    if client.has_dataset(dataset_name=DATASET_NAME):
        dataset = client.read_dataset(dataset_name=DATASET_NAME)
        print(f"dataset: {dataset.name} ({dataset.id}) already exists")
        return dataset

    df = pd.read_excel(QUESTIONS_FILE)

    dataset = client.upload_dataframe(
        df=df,
        name=DATASET_NAME,
        input_keys=INPUT_COLUMNS,
        output_keys=OUTPUT_COLUMNS,
        description="Natural-language questions paired with gold SQL, "
                    "for evaluating the text-to-SQL pipeline.",
    )

    print(f"dataset: {dataset.name} ({dataset.id})")
    print(f"uploaded {len(df)} rows")
    return dataset


class JsonModeChatOpenAI(ChatOpenAI):
    """Force json_mode when openevals asks for structured output.

    deepseek-v4-flash is a thinking model: it rejects json_schema with
    "response_format type is unavailable" and function_calling with
    "Thinking mode does not support this tool_choice". json_mode is the
    only method it accepts, and openevals calls with_structured_output
    without a method argument, so the default has to live here.
    """

    def with_structured_output(self, schema, **kwargs):
        kwargs.setdefault("method", "json_mode")
        return super().with_structured_output(schema, **kwargs)


llm_judge = JsonModeChatOpenAI(
    base_url="https://api.deepseek.com",
    api_key=os.getenv("DEEPSEEK_API_KEY"),
    model="deepseek-v4-flash",
    temperature=0,
)


# Generate reasoning before scores to reduce post-hoc justification.
class SQLEvalOutput(BaseModel):
    """Judge verdict on whether the generated SQL captures intent."""
    reasoning: str = Field(
        description="Concrete comparison of the generated SQL against "
                    "the question and the reference, naming the "
                    "specific tables, filters, or aggregates that "
                    "differ.")
    semantic_score: float = Field(
        ge=0.0, le=1.0,
        description="1.0 when the query answers the question, 0.0 when "
                    "it does not. See the rubric in the prompt.")


class AnswerEvalOutput(BaseModel):
    """Judge verdict on the final user-facing answer."""
    reasoning: str = Field(
        description="Whether the answer states what the question asked "
                    "for, and whether the returned rows support it.")
    answer_correct: bool = Field(
        description="True only if the answer both addresses the "
                    "question and is grounded in the returned rows.")


# Use separate judges for SQL accuracy and answer quality.
sql_evaluator = create_llm_as_judge(
    prompt=SQL_EVAL_PROMPT,
    judge=llm_judge,
    output_schema=SQLEvalOutput,
)

answer_evaluator = create_llm_as_judge(
    prompt=ANSWER_EVAL_PROMPT,
    judge=llm_judge,
    output_schema=AnswerEvalOutput,
)

# Limit rows included in the answer judge's prompt.
JUDGE_ROW_LIMIT = 20


def _flatten(state: dict, clarification: str, reply: str) -> dict:
    """Reduce the final graph state to the keys the judges read."""
    df = state.get("sql_result")
    messages = state.get("messages") or []
    ran = isinstance(df, pd.DataFrame)
    return {
        "sql_query": state.get("sql_query"),
        "final_answer": messages[-1].content if messages else "",
        # Convert database values to JSON-safe Python types.
        "sql_result": json.loads(df.head(JUDGE_ROW_LIMIT).to_json(
            orient="records", date_format="iso")) if ran else [],
        "row_count": int(len(df)) if ran else 0,
        # Zero rows still counts as having run.
        "executed": ran,
        "retry_count": state.get("retry_count", 0),
        "sql_error": state.get("sql_error"),
        "unanswerable": bool(state.get("unanswerable")),
        "route": state.get("route"),
        "needed_clarification": bool(clarification),
        "clarification_question": clarification,
        "clarification_reply": reply,
    }


def run_pipeline(inputs: dict) -> dict:
    """Run one question through the graph and flatten the result.

    A supervisor clarification ends the graph before any SQL is
    written, so the question is answered once and the run continued.
    Without that, an ambiguous question would score zero for routing
    reasons rather than for SQL quality. Any failure comes back as a
    normal result so one bad example does not abort the other nineteen.
    """
    question = inputs["QUESTION"]
    asked = reply = ""

    try:
        state = graph.invoke({
            "messages": [HumanMessage(content=question)],
            "route": "unclassified",
            "retry_count": 0,
            "chart_retry_count": 0,
        })

        # Stop after one clarification to avoid simulated-user loops.
        if state.get("route") == "needs_clarification":
            asked = state["messages"][-1].content
            # Flush the prompt before evaluation continues.
            print(f"\n  question : {question}", flush=True)
            print(f"  agent asks: {asked}", flush=True)
            reply = input("  your answer: ").strip()
            # Pass state because the graph has no checkpointer.
            state = graph.invoke({
                **state,
                "messages": state["messages"] + [HumanMessage(content=reply)],
            })

        return _flatten(state, asked, reply)
    except Exception as e:
        failed = {"sql_error": f"{type(e).__name__}: {e}"}
        return _flatten(failed, asked, reply)


def _norm(node) -> str:
    """Normalised text for one AST node, so cosmetics don't count."""
    return node.sql(dialect="postgres", normalize=True)


def _components(sql: str) -> dict[str, set]:
    """Split a query into the seven comparable component sets."""
    # Reject prose and empty SQL instead of scoring invalid queries.
    tree = sqlglot.parse_one(sql, dialect="postgres",
                             error_level=sqlglot.ErrorLevel.RAISE)

    # Ignore table qualifiers when comparing equivalent columns.
    for column in tree.find_all(exp.Column):
        column.set("table", None)

    return {
        "tables": {t.name.lower() for t in tree.find_all(exp.Table)},
        "joins": {t.name.lower() for j in tree.find_all(exp.Join)
                  for t in j.find_all(exp.Table)},
        "predicates": {_norm(p) for p in tree.find_all(exp.Predicate)},
        "grouping": {_norm(g) for g in tree.find_all(exp.Group)},
        "ordering": {_norm(o) for o in tree.find_all(exp.Order)},
        "limits": {_norm(x) for x in tree.find_all(exp.Limit)},
        "aggregations": {_norm(a) for a in tree.find_all(exp.AggFunc)},
    }


def _jaccard(a: set, b: set) -> float:
    """Overlap of two component sets, agreeing on nothing being 1.0."""
    # Treat two ungrouped queries as a grouping match.
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


# One function per column, each named after the column it produces.
def sql_semantic_correctness(inputs, outputs, reference_outputs):
    """DeepSeek's 0.0-1.0 verdict on whether the SQL matches intent."""
    result = sql_evaluator(inputs=inputs, outputs=outputs,
                           reference_outputs=reference_outputs)
    return {"score": result.semantic_score, "comment": result.reasoning}


def component_correctness(outputs, reference_outputs):
    """Mean structural overlap with the reference query.

    A heuristic, not semantic equivalence: a correct query using a CTE
    where the reference used a subquery scores below 1.0. That is what
    sql_semantic_correctness is for.
    """
    predicted = outputs.get("sql_query")
    if not predicted:
        return {"score": 0.0, "comment": "no SQL generated"}

    # Raise for invalid reference SQL instead of scoring zero.
    gold = _components(reference_outputs["SQL"])
    try:
        pred = _components(predicted)
    except Exception as e:
        return {"score": 0.0, "comment": f"unparseable SQL: {e}"}

    scores = {name: _jaccard(pred[name], gold[name]) for name in gold}
    return {"score": sum(scores.values()) / len(scores),
            "comment": ", ".join(f"{k}={v:.2f}" for k, v in scores.items())}


def execution_accuracy(outputs):
    """Did the generated SQL run. Zero rows still counts as ran."""
    return {"score": int(outputs.get("executed", False)),
            "comment": outputs.get("sql_error") or ""}


def answer_correctness(inputs, outputs):
    """DeepSeek's verdict on the reply the user actually saw."""
    result = answer_evaluator(inputs=inputs, outputs=outputs)
    return {"score": int(result.answer_correct), "comment": result.reasoning}


def retry_count(outputs):
    """Correction attempts after the first SQL. Lower is better."""
    return {"score": outputs.get("retry_count", 0)}


# Score clarification requests as one, where lower is better.
def needed_clarification(outputs):
    """Whether the run took a clarification round before any SQL."""
    return {"score": int(outputs.get("needed_clarification", False)),
            "comment": outputs.get("clarification_question") or ""}


# Run serially to keep prompts and rate limits reliable.
if __name__ == "__main__":
    # Resume evaluation from an optional zero-based start index.
    offset = int(sys.argv[1]) if len(sys.argv) > 1 else 0

    evaluate(
        run_pipeline,
        data=list(client.list_examples(dataset_name=DATASET_NAME,
                                       offset=offset)),
        evaluators=[sql_semantic_correctness, component_correctness,
                    execution_accuracy, answer_correctness, retry_count,
                    needed_clarification],
        experiment_prefix="gemini-3.5-flash-lite",
        max_concurrency=0,
        client=client,
    )
