# Read-only access to the BIRD SQLite files, one file per database.
# Dev and train never share a database name, so db_id is enough to find it.

import functools
import os
import sqlite3
import time
from contextlib import closing

from langchain_community.utilities import SQLDatabase

# The two folders that hold one sub-folder per database.
db_roots = ("data/bird/dev_20240627/dev_databases",
            "data/bird/train/train_databases")

# Same time limit the official BIRD scorer uses.
query_timeout_s = 30


def db_path(db_id: str) -> str:
    """Find the .sqlite file for a database, or say it is missing."""
    for root in db_roots:
        path = os.path.join(root, db_id, f"{db_id}.sqlite")
        if os.path.isfile(path):
            return path
    raise FileNotFoundError(
        f"No SQLite file for '{db_id}' under {db_roots}; run the "
        "data_prep fetch scripts from the repo root.")


@functools.cache
def get_db(db_id: str) -> SQLDatabase:
    """Open a database once (read-only) and reuse it for schema lookups."""
    return SQLDatabase.from_uri(
        f"sqlite:///file:{db_path(db_id)}?mode=ro&uri=true")


def _connect(db_id: str) -> sqlite3.Connection:
    """Open a new read-only connection so threads never share one."""
    return sqlite3.connect(f"file:{db_path(db_id)}?mode=ro", uri=True)


def explain(sql: str, db_id: str) -> str:
    """Get SQLite's plan for a query; this fails if the SQL is broken."""
    with closing(_connect(db_id)) as conn:
        rows = conn.execute(f"EXPLAIN QUERY PLAN {sql}").fetchall()
    return "\n".join(str(row) for row in rows)


def run_query_with_columns(sql: str,
                           db_id: str) -> tuple[list[str], list[tuple]]:
    """Run a query and return its column names and rows, with a time limit."""
    deadline = time.monotonic() + query_timeout_s
    with closing(_connect(db_id)) as conn:
        # SQLite calls this every so often and stops the query once it
        # returns True, i.e. once time is up.
        conn.set_progress_handler(
            lambda: time.monotonic() > deadline, 10_000)
        cursor = conn.execute(sql)
        rows = cursor.fetchall()
        return [col[0] for col in cursor.description or []], rows


def run_query(sql: str, db_id: str) -> list[tuple]:
    """Run a query and return only its rows."""
    return run_query_with_columns(sql, db_id)[1]
