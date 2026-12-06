"""Read-only access to the BIRD SQLite databases.

Each BIRD question names its database (db_id). The file for it is
<SQAI_DB_ROOT>/<db_id>/<db_id>.sqlite, opened read-only so no query
can change the data.
"""

import functools
import os
import sqlite3
import time
from contextlib import closing

from langchain_community.utilities import SQLDatabase

# Folder holding one sub-folder per database (dev by default).
DB_ROOT = os.getenv("SQAI_DB_ROOT",
                    "data/bird/dev_20240627/dev_databases")

# Same limit as the official BIRD scorer.
QUERY_TIMEOUT_S = 30


def db_path(db_id: str) -> str:
    """Return the SQLite file path for one database."""
    return os.path.join(DB_ROOT, db_id, f"{db_id}.sqlite")


@functools.cache
def get_db(db_id: str) -> SQLDatabase:
    """Return a cached read-only LangChain wrapper for schema lookups."""
    uri = f"sqlite:///file:{db_path(db_id)}?mode=ro&uri=true"
    return SQLDatabase.from_uri(uri)


def _connect(db_id: str) -> sqlite3.Connection:
    """Open a fresh read-only connection, so threads never share one."""
    return sqlite3.connect(f"file:{db_path(db_id)}?mode=ro", uri=True)


def explain(sql: str, db_id: str) -> str:
    """Return SQLite's query plan as text; raises if the SQL is invalid."""
    with closing(_connect(db_id)) as conn:
        rows = conn.execute(f"EXPLAIN QUERY PLAN {sql}").fetchall()
    return "\n".join(str(row) for row in rows)


def run_query(sql: str, db_id: str) -> tuple[list[tuple], list[str]]:
    """Run one query and return its rows and column names.

    Raises sqlite3.OperationalError ("interrupted") after the timeout.
    """
    deadline = time.monotonic() + QUERY_TIMEOUT_S
    with closing(_connect(db_id)) as conn:
        # A non-zero return from the handler aborts the running query.
        conn.set_progress_handler(
            lambda: time.monotonic() > deadline, 10_000)
        cursor = conn.execute(sql)
        rows = cursor.fetchall()
        columns = [col[0] for col in cursor.description or []]
    return rows, columns
