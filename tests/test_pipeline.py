"""Warehouse invariants and KPI sanity checks.

Run against a live, loaded warehouse:  pytest -q
"""
from __future__ import annotations

import pytest

from src.db import read_df, scalar

TABLES = [
    "dim_patient", "dim_department", "dim_diagnosis",
    "fact_admission", "fact_ed_visit", "fact_billing", "fact_census",
    "mart_kpi_monthly", "mart_department_scorecard",
]


@pytest.mark.parametrize("table", TABLES)
def test_table_is_populated(table):
    assert scalar(f"SELECT COUNT(*) FROM {table}") > 0


def test_dimension_cardinality():
    assert scalar("SELECT COUNT(*) FROM dim_department") == 12
    assert scalar("SELECT COUNT(*) FROM dim_department WHERE beds <= 0") == 0


def test_no_orphan_admissions():
    orphans = scalar("""
        SELECT COUNT(*) FROM fact_admission a
        LEFT JOIN dim_patient p ON p.patient_id = a.patient_id
        WHERE p.patient_id IS NULL
    """)
    assert orphans == 0


def test_discharge_after_admission():
    assert scalar("""
        SELECT COUNT(*) FROM fact_admission
        WHERE discharge_ts IS NOT NULL AND discharge_ts <= admit_ts
    """) == 0


def test_length_of_stay_is_consistent():
    """The generated column must agree with discharge - admission.

    LOS is DECIMAL(7,2), so the tolerance is half of the last stored digit.
    """
    worst = scalar("""
        SELECT MAX(ABS(length_of_stay_days
                       - TIMESTAMPDIFF(MINUTE, admit_ts, discharge_ts) / 1440.0))
        FROM fact_admission WHERE discharge_ts IS NOT NULL
    """)
    assert float(worst or 0) <= 0.005
    assert scalar("SELECT COUNT(*) FROM fact_admission WHERE length_of_stay_days < 0") == 0


def test_readmission_flag_domain():
    """0/1 for observable stays, NULL where the 30-day look-back is incomplete."""
    bad = scalar("""
        SELECT COUNT(*) FROM fact_admission
        WHERE readmission_30d IS NOT NULL AND readmission_30d NOT IN (0, 1)
    """)
    assert bad == 0
    assert scalar("SELECT COUNT(*) FROM fact_admission WHERE readmission_30d IS NULL") > 0


def test_readmission_rate_is_plausible():
    rate = scalar("SELECT 100 * AVG(readmission_30d) FROM fact_admission")
    assert 3 <= float(rate) <= 30


def test_every_admitted_ed_visit_links_to_a_stay():
    assert scalar("""
        SELECT COUNT(*) FROM fact_ed_visit
        WHERE disposition = 'Admitted' AND admission_id IS NULL
    """) == 0


def test_ed_wait_minutes_generated_column():
    assert scalar("""
        SELECT COUNT(*) FROM fact_ed_visit
        WHERE first_seen_ts IS NOT NULL
          AND wait_minutes <> TIMESTAMPDIFF(MINUTE, arrival_ts, first_seen_ts)
    """) == 0


def test_census_never_exceeds_staffed_beds():
    assert scalar("SELECT COUNT(*) FROM fact_census WHERE beds_occupied > beds_staffed") == 0


def test_occupancy_rate_bounds():
    lo, hi = read_df("SELECT MIN(occupancy_rate) lo, MAX(occupancy_rate) hi FROM fact_census").iloc[0]
    assert 0 <= lo <= 1 and 0 <= hi <= 1
    hospital = scalar("SELECT 100 * SUM(beds_occupied) / SUM(beds_staffed) FROM fact_census")
    assert 40 <= float(hospital) <= 95


def test_claims_never_pay_above_allowed():
    assert scalar("SELECT COUNT(*) FROM fact_billing WHERE paid_amount > allowed_amount + 0.01") == 0


def test_mart_reconciles_with_facts():
    assert scalar("SELECT COUNT(*) FROM mart_kpi_monthly") == scalar(
        "SELECT COUNT(DISTINCT DATE_FORMAT(admit_ts, '%Y-%m')) FROM fact_admission")


def test_mart_admissions_match_fact():
    assert scalar("SELECT SUM(admissions) FROM mart_kpi_monthly") == scalar(
        "SELECT COUNT(*) FROM fact_admission")


def test_kpi_collection_rate_bounds():
    rate = scalar("""
        SELECT 100 * SUM(paid_amount) / SUM(billed_amount) FROM fact_billing
    """)
    assert 0 < float(rate) <= 100


def test_alos_within_clinical_bounds():
    alos = scalar("SELECT AVG(length_of_stay_days) FROM fact_admission")
    assert 1 <= float(alos) <= 15


def test_stored_procedure_refreshes_mart():
    from src.db import call_procedure

    call_procedure("sp_refresh_kpi_mart")
    assert scalar("SELECT COUNT(*) FROM mart_kpi_monthly") > 0


def test_stored_procedure_rejects_bad_month():
    from src.db import call_procedure

    with pytest.raises(Exception):
        call_procedure("sp_department_scorecard", ("2026-13",))


def test_no_future_dated_admissions():
    assert scalar("SELECT COUNT(*) FROM fact_admission WHERE admit_ts > NOW()") == 0
