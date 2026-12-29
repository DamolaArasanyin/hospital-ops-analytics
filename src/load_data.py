"""Create the schema and bulk-load the generated CSVs into MySQL.

Load order respects foreign keys: dimensions first, then facts. Derived
measures (LOS, ED wait time, occupancy) are STORED generated columns, so they
are computed by the server, not shipped in the CSV.
"""
from __future__ import annotations

import time

import pandas as pd
from sqlalchemy import create_engine, text

from .config import RAW_DIR, SETTINGS, SQL_DIR
from .db import call_procedure, get_engine, insert_dataframe, run_sql_file, table_counts

TABLES = [
    "dim_patient",
    "dim_department",
    "dim_diagnosis",
    "fact_admission",
    "fact_ed_visit",
    "fact_billing",
    "fact_census",
]

DATE_COLS = {
    "dim_patient": ["birth_date", "registered_date"],
    "fact_billing": ["submitted_date", "paid_date"],
    "fact_census": ["census_date"],
}


def ensure_database() -> None:
    """CREATE DATABASE IF NOT EXISTS using a database-less connection."""
    engine = create_engine(SETTINGS.server_url, pool_pre_ping=True, future=True)
    with engine.begin() as conn:
        conn.execute(text(
            f"CREATE DATABASE IF NOT EXISTS `{SETTINGS.database}` "
            "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        ))
    engine.dispose()


def _prepare(table: str, frame: pd.DataFrame) -> pd.DataFrame:
    """Coerce dtypes so PyMySQL sees clean Python objects."""
    frame = frame.copy()
    for col in DATE_COLS.get(table, []):
        if col in frame.columns:
            frame[col] = (pd.to_datetime(frame[col], errors="coerce")
                          .dt.strftime("%Y-%m-%d"))
    # integers that pandas upcast because of NaNs
    for col in frame.columns:
        if col.endswith("_id") and frame[col].dtype == "float64":
            frame[col] = frame[col].astype("Int64")
    return frame


def load_all(verbose: bool = True) -> dict[str, int]:
    """Full load: schema -> dims -> facts -> views -> procedures -> marts."""
    ensure_database()
    started = time.perf_counter()

    run_sql_file(SQL_DIR / "00_schema.sql", verbose=verbose)

    for table in TABLES:
        path = RAW_DIR / f"{table}.csv"
        if not path.exists():
            raise FileNotFoundError(
                f"{path} missing - run `python -m src.generate_data` first")
        frame = _prepare(table, pd.read_csv(path))
        rows = insert_dataframe(frame, table, truncate=True)
        if verbose:
            print(f"  [load] {table:<18} {rows:>8,} rows")

    run_sql_file(SQL_DIR / "02_views.sql", verbose=verbose)
    run_sql_file(SQL_DIR / "03_procedures.sql", verbose=verbose)

    if verbose:
        print("  [proc] sp_refresh_readmissions()")
    call_procedure("sp_refresh_readmissions")
    if verbose:
        print("  [proc] sp_refresh_kpi_mart()")
    call_procedure("sp_refresh_kpi_mart")

    counts = table_counts(TABLES + ["mart_kpi_monthly", "mart_department_scorecard"])
    if verbose:
        for table, n in counts.items():
            print(f"  [count] {table:<30} {n:>9,}")
        print(f"  [load] completed in {time.perf_counter() - started:.1f}s")
    return counts


if __name__ == "__main__":
    get_engine()
    load_all()
