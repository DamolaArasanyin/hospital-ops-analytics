"""Thin database layer on top of SQLAlchemy Core + PyMySQL."""
from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any, Iterable, Sequence

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from .config import SETTINGS

_ENGINE: Engine | None = None


def get_engine(echo: bool = False) -> Engine:
    """Return a cached SQLAlchemy engine."""
    global _ENGINE
    if _ENGINE is None:
        _ENGINE = create_engine(
            SETTINGS.url,
            echo=echo,
            pool_pre_ping=True,
            pool_recycle=1800,
            future=True,
        )
    return _ENGINE


def read_df(sql: str, params: dict[str, Any] | None = None) -> pd.DataFrame:
    """Run a SELECT and return a DataFrame."""
    with get_engine().connect() as conn:
        return pd.read_sql(text(sql), conn, params=params or {})


def execute(sql: str, params: dict[str, Any] | None = None) -> None:
    """Run a single statement (DDL/DML) and commit."""
    with get_engine().begin() as conn:
        conn.execute(text(sql), params or {})


def scalar(sql: str, params: dict[str, Any] | None = None) -> Any:
    """Return the first column of the first row."""
    with get_engine().connect() as conn:
        return conn.execute(text(sql), params or {}).scalar()


def call_procedure(name: str, args: Sequence[Any] = ()) -> list[Any] | None:
    """Call a stored procedure and return its last result set (if any).

    Uses the raw DBAPI cursor because stored procedures can emit multiple
    result sets, which SQLAlchemy's Core execution does not surface.
    """
    placeholders = ", ".join(["%s"] * len(args))
    statement = f"CALL {name}({placeholders})" if args else f"CALL {name}()"
    raw = get_engine().raw_connection()
    try:
        cursor = raw.cursor()
        cursor.execute(statement, tuple(args))
        rows = cursor.fetchall() if cursor.description else None
        while cursor.nextset():
            if cursor.description:
                rows = cursor.fetchall()
        cursor.close()
        raw.commit()
        return rows
    finally:
        raw.close()


# --------------------------------------------------------------------------- #
# Multi-statement script support
# --------------------------------------------------------------------------- #
_DELIMITER_RE = re.compile(r"^\s*DELIMITER\s+(\S+)\s*$", re.IGNORECASE)


def split_sql_script(script: str) -> list[str]:
    """Split a .sql file into statements.

    Supports the ``DELIMITER`` directive that MySQL/MariaDB clients understand
    but drivers do not, so stored procedures and triggers can live in plain
    .sql files.
    """
    statements: list[str] = []
    buffer: list[str] = []
    delimiter = ";"

    for raw_line in script.splitlines():
        line = raw_line.rstrip()
        match = _DELIMITER_RE.match(line)
        if match:
            # flush whatever we have with the *previous* delimiter
            pending = "\n".join(buffer).strip()
            if pending:
                statements.append(pending)
            buffer = []
            delimiter = match.group(1)
            continue

        buffer.append(line)
        joined = "\n".join(buffer)
        if joined.rstrip().endswith(delimiter):
            statement = joined.rstrip()[: -len(delimiter)].strip()
            if statement and not _is_comment_only(statement):
                statements.append(statement)
            buffer = []

    tail = "\n".join(buffer).strip()
    if tail and not _is_comment_only(tail):
        statements.append(tail)
    return statements


def _is_comment_only(statement: str) -> bool:
    stripped = "\n".join(
        line for line in statement.splitlines() if not line.strip().startswith("--")
    )
    return not stripped.strip()


def run_sql_file(path: str | Path, verbose: bool = True) -> int:
    """Execute every statement in a .sql file. Returns the statement count."""
    path = Path(path)
    statements = split_sql_script(path.read_text(encoding="utf-8"))
    engine = get_engine()
    started = time.perf_counter()
    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))
    if verbose:
        elapsed = time.perf_counter() - started
        print(f"  [sql] {path.name:<28} {len(statements):>3} statements  {elapsed:6.2f}s")
    return len(statements)


def insert_dataframe(
    df: pd.DataFrame,
    table: str,
    chunksize: int = 5000,
    truncate: bool = True,
) -> int:
    """Bulk-insert a DataFrame using multi-row INSERTs (portable, no LOAD DATA)."""
    if df.empty:
        return 0
    engine = get_engine()
    prepared = df.copy()
    prepared = prepared.astype(object).where(pd.notna(prepared), None)
    with engine.begin() as conn:
        if truncate:
            # TRUNCATE is DDL and refuses to run while FK constraints exist, so
            # checks are suspended for the moment of the truncate.
            conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
            conn.execute(text(f"TRUNCATE TABLE {table}"))
            conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
        prepared.to_sql(
            table,
            conn,
            if_exists="append",
            index=False,
            chunksize=chunksize,
            method="multi",
        )
    return len(prepared)


def table_counts(tables: Iterable[str]) -> dict[str, int]:
    """Row counts for a list of tables."""
    return {t: int(scalar(f"SELECT COUNT(*) FROM {t}") or 0) for t in tables}
