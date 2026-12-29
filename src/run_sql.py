"""Execute every analysis query in ``sql/analysis`` and persist the results.

Each ``.sql`` file is one analytical question. The runner takes the final
result set, writes it to ``reports/sql_results/<name>.csv`` and prints a short
preview so the run is auditable from the console.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd

from .config import ANALYSIS_DIR, RESULT_DIR
from .db import get_engine, split_sql_script


def run_query_file(path: Path) -> pd.DataFrame:
    """Run all statements in a file, return the last result set as a DataFrame."""
    statements = split_sql_script(path.read_text(encoding="utf-8"))
    if not statements:
        return pd.DataFrame()

    raw = get_engine().raw_connection()
    try:
        cursor = raw.cursor()
        result = pd.DataFrame()
        for statement in statements:
            cursor.execute(statement)
            if cursor.description:
                columns = [d[0] for d in cursor.description]
                result = pd.DataFrame(cursor.fetchall(), columns=columns)
        cursor.close()
        return result
    finally:
        raw.close()


def run_all(verbose: bool = True, preview_rows: int = 3) -> dict[str, int]:
    """Run every analysis query, saving CSVs. Returns {query_name: row_count}."""
    files = sorted(ANALYSIS_DIR.glob("*.sql"))
    if not files:
        raise FileNotFoundError(f"No .sql files found in {ANALYSIS_DIR}")

    summary: dict[str, int] = {}
    manifest = []
    for path in files:
        started = time.perf_counter()
        frame = run_query_file(path)
        elapsed = time.perf_counter() - started
        out = RESULT_DIR / f"{path.stem}.csv"
        frame.to_csv(out, index=False)
        summary[path.stem] = len(frame)
        manifest.append({"query": path.stem, "rows": len(frame),
                         "columns": list(frame.columns), "seconds": round(elapsed, 3)})

        if verbose:
            print(f"  [query] {path.stem:<28} {len(frame):>6,} rows  {elapsed:5.2f}s")
            if not frame.empty:
                with pd.option_context("display.max_columns", 6, "display.width", 150):
                    print(frame.head(preview_rows).to_string(index=False))
                print()

    (RESULT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return summary


if __name__ == "__main__":
    run_all()
