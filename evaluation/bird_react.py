# The ReAct ablation: the writer on its own, with three read-only tools.
# Same model, prompt, examples, schema and evidence as the pipeline writer,
# but no supervisor, validator or retry. An answer only counts once the
# model has tested a query with run_sql.

import re

from langchain_core.messages import HumanMessage, ToolMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.tools import tool

from sqai.database import get_db, run_query_with_columns
from sqai.llm import writer_llm
from sqai.prompts import (react_test_first_prompt, react_tools_prompt,
                          sql_prompt)
from sqai.sql_agents import (SQLWriterOutput, preview_chars, preview_rows,
                             sql_errors)

# Tool calls allowed per question, rejected answers included; the accepted
# answer is not one.
max_tool_calls = 5
answer_tool = SQLWriterOutput.__name__
prompt = ChatPromptTemplate.from_template(
    sql_prompt + "\n\n" + react_tools_prompt)


def make_tools(db_id: str) -> list:
    """Build the three read-only tools for one question's database."""
    db = get_db(db_id)

    @tool
    def list_tables() -> str:
        """List the names of every table in the database."""
        return ", ".join(db.get_usable_table_names())

    @tool
    def describe_table(table: str) -> str:
        """Show one table's columns and 3 sample rows."""
        try:
            return db.get_table_info(table_names=[table])
        except ValueError as e:
            # An unknown table name comes back to the model as text.
            return f"Error: {e}"

    @tool
    def run_sql(sql: str) -> str:
        """Run a read-only SELECT and show its columns and first rows."""
        try:
            columns, rows = run_query_with_columns(sql, db_id)
        except sql_errors as e:
            return f"SQLite error: {e}"
        # Same preview size the validator sees in the pipeline.
        preview = "\n".join(str(tuple(str(v)[:preview_chars] for v in row))
                            for row in rows[:preview_rows])
        return (f"Columns: {', '.join(columns)}\nRow count: {len(rows)}\n"
                f"{preview or '(no rows)'}")

    return [list_tables, describe_table, run_sql]


def text_sql(text: str) -> str:
    """Pull the query out of a plain-text reply, or '' if it holds none."""
    # Only clear cases count: a code block, or a reply that is just SQL.
    fenced = re.search(r"```(?:sql)?\s*(.*?)```", text, re.S | re.I)
    sql = (fenced.group(1) if fenced else text).strip()
    return sql if re.match(r"(SELECT|WITH)\b", sql, re.I) else ""


def react(item: dict, config: dict) -> dict:
    """Let the writer use the tools, then return its answer and its steps."""
    tools = {t.name: t for t in make_tools(item["db_id"])}
    llm = writer_llm.bind_tools([*tools.values(), SQLWriterOutput])
    messages = prompt.format_messages(
        schema=get_db(item["db_id"]).get_table_info(),
        user_query=item["question"],
        evidence=item["evidence"],
        previous_sql="",
        previous_error="",
        max_tool_calls=max_tool_calls,
    )
    steps = []
    while True:
        reply = llm.invoke(messages, config)
        messages.append(reply)
        # Checked before this reply, so the model must have seen a result.
        tested = any(s["tool"] == "run_sql" for s in steps)
        if not reply.tool_calls:
            # Some models write the answer as text instead of the tool.
            sql = text_sql(reply.text)
            if not sql:
                return {"sql": "", "tool_steps": steps, "stop": "no_answer"}
            if tested:
                return {"sql": sql, "tool_steps": steps,
                        "stop": "answered_text"}
            if len(steps) == max_tool_calls:
                return {"sql": "", "tool_steps": steps, "stop": "tool_cap"}
            steps.append({"tool": "rejected_answer", "args": {"sql": sql}})
            messages.append(HumanMessage(react_test_first_prompt))
            continue
        for call in reply.tool_calls:
            if call["name"] == answer_tool and tested:
                return {"sql": call["args"].get("sql_code") or "",
                        "tool_steps": steps, "stop": "answered"}
            if len(steps) == max_tool_calls:
                return {"sql": "", "tool_steps": steps, "stop": "tool_cap"}
            if call["name"] == answer_tool:
                # An untested answer is sent back and uses up a call.
                name, output = "rejected_answer", react_test_first_prompt
            else:
                name = call["name"]
                try:
                    output = tools[name].invoke(call["args"])
                except KeyError:
                    output = f"Error: no tool called {name}."
                except ValueError as e:
                    # Missing or wrong arguments also go back as text.
                    output = f"Error: {e}"
            steps.append({"tool": name, "args": call["args"]})
            # Every tool call needs a reply before the model is asked again.
            messages.append(ToolMessage(output, tool_call_id=call["id"]))
