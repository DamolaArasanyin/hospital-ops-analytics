"""End-to-end pipeline runner.

    python -m src.pipeline            # generate -> load -> analyse -> report
    python -m src.pipeline --skip-generate

Stages are idempotent: re-running rebuilds the warehouse and report from
scratch, which is what makes the whole thing reproducible from a fresh clone.
"""
from __future__ import annotations

import argparse
import sys
import time

from . import build_report, eda, generate_data, load_data, run_sql


def stage(name: str, fn, *args, **kwargs):
    print(f"\n=== {name} " + "=" * (60 - len(name)))
    started = time.perf_counter()
    result = fn(*args, **kwargs)
    print(f"--- {name} done in {time.perf_counter() - started:.1f}s")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Hospital operations analytics pipeline")
    parser.add_argument("--skip-generate", action="store_true",
                        help="reuse the existing CSVs in data/raw")
    parser.add_argument("--skip-load", action="store_true",
                        help="reuse the existing warehouse contents")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    if not args.skip_generate:
        stage("1/5 generate synthetic data", generate_data.generate)

    if not args.skip_load:
        stage("2/5 load MySQL warehouse", load_data.load_all)

    stage("3/5 run SQL analysis", run_sql.run_all, verbose=not args.quiet)
    stage("4/5 pandas EDA + charts", eda.run_all, verbose=not args.quiet)
    path = stage("5/5 build HTML report", build_report.build)

    print(f"\nReport: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
