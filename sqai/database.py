"""Read-only access to the BIRD SQLite databases.

Each BIRD question names its database (db_id). Its file is
<root>/<db_id>/<db_id>.sqlite under the dev or the train folder; the
two sets never share a database name, so db_id alone finds the file.
"""

import functools
import os
import sqlite3
import time
from contextlib import closing

from langchain_community.utilities import SQLDatabase

# Folders holding one sub-folder per database.
DB_ROOTS = ("data/bird/dev_20240627/dev_databases",
            "data/bird/train/train_databases")

# Same limit as the official BIRD scorer.
QUERY_TIMEOUT_S = 30


def db_path(db_id: str) -> str:
    """Return the SQLite file for one database, or stop if it is missing."""
    for root in DB_ROOTS:
        path = os.path.join(root, db_id, f"{db_id}.sqlite")
        if os.path.isfile(path):
            return path
    raise FileNotFoundError(
        f"No SQLite file for '{db_id}' under {DB_ROOTS}; run the "
        "data_prep fetch scripts from the repo root.")


@functools.cache
def get_db(db_id: str) -> SQLDatabase:
    """Return a cached read-only LangChain wrapper for schema lookups."""
    return SQLDatabase.from_uri(
        f"sqlite:///file:{db_path(db_id)}?mode=ro&uri=true")


def _connect(db_id: str) -> sqlite3.Connection:
    """Open a fresh read-only connection, so threads never share one."""
    return sqlite3.connect(f"file:{db_path(db_id)}?mode=ro", uri=True)


def explain(sql: str, db_id: str) -> str:
    """Return SQLite's query plan as text; raises if the SQL is invalid."""
    with closing(_connect(db_id)) as conn:
        rows = conn.execute(f"EXPLAIN QUERY PLAN {sql}").fetchall()
    return "\n".join(str(row) for row in rows)


def run_query(sql: str, db_id: str) -> list[tuple]:
    """Run one query and return its rows.

    Raises sqlite3.OperationalError ("interrupted") after the timeout.
    """
    deadline = time.monotonic() + QUERY_TIMEOUT_S
    with closing(_connect(db_id)) as conn:
        # A non-zero return from the handler aborts the running query.
        conn.set_progress_handler(
            lambda: time.monotonic() > deadline, 10_000)
        return conn.execute(sql).fetchall()
