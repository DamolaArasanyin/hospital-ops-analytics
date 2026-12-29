"""Central configuration.

All values can be overridden with environment variables or a local ``.env``
file (see ``.env.example``). Defaults point at a MySQL 8 / MariaDB instance
running on localhost with the demo credentials created by
``scripts/bootstrap_db.sh``.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
except ModuleNotFoundError:  # pragma: no cover - optional dependency
    pass


ROOT = Path(__file__).resolve().parents[1]
SQL_DIR = ROOT / "sql"
ANALYSIS_DIR = SQL_DIR / "analysis"
RAW_DIR = ROOT / "data" / "raw"
REPORT_DIR = ROOT / "reports"
FIG_DIR = REPORT_DIR / "figures"
RESULT_DIR = REPORT_DIR / "sql_results"


@dataclass(frozen=True)
class Settings:
    """Database + pipeline settings."""

    host: str = os.getenv("MYSQL_HOST", "127.0.0.1")
    port: int = int(os.getenv("MYSQL_PORT", "3306"))
    user: str = os.getenv("MYSQL_USER", "analyst")
    password: str = os.getenv("MYSQL_PASSWORD", "analyst_pw")
    database: str = os.getenv("MYSQL_DATABASE", "hospital_ops")

    seed: int = int(os.getenv("PIPELINE_SEED", "42"))
    n_patients: int = int(os.getenv("N_PATIENTS", "12000"))
    n_ed_visits: int = int(os.getenv("N_ED_VISITS", "34000"))
    n_planned_admissions: int = int(os.getenv("N_PLANNED_ADMISSIONS", "22000"))
    # ``start_date`` is where *generation* begins: it includes a 90-day burn-in
    # so the reporting window opens with patients already in beds. Everything
    # before ``report_start_date`` is used only to seed the census.
    start_date: str = os.getenv("START_DATE", "2024-09-02")
    report_start_date: str = os.getenv("REPORT_START_DATE", "2024-12-01")
    end_date: str = os.getenv("END_DATE", "2026-11-30")

    @property
    def url(self) -> str:
        """SQLAlchemy URL (PyMySQL driver)."""
        return (
            f"mysql+pymysql://{self.user}:{self.password}"
            f"@{self.host}:{self.port}/{self.database}?charset=utf8mb4"
        )

    @property
    def server_url(self) -> str:
        """Same as :attr:`url` but without a database (used to CREATE DATABASE)."""
        return (
            f"mysql+pymysql://{self.user}:{self.password}"
            f"@{self.host}:{self.port}/?charset=utf8mb4"
        )


SETTINGS = Settings()

for _directory in (RAW_DIR, REPORT_DIR, FIG_DIR, RESULT_DIR):
    _directory.mkdir(parents=True, exist_ok=True)
