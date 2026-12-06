# Throwaway check: runs the full pipeline on the same 5 tune questions for
# each of the four writers and saves everything in dummy/: one .json per
# writer, results.csv (one row per question and writer) and summary.md.
# Run from the repo root: python dummy/throw_away.py

import csv
import glob
import json
import os
import random
import subprocess
import sys

sys.path.insert(0, os.getcwd())
os.environ["LANGSMITH_TRACING"] = "false"

from evaluation.bird_data import load_split  # noqa: E402
from evaluation.bird_score import execution_accuracy  # noqa: E402
from evaluation.call_log import CallLog, add_hosts  # noqa: E402
from sqai.database import run_query  # noqa: E402
from sqai.graph import sql_graph  # noqa: E402
from sqai.llm import models  # noqa: E402

out_dir = "dummy"
# The four writers the paper compares; the helpers come from .env.
writers = ["deepseek:deepseek-flash", "novita:zai-org/glm-5.3-flash",
           "novita:qwen/qwen3.8-flash",
           "openrouter_writer:google/gemma-4-31b-it"]


class FullCallLog(CallLog):
    """The usual call log, plus what each model actually answered."""

    def on_llm_end(self, response, *, run_id, **kwargs):
        """Log the call as usual, then keep the model's tool-call answer."""
        super().on_llm_end(response, run_id=run_id, **kwargs)
        message = response.generations[0][0].message
        calls = getattr(message, "tool_calls", None) or []
        self.calls[-1]["answer"] = calls[0]["args"] if calls else None
        self.calls[-1]["text"] = (message.content or "")[:500]


def main():
    """Run the 5 questions for the current writer, then the summary."""
    # The models are read from the environment when sqai.llm is imported,
    # so each writer runs in its own process.
    if sys.argv[1:] != ["one"]:
        for writer in writers:
            subprocess.run([sys.executable, __file__, "one"], check=True,
                           env={**os.environ, "SQAI_WRITER_MODEL": writer})
        return

    # Same 5 questions for every writer: two easy, two medium, one hard.
    rng = random.Random(42)
    tune = load_split("tune")
    questions = []
    for level, n in ((1, 2), (2, 2), (3, 1)):
        questions += rng.sample(
            [q for q in tune if q["difficulty"] == f"level {level}"], n)

    writer = models["writer"].split(":", 1)[1].split("/")[-1]
    rows = []
    for item in questions:
        log = FullCallLog()
        state = {"question": item["question"], "db_id": item["db_id"],
                 "evidence": item["evidence"], "retry_count": 0}
        # Every step's output in order, so each attempt can be followed.
        steps = []
        for update in sql_graph.stream(state, {"callbacks": [log]},
                                       stream_mode="updates"):
            for node, values in update.items():
                values = dict(values)
                # Keep only the table names the selector picked.
                values["tables"] = (values.pop("schema_metadata", None)
                                    or {}).get("tables")
                if values.get("sql_result") is not None:
                    values["sql_result"] = values["sql_result"][:5]
                steps.append({"node": node, **{
                    k: values.get(k) for k in ("sql_query", "sql_reasoning",
                                               "sql_error", "retry_count",
                                               "sql_result", "tables")
                    if k in values}})
        sql = next((s["sql_query"] for s in reversed(steps)
                    if s.get("sql_query")), "")
        rows.append({**item, "sql": sql, "steps": steps,
                     "calls": add_hosts(log.calls)})
        print(f"{writer} q{item['question_id']} done")

    # Official EX, then both answers' rows side by side to see why it failed.
    gold = {q["question_id"]: q["SQL"] for q in questions}
    for row, ex in zip(rows, execution_accuracy(rows, gold, "sql")):
        row["ex"] = ex
        for key, sql in (("gold_rows", row["SQL"]), ("pred_rows", row["sql"])):
            try:
                result = run_query(sql, row["db_id"]) if sql else []
                row[key] = {"count": len(result),
                            "columns": len(result[0]) if result else 0,
                            "first": [list(r) for r in result[:5]]}
            except Exception as e:  # a broken query is a finding, not a crash
                row[key] = {"error": str(e)}
    with open(os.path.join(out_dir, f"{writer}.json"), "w") as f:
        json.dump({"models": models, "rows": rows}, f, indent=2, default=str)

    # The summary and the table cover every writer run so far.
    lines = ["# Dummy run (5 tune questions per writer)", ""]
    table = []
    for path in sorted(glob.glob(os.path.join(out_dir, "*.json"))):
        data = json.load(open(path))
        rows = data["rows"]
        for r in rows:
            gold_rows, pred_rows = r["gold_rows"], r["pred_rows"]
            # A rough guess at why the answer did not match the gold one.
            if r["ex"]:
                mismatch = ""
            elif "error" in pred_rows:
                mismatch = "query error"
            elif pred_rows["count"] == 0:
                mismatch = "returned no rows"
            elif pred_rows["columns"] != gold_rows.get("columns"):
                mismatch = (f"columns {pred_rows['columns']} vs gold "
                            f"{gold_rows.get('columns')}")
            elif pred_rows["count"] != gold_rows.get("count"):
                mismatch = (f"rows {pred_rows['count']} vs gold "
                            f"{gold_rows.get('count')}")
            else:
                mismatch = "same shape, different values"
            verdicts = [c["answer"] or {} for c in r["calls"]
                        if c["step"] == "executor"]
            usage = [c.get("usage") or {} for c in r["calls"]]
            table.append({
                "writer": data["models"]["writer"],
                "question_id": r["question_id"],
                "level": r["difficulty"],
                "db_id": r["db_id"],
                "question": r["question"],
                "evidence": r["evidence"],
                "gold_sql": r["SQL"],
                "selected_tables": ", ".join(next(
                    (s["tables"] for s in r["steps"] if s.get("tables")),
                    [])),
                "final_sql": r["sql"],
                "attempts": sum(s["node"] == "sql_writer"
                                for s in r["steps"]),
                "retries": r["steps"][-1].get("retry_count", 0),
                "validator_verdict": " / ".join(
                    str(v.get("is_valid")) for v in verdicts),
                "validator_reason": " / ".join(
                    v.get("reason", "") for v in verdicts),
                "error": next((s["sql_error"] for s in reversed(r["steps"])
                               if s.get("sql_error")), ""),
                "ex_match": r["ex"],
                "mismatch_reason": mismatch,
                "input_tokens": sum(u.get("prompt_tokens", 0) for u in usage),
                "output_tokens": sum(u.get("completion_tokens", 0)
                                     for u in usage),
                "cost": round(sum(u.get("cost") or 0 for u in usage), 6),
            })
        tokens = sum((c.get("usage") or {}).get("total_tokens", 0)
                     for r in rows for c in r["calls"])
        cost = sum((c.get("usage") or {}).get("cost") or 0
                   for r in rows for c in r["calls"])
        lines += [f"## {data['models']['writer']}",
                  f"EX {sum(r['ex'] for r in rows)}/{len(rows)}, "
                  f"{tokens} tokens, ${cost:.5f} on OpenRouter "
                  "(DeepSeek and Novita calls are not priced here)", ""]
        failed = [t for t in table[-len(rows):] if not t["ex_match"]]
        for t in failed:
            lines.append(f"- q{t['question_id']} ({t['level']}, "
                         f"{t['db_id']}): {t['mismatch_reason']}, "
                         f"{t['retries']} failed attempts")
        lines.append("")
    with open(os.path.join(out_dir, "summary.md"), "w") as f:
        f.write("\n".join(lines))
    # Long text is quoted by the csv module, so it loads cleanly in pandas.
    with open(os.path.join(out_dir, "results.csv"), "w", newline="") as f:
        writer_csv = csv.DictWriter(f, fieldnames=list(table[0]))
        writer_csv.writeheader()
        writer_csv.writerows(table)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
