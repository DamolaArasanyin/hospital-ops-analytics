"""Generate a deterministic, clinically plausible synthetic dataset.

The generated data mimics two years of operations at a Lagos teaching
hospital: patient registration, emergency-department encounters, inpatient
stays, claims and daily bed census.

Everything is driven by ``numpy.random.default_rng(SETTINGS.seed)`` so the
pipeline is reproducible: same seed -> byte-identical CSVs.

Output: ``data/raw/*.csv`` (one file per warehouse table).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import RAW_DIR, SETTINGS

# --------------------------------------------------------------------------- #
# Reference data
# --------------------------------------------------------------------------- #
# (id, name, service_line, licensed_beds, cost_centre)
DEPARTMENTS = [
    (1, "Emergency Medicine", "Emergency & Acute", 26, "CC1001"),
    (2, "Internal Medicine", "Medical", 74, "CC1002"),
    (3, "Paediatrics", "Medical", 24, "CC1003"),
    (4, "Obstetrics & Gynaecology", "Women's Health", 24, "CC1004"),
    (5, "General Surgery", "Surgical", 20, "CC1005"),
    (6, "Orthopaedics", "Surgical", 14, "CC1006"),
    (7, "Cardiology", "Medical", 13, "CC1007"),
    (8, "Oncology", "Medical", 6, "CC1008"),
    (9, "Nephrology & Dialysis", "Medical", 9, "CC1009"),
    (10, "Intensive Care", "Critical Care", 10, "CC1010"),
    (11, "Psychiatry", "Behavioural", 20, "CC1011"),
    (12, "Short-Stay & Observation", "Emergency & Acute", 11, "CC1012"),
]

# code, description, category, is_chronic, base LOS (days), allowed departments, encounter weight
DIAGNOSES = [
    ("B54", "Malaria, unspecified", "Infectious", 0, 2.3, [1, 2, 3, 12], 9.0),
    ("A01.0", "Typhoid fever", "Infectious", 0, 3.1, [1, 2, 12], 3.0),
    ("A09", "Infectious gastroenteritis", "Infectious", 0, 1.9, [1, 2, 3, 12], 6.0),
    ("A41.9", "Sepsis, unspecified organism", "Infectious", 0, 7.6, [1, 2, 10], 3.2),
    ("A15.0", "Pulmonary tuberculosis", "Infectious", 1, 7.9, [2, 12], 1.6),
    ("B20", "HIV disease, unspecified", "Infectious", 1, 6.4, [2, 12], 1.4),
    ("J18.9", "Pneumonia, unspecified", "Respiratory", 0, 3.8, [1, 2, 3, 10], 5.2),
    ("J45.9", "Asthma, unspecified", "Respiratory", 1, 2.1, [1, 2, 3], 2.4),
    ("I10", "Essential hypertension", "Cardiovascular", 1, 2.6, [2, 7, 12], 3.4),
    ("I50.9", "Heart failure, unspecified", "Cardiovascular", 1, 5.7, [2, 7, 10], 3.0),
    ("I63.9", "Cerebral infarction (stroke)", "Neurological", 1, 7.2, [2, 10], 2.2),
    ("E11.9", "Type 2 diabetes mellitus", "Endocrine", 1, 3.3, [2, 12], 3.6),
    ("E10.9", "Type 1 diabetes mellitus", "Endocrine", 1, 3.5, [2, 3], 1.2),
    ("N18.9", "Chronic kidney disease", "Renal", 1, 5.2, [2, 9], 2.0),
    ("N17.9", "Acute kidney injury", "Renal", 0, 4.6, [2, 9, 10], 1.8),
    ("K35.8", "Acute appendicitis", "Surgical", 0, 3.3, [1, 5], 1.8),
    ("K80.2", "Cholelithiasis", "Surgical", 0, 3.0, [5], 0.9),
    ("S72.0", "Fracture of femoral neck", "Trauma", 0, 9.2, [5, 6], 0.8),
    ("S06.0", "Concussion", "Trauma", 0, 1.8, [1, 6, 12], 1.6),
    ("V89.2", "Road traffic injury", "Trauma", 0, 5.6, [1, 5, 6, 10], 3.0),
    ("O80", "Normal delivery", "Maternal", 0, 2.0, [4], 5.0),
    ("O82", "Caesarean delivery", "Maternal", 0, 3.6, [4], 2.6),
    ("O14.9", "Pre-eclampsia", "Maternal", 0, 4.3, [4, 10], 1.4),
    ("P07.3", "Preterm newborn", "Neonatal", 0, 8.4, [3], 1.0),
    ("C50.9", "Breast cancer", "Oncology", 1, 5.1, [5, 8], 0.8),
    ("C18.9", "Colon cancer", "Oncology", 1, 6.2, [5, 8], 0.6),
    ("F20.9", "Schizophrenia", "Behavioural", 1, 12.5, [11], 0.7),
    ("F32.9", "Major depressive disorder", "Behavioural", 1, 8.3, [11], 0.6),
    ("M54.5", "Low back pain", "Musculoskeletal", 0, 2.5, [6, 12], 1.5),
]

PAYERS = ["NHIS", "Private HMO", "Self-pay", "Corporate", "Donor/NGO"]
PAYER_P = [0.34, 0.30, 0.24, 0.08, 0.04]
PAYER_ALLOWED_RATE = {"NHIS": 0.62, "Private HMO": 0.78, "Self-pay": 0.92,
                      "Corporate": 0.85, "Donor/NGO": 0.97}
PAYER_DENIAL_P = {"NHIS": 0.14, "Private HMO": 0.09, "Self-pay": 0.03,
                  "Corporate": 0.06, "Donor/NGO": 0.02}
PAYER_DAYS_TO_PAY = {"NHIS": 58, "Private HMO": 37, "Self-pay": 4,
                     "Corporate": 29, "Donor/NGO": 21}

REGIONS = ["Ikeja", "Surulere", "Yaba", "Lekki", "Ikorodu", "Alimosho",
           "Apapa", "Eti-Osa", "Oshodi", "Agege", "Mushin", "Badagry"]
REGION_P = [0.11, 0.10, 0.08, 0.12, 0.09, 0.13, 0.05, 0.09, 0.06, 0.06, 0.07, 0.04]

# cost per bed-day (NGN) by department
DEPT_DAY_COST = {1: 95_000, 2: 62_000, 3: 58_000, 4: 78_000, 5: 120_000,
                 6: 105_000, 7: 130_000, 8: 145_000, 9: 135_000, 10: 210_000,
                 11: 45_000, 12: 40_000}
# multiplier applied to the diagnosis base LOS
DEPT_LOS_MULT = {1: 0.75, 2: 1.0, 3: 0.85, 4: 1.0, 5: 1.05, 6: 1.1, 7: 1.15,
                 8: 1.15, 9: 1.05, 10: 2.2, 11: 1.55, 12: 0.45}
# Relative likelihood of a given diagnosis landing in each unit: ICU and
# short-stay are deliberately rare destinations so bed capacity stays plausible.
DEPT_PICK_WEIGHT = {1: 1.0, 2: 1.0, 3: 1.0, 4: 1.0, 5: 1.0, 6: 1.0,
                    7: 1.0, 8: 1.0, 9: 1.0, 10: 0.10, 11: 1.0, 12: 0.55}
DEPT_DEATH_P = {1: 0.035, 2: 0.022, 3: 0.014, 4: 0.006, 5: 0.012, 6: 0.008,
                7: 0.020, 8: 0.045, 9: 0.025, 10: 0.115, 11: 0.002, 12: 0.004}

MONTH_SEASONALITY = np.array([1.00, 0.95, 0.97, 1.02, 1.06, 1.20,
                              1.30, 1.26, 1.14, 1.00, 0.94, 1.04])
HOUR_WEIGHTS = np.array([0.35, 0.22, 0.18, 0.16, 0.18, 0.30, 0.55, 0.85,
                         1.15, 1.45, 1.60, 1.55, 1.35, 1.20, 1.15, 1.20,
                         1.30, 1.35, 1.25, 1.05, 0.85, 0.70, 0.55, 0.45])
ED_HOUR_WEIGHTS = np.array([0.60, 0.45, 0.35, 0.30, 0.30, 0.40, 0.60, 0.85,
                            1.10, 1.35, 1.55, 1.50, 1.30, 1.20, 1.15, 1.25,
                            1.45, 1.60, 1.65, 1.50, 1.25, 1.05, 0.90, 0.75])


def _date_spine(start: str, end: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Daily date spine plus separate sampling weights for planned admissions
    and for emergency arrivals (ED demand peaks early in the week, planned
    surgical work peaks midweek)."""
    days = pd.date_range(start, end, freq="D")
    month_idx = np.asarray(days.month, dtype=int) - 1
    weights = np.asarray(MONTH_SEASONALITY[month_idx], dtype=float)
    # weekends: slightly fewer planned admissions, slightly more ED visits
    weights = np.where(days.weekday >= 5, weights * 0.93, weights)
    # modest year-on-year growth in activity
    years = np.asarray((days - days[0]).days, dtype=float) / 365.25
    weights = np.asarray(weights, dtype=float) * (1.0 + 0.06 * years)

    # ED arrivals: Monday-heavy, tapering into the weekend
    ed_weekday = np.array([1.08, 1.05, 1.02, 1.00, 0.98, 0.92, 0.88])
    ed_weights = np.asarray(
        MONTH_SEASONALITY[np.asarray(days.month, dtype=int) - 1], dtype=float
    ) * (1.0 + 0.06 * years) * ed_weekday[np.asarray(days.weekday, dtype=int)]

    return days.values, weights / weights.sum(), ed_weights / ed_weights.sum()


def _sample_datetimes(rng: np.random.Generator, days: np.ndarray,
                      weights: np.ndarray, n: int,
                      hour_weights: np.ndarray) -> np.ndarray:
    """Sample ``n`` timestamps inside the given day span."""
    picked = rng.choice(days.shape[0], size=n, p=weights)
    day_part = days[picked].astype("datetime64[D]")
    hours = rng.choice(24, size=n, p=hour_weights / hour_weights.sum())
    minutes = rng.integers(0, 60, size=n)
    seconds = rng.integers(0, 60, size=n)
    return (day_part.astype("datetime64[s]")
            + (hours * 3600 + minutes * 60 + seconds).astype("timedelta64[s]"))


def generate() -> dict[str, pd.DataFrame]:
    """Build every table and write the CSVs. Returns the in-memory frames."""
    rng = np.random.default_rng(SETTINGS.seed)
    days, day_weights, ed_day_weights = _date_spine(SETTINGS.start_date, SETTINGS.end_date)
    window_end = pd.Timestamp(SETTINGS.end_date) + pd.Timedelta(hours=23, minutes=59)
    report_start = pd.Timestamp(SETTINGS.report_start_date)
    # Volumes are specified for the *reporting* window; the burn-in period is
    # sampled at the same per-day rate so the window totals match the settings.
    span_days = (pd.Timestamp(SETTINGS.end_date) - pd.Timestamp(SETTINGS.start_date)).days + 1
    report_days = (pd.Timestamp(SETTINGS.end_date) - report_start).days + 1
    volume_scale = span_days / report_days

    # ------------------------------------------------------------------ dims
    dept_df = pd.DataFrame(DEPARTMENTS, columns=[
        "department_id", "department_name", "service_line", "beds", "cost_centre"])
    dx_df = pd.DataFrame(
        [(c, d, cat, ch) for c, d, cat, ch, *_ in DIAGNOSES],
        columns=["diagnosis_code", "description", "category", "is_chronic"])

    n = SETTINGS.n_patients
    # age bands -> (share, min_age, max_age)
    bands = [(0.12, 0, 4), (0.12, 5, 14), (0.16, 15, 24),
             (0.30, 25, 44), (0.18, 45, 64), (0.12, 65, 92)]
    age_band = rng.choice(len(bands), size=n, p=[b[0] for b in bands])
    ages = np.array([rng.integers(bands[b][1], bands[b][2] + 1) for b in age_band])

    patient_df = pd.DataFrame({
        "patient_id": np.arange(1, n + 1, dtype=np.int64),
        "mrn": [f"LUTH-{i:06d}" for i in range(1, n + 1)],
        "birth_date": (pd.Timestamp(SETTINGS.start_date)
                       - pd.to_timedelta(ages * 365 + rng.integers(0, 365, n), unit="D")
                       ).strftime("%Y-%m-%d"),
        "sex": rng.choice(["F", "M", "U"], size=n, p=[0.51, 0.47, 0.02]),
        "region": rng.choice(REGIONS, size=n, p=REGION_P),
        "payer": rng.choice(PAYERS, size=n, p=PAYER_P),
        "registered_date": pd.to_datetime(
            _sample_datetimes(rng, days, day_weights, n,
                              np.ones(24))).normalize().strftime("%Y-%m-%d"),
    })

    # Care-seeking propensity: most patients are seen once, a minority often.
    propensity = rng.gamma(shape=1.6, scale=1.0, size=n) + 0.25
    patient_p = propensity / propensity.sum()
    payer_by_patient = patient_df.set_index("patient_id")["payer"].to_dict()

    # --------------------------------------------------------- ED encounters
    n_ed = int(round(SETTINGS.n_ed_visits * volume_scale))
    ed_patient = rng.choice(patient_df["patient_id"].values, size=n_ed, p=patient_p)
    ed_arrival = _sample_datetimes(rng, days, ed_day_weights, n_ed, ED_HOUR_WEIGHTS)
    triage = rng.choice([1, 2, 3, 4, 5], size=n_ed, p=[0.03, 0.15, 0.45, 0.27, 0.10])
    base_wait = {1: 6, 2: 22, 3: 58, 4: 92, 5: 128}
    hour_congestion = ED_HOUR_WEIGHTS / ED_HOUR_WEIGHTS.mean()
    arrival_hour = pd.to_datetime(ed_arrival).hour.values
    wait = np.array([base_wait[t] for t in triage], dtype=float)
    wait *= rng.lognormal(mean=0.0, sigma=0.45, size=n_ed)
    wait *= 0.65 + 0.5 * hour_congestion[arrival_hour]
    wait = np.clip(wait, 2, 720).round().astype(int)

    admit_p = {1: 0.86, 2: 0.60, 3: 0.27, 4: 0.11, 5: 0.03}
    lwbs_p = {1: 0.0, 2: 0.008, 3: 0.035, 4: 0.075, 5: 0.11}
    discharge_p = {1: 0.10, 2: 0.005, 3: 0.002, 4: 0.0, 5: 0.0}

    ed = pd.DataFrame({
        "ed_visit_id": np.arange(1, n_ed + 1, dtype=np.int64),
        "patient_id": ed_patient,
        "arrival_ts": ed_arrival,
        "triage_level": triage,
        "arrival_mode": rng.choice(["Walk-in", "Ambulance", "Referral"], size=n_ed,
                                   p=[0.78, 0.14, 0.08]),
    })
    roll = rng.random(n_ed)
    outcome = np.where(
        roll < np.array([admit_p[t] for t in triage]), "Admitted",
        np.where(roll < np.array([admit_p[t] + lwbs_p[t] for t in triage]), "LWBS",
                 np.where(roll < np.array([admit_p[t] + lwbs_p[t] + discharge_p[t] for t in triage]),
                          "Died", "Discharged")))
    ed["disposition"] = outcome

    seen_mask = ed["disposition"] != "LWBS"
    first_seen = pd.to_datetime(ed["arrival_ts"]) + pd.to_timedelta(wait, unit="m")
    ed["first_seen_ts"] = np.where(seen_mask, first_seen, pd.NaT)

    stay_minutes = np.where(
        ed["disposition"] == "Admitted", rng.integers(95, 420, n_ed),
        np.where(ed["disposition"] == "LWBS", 0,
                 np.where(ed["disposition"] == "Died", rng.integers(60, 600, n_ed),
                          rng.integers(45, 330, n_ed))))
    departure = first_seen + pd.to_timedelta(stay_minutes, unit="m")
    departure = np.where(ed["disposition"] == "LWBS",
                         pd.to_datetime(ed["arrival_ts"]) + pd.to_timedelta(wait, unit="m"),
                         departure)
    # a handful of encounters are still open at the data cut
    still_open = (pd.to_datetime(departure) > window_end) & (ed["disposition"] == "Admitted")
    ed["departure_ts"] = np.where(still_open, pd.NaT, departure)

    # ---------------------------------------------------------- admissions
    dx_codes = np.array([d[0] for d in DIAGNOSES])
    dx_weights = np.array([d[6] for d in DIAGNOSES], dtype=float)
    dx_weights = dx_weights / dx_weights.sum()
    dx_info = {d[0]: d for d in DIAGNOSES}

    def build_admissions(n_rows: int, admit_ts: np.ndarray, via: np.ndarray,
                         patient_ids: np.ndarray) -> pd.DataFrame:
        code = rng.choice(dx_codes, size=n_rows, p=dx_weights)
        dept = np.array([
            int(rng.choice(dx_info[c][5],
                           p=np.array([DEPT_PICK_WEIGHT[d] for d in dx_info[c][5]])
                             / sum(DEPT_PICK_WEIGHT[d] for d in dx_info[c][5])))
            for c in code])
        base_los = np.array([dx_info[c][4] for c in code], dtype=float)
        los = base_los * np.array([DEPT_LOS_MULT[d] for d in dept], dtype=float)
        los = los * rng.lognormal(mean=0.0, sigma=0.55, size=n_rows)
        los = np.clip(los, 0.4, 95.0)
        drg = np.clip(los / 4.0 * rng.lognormal(0.1, 0.35, n_rows) + 0.25, 0.25, 8.5)
        return pd.DataFrame({
            "patient_id": patient_ids,
            "department_id": dept,
            "diagnosis_code": code,
            "admitted_via": via,
            "admit_ts": admit_ts,
            "los_days": np.round(los, 3),
            "drg_weight": np.round(drg, 4),
        })

    # (a) admissions that originate in the ED
    # Every ED disposition of "Admitted" must carry an admission link, even when
    # the encounter is still open (boarding) at the data cut.
    ed_admitted = ed[ed["disposition"] == "Admitted"].copy()
    ed_admit_ts = (pd.to_datetime(ed_admitted["first_seen_ts"])
                   + pd.to_timedelta(rng.integers(20, 200, len(ed_admitted)), unit="m"))
    # an ED stay that starts near midnight on the last day must not push the
    # admission timestamp outside the analysis window
    ed_admit_ts = np.minimum(ed_admit_ts.values, np.datetime64(window_end))
    ed_adm = build_admissions(
        len(ed_admitted),
        admit_ts=ed_admit_ts,
        via=np.full(len(ed_admitted), "Emergency"),
        patient_ids=ed_admitted["patient_id"].values)
    ed_adm["ed_visit_id"] = ed_admitted["ed_visit_id"].values

    # (b) planned / referred admissions booked through clinics
    n_planned = int(round(SETTINGS.n_planned_admissions * volume_scale))
    planned_ts = _sample_datetimes(rng, days, day_weights, n_planned, HOUR_WEIGHTS)
    planned = build_admissions(
        n_planned, admit_ts=planned_ts,
        via=rng.choice(["Outpatient", "Referral", "Transfer"], size=n_planned,
                       p=[0.62, 0.28, 0.10]),
        patient_ids=rng.choice(patient_df["patient_id"].values, size=n_planned, p=patient_p))
    planned["ed_visit_id"] = np.nan

    adm = pd.concat([ed_adm, planned], ignore_index=True)
    adm = adm.sort_values("admit_ts").reset_index(drop=True)
    adm["admission_id"] = np.arange(1, len(adm) + 1, dtype=np.int64)

    discharge = (pd.to_datetime(adm["admit_ts"])
                 + pd.to_timedelta(adm["los_days"] * 24, unit="h"))
    open_flag = (pd.to_datetime(discharge) > window_end) & (rng.random(len(adm)) < 0.85)
    adm["discharge_ts"] = np.where(open_flag, pd.NaT, discharge)

    death_p = np.array([DEPT_DEATH_P[d] for d in adm["department_id"]])
    death_p = death_p * (1 + 0.5 * (adm["drg_weight"].values > 2.0))
    death = (~open_flag) & (rng.random(len(adm)) < np.clip(death_p, 0, 0.6))
    other_roll = rng.random(len(adm))
    adm["discharge_disposition"] = np.where(
        open_flag, None,
        np.where(death, "Died",
                 np.where(other_roll < 0.04, "Transfer",
                          np.where(other_roll < 0.07, "AMA",
                                   np.where(other_roll < 0.12, "Rehab", "Home")))))
    adm["readmission_30d"] = 0

    # link admitted ED encounters back to their stay
    link = adm.loc[adm["ed_visit_id"].notna(), ["ed_visit_id", "admission_id"]]
    ed = ed.merge(link, on="ed_visit_id", how="left")
    ed.loc[ed["disposition"] != "Admitted", "admission_id"] = np.nan

    # ------------------------------------------------------------- billing
    adm_in_window = adm[pd.to_datetime(adm["admit_ts"]) >= report_start].copy()
    bill = adm_in_window.loc[adm_in_window["discharge_ts"].notna()].copy()
    los = bill["los_days"].values
    day_cost = np.array([DEPT_DAY_COST[d] for d in bill["department_id"]], dtype=float)
    category = np.array([dx_info[c][2] for c in bill["diagnosis_code"]])
    procedure = np.select(
        [category == "Surgical", category == "Oncology", category == "Maternal",
         category == "Trauma"],
        [420_000, 560_000, 260_000, 180_000], default=75_000)
    cost = procedure + day_cost * np.maximum(los, 0.5)
    billed = cost * rng.lognormal(mean=0.62, sigma=0.18, size=len(bill))
    payer = np.array([payer_by_patient[p] for p in bill["patient_id"].values])
    allowed = billed * np.array([PAYER_ALLOWED_RATE[p] for p in payer])
    denied = rng.random(len(bill)) < np.array([PAYER_DENIAL_P[p] for p in payer])
    realisation = np.where(denied, 0.0, rng.uniform(0.88, 1.0, len(bill)))
    paid = allowed * realisation

    submitted = (pd.to_datetime(bill["discharge_ts"]).dt.normalize()
                 + pd.to_timedelta(rng.integers(0, 6, len(bill)), unit="D"))
    lag = np.array([PAYER_DAYS_TO_PAY[p] for p in payer]) * rng.lognormal(0, 0.3, len(bill))
    lag = np.clip(lag, 1, 240).round().astype(int)
    paid_date = submitted + pd.to_timedelta(lag, unit="D")
    not_yet_paid = pd.to_datetime(paid_date) > window_end
    paid = np.where(not_yet_paid, 0.0, paid)

    billing = pd.DataFrame({
        "claim_id": np.arange(1, len(bill) + 1, dtype=np.int64),
        "admission_id": bill["admission_id"].values,
        "payer": payer,
        "billed_amount": np.round(billed, 2),
        "allowed_amount": np.round(allowed, 2),
        "paid_amount": np.round(paid, 2),
        "cost_amount": np.round(cost, 2),
        "denied": denied.astype(int),
        "submitted_date": pd.to_datetime(submitted).dt.strftime("%Y-%m-%d"),
        "paid_date": np.where(not_yet_paid, None,
                              pd.to_datetime(paid_date).dt.strftime("%Y-%m-%d")),
    })

    # -------------------------------------------------------------- census
    # Occupancy is a midnight census: a patient occupies a bed on every night
    # between admission and discharge (discharge day excluded), which keeps
    # bed-days consistent with length of stay.
    occ = adm.copy()  # burn-in stays included on purpose
    occ["start"] = pd.to_datetime(occ["admit_ts"]).dt.normalize()
    end = pd.to_datetime(occ["discharge_ts"]).fillna(window_end).dt.normalize()
    open_stays = occ["discharge_ts"].isna()
    end = end.where(~open_stays, window_end.normalize() + pd.Timedelta(days=1))
    occ["end"] = end
    occ = occ[occ["end"] > occ["start"]]
    reaches = np.maximum((occ["end"] - occ["start"]).dt.days.values, 1)
    dept_ids = occ["department_id"].values
    starts = occ["start"].values

    day_ids = np.repeat(starts, reaches)
    dept_rep = np.repeat(dept_ids, reaches)
    offsets = np.concatenate([np.arange(r) for r in reaches]).astype("timedelta64[D]")
    census_dates = day_ids + offsets

    occupied = (pd.DataFrame({"census_date": census_dates, "department_id": dept_rep})
                .groupby(["census_date", "department_id"]).size()
                .rename("beds_occupied").reset_index())

    spine_days = days[days >= np.datetime64(report_start.date())]
    spine = pd.MultiIndex.from_product(
        [spine_days.astype("datetime64[D]"), dept_df["department_id"].values],
        names=["census_date", "department_id"]).to_frame(index=False)
    census = spine.merge(occupied, on=["census_date", "department_id"], how="left")
    census["beds_occupied"] = census["beds_occupied"].fillna(0).astype(int)
    census["beds_occupied"] = census["beds_occupied"].clip(lower=0)

    beds = dept_df.set_index("department_id")["beds"]
    licensed = census["department_id"].map(beds).astype(int)
    weekday = pd.to_datetime(census["census_date"]).dt.weekday
    staffed = np.where(weekday >= 5, np.floor(licensed * 0.93), licensed)
    staffed = staffed + rng.integers(-1, 2, len(census))
    census["beds_staffed"] = np.maximum(np.maximum(staffed, census["beds_occupied"]), 1)
    census["nurses_on_shift"] = (np.ceil(census["beds_occupied"] / 4)
                                 + rng.integers(1, 3, len(census))).astype(int)

    adm_by_day = (adm.assign(d=pd.to_datetime(adm["admit_ts"]).dt.normalize())
                  .groupby(["d", "department_id"]).size().rename("admissions_count"))
    dis_by_day = (adm.dropna(subset=["discharge_ts"])
                  .assign(d=pd.to_datetime(adm["discharge_ts"]).dt.normalize())
                  .groupby(["d", "department_id"]).size().rename("discharges_count"))
    census = (census
              .merge(adm_by_day.rename_axis(["census_date", "department_id"]).reset_index(),
                     on=["census_date", "department_id"], how="left")
              .merge(dis_by_day.rename_axis(["census_date", "department_id"]).reset_index(),
                     on=["census_date", "department_id"], how="left"))
    census[["admissions_count", "discharges_count"]] = (
        census[["admissions_count", "discharges_count"]].fillna(0).astype(int))

    # ------------------------------------------------------------- persist
    admission_out = adm_in_window[["admission_id", "patient_id", "department_id", "diagnosis_code",
                         "admitted_via", "admit_ts", "discharge_ts",
                         "discharge_disposition", "drg_weight", "readmission_30d"]].copy()
    admission_out["admit_ts"] = pd.to_datetime(admission_out["admit_ts"]).dt.strftime("%Y-%m-%d %H:%M:%S")
    admission_out["discharge_ts"] = (pd.to_datetime(admission_out["discharge_ts"])
                                     .dt.strftime("%Y-%m-%d %H:%M:%S"))

    ed_in_window = ed[pd.to_datetime(ed["arrival_ts"]) >= report_start]
    ed_out = ed_in_window[["ed_visit_id", "patient_id", "arrival_ts", "triage_level", "arrival_mode",
                 "first_seen_ts", "departure_ts", "disposition", "admission_id"]].copy()
    for col in ("arrival_ts", "first_seen_ts", "departure_ts"):
        ed_out[col] = pd.to_datetime(ed_out[col]).dt.strftime("%Y-%m-%d %H:%M:%S")

    census_out = census.copy()
    census_out["census_date"] = pd.to_datetime(census_out["census_date"]).dt.strftime("%Y-%m-%d")

    frames = {
        "dim_patient": patient_df,
        "dim_department": dept_df,
        "dim_diagnosis": dx_df,
        "fact_admission": admission_out,
        "fact_ed_visit": ed_out,
        "fact_billing": billing,
        "fact_census": census_out,
    }
    for name, frame in frames.items():
        frame.to_csv(RAW_DIR / f"{name}.csv", index=False)

    summary = {name: len(frame) for name, frame in frames.items()}
    summary["census_days"] = len(spine_days)
    return summary


if __name__ == "__main__":
    for table, rows in generate().items():
        print(f"  {table:<18} {rows:>8,} rows")
