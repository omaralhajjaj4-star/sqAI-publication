# Throwaway check: runs the full pipeline on 5 tune questions with the writer
# set in SQAI_WRITER_MODEL, saves everything in dummy/, then rewrites
# dummy/summary.md from every writer run so far.
# Run from the repo root: python dummy/throw_away.py

import glob
import json
import os
import random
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
                values.pop("schema_metadata", None)
                if values.get("sql_result") is not None:
                    values["sql_result"] = values["sql_result"][:5]
                steps.append({"node": node, **{
                    k: values.get(k) for k in ("sql_query", "sql_reasoning",
                                               "sql_error", "retry_count",
                                               "sql_result") if k in values}})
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

    # The summary covers every writer that has been run so far.
    lines = ["# Dummy run (5 tune questions per writer)", ""]
    for path in sorted(glob.glob(os.path.join(out_dir, "*.json"))):
        data = json.load(open(path))
        rows = data["rows"]
        tokens = sum((c.get("usage") or {}).get("total_tokens", 0)
                     for r in rows for c in r["calls"])
        cost = sum((c.get("usage") or {}).get("cost") or 0
                   for r in rows for c in r["calls"])
        lines += [f"## {data['models']['writer']}",
                  f"EX {sum(r['ex'] for r in rows)}/{len(rows)}, "
                  f"{tokens} tokens, ${cost:.5f} on OpenRouter "
                  "(DeepSeek and Novita calls are not priced here)", ""]
        for r in rows:
            if r["ex"]:
                continue
            retries = r["steps"][-1].get("retry_count", 0)
            lines.append(
                f"- q{r['question_id']} ({r['difficulty']}, {r['db_id']}): "
                f"{retries} failed attempts; got "
                f"{r['pred_rows'].get('count', 'error')} rows x "
                f"{r['pred_rows'].get('columns', '-')} cols, gold "
                f"{r['gold_rows'].get('count', 'error')} x "
                f"{r['gold_rows'].get('columns', '-')}")
        lines.append("")
    with open(os.path.join(out_dir, "summary.md"), "w") as f:
        f.write("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
