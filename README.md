# Hospital Operations Analytics — MySQL warehouse + Python pipeline

> **Not a data person?** Read **[`reports/PLAIN_ENGLISH_BRIEF.md`](reports/PLAIN_ENGLISH_BRIEF.md)**
> first — a 3-minute, jargon-free brief with the six findings, the numbers at a glance and
> the charts. Every term is explained in a glossary at the end.

An end-to-end data analysis project on **two years of hospital operations data** (Lagos
teaching-hospital model): a MySQL star-schema warehouse, nine analytical SQL queries
(window functions, CTEs, stored procedures, generated columns), a pandas EDA layer, a
data-quality gate, and a single-command reproducible HTML report.

### Which file should I open?

| You want… | Open this |
|---|---|
| The plain-English summary (3 min, no jargon) | [`reports/PLAIN_ENGLISH_BRIEF.md`](reports/PLAIN_ENGLISH_BRIEF.md) |
| The full report with all 8 charts and 8 tables | `reports/hospital_ops_report.html` — **download it and open in a browser**, or serve the repo with GitHub Pages. GitHub displays `.html` files as *source code*, so the page will look like markup if you click it on github.com |
| Raw query output | `reports/sql_results/*.csv` (regenerate with `make sql`) |
| The SQL itself | `sql/` — schema, views, procedures, then `sql/analysis/01…09` |

```
generate synthetic data  →  load MySQL star schema  →  SQL analysis  →  pandas EDA + charts  →  HTML report
     (deterministic)          (7 tables, 2 marts)       (9 questions)      (8 figures)         (self-contained)
```

Everything runs with one command:

```bash
make all          # or: python -m src.pipeline
```

---

## Headline results (24-month window, 2024-12 → 2026-11)

| KPI | Value | KPI | Value |
|---|---|---|---|
| Inpatient admissions | **31,540** | ED encounters | **34,383** |
| Unique inpatients | 9,965 | Mean ED wait | **91 min** |
| ALOS | **4.47 days** | LWBS rate (last 90d) | 5.1% |
| Case-mix index | 1.55 | Bed occupancy (bed-weighted) | **78.5%** |
| 30-day readmission | **14.6%** | Inpatient mortality | 2.22% |
| Billed | NGN 30.24bn | Collected | NGN 19.4bn (**64.1%**) |
| YoY admission growth | **+11.6%** | Denial rate | 8.5% |

**What the analysis found**

* **Growth is volume-driven, not stay-length-driven.** The last 12 months carried 16,004
  admissions against 14,339 the year before (+11.6%), yet the 3-month average ALOS never left
  the 4.39–4.58 day band all window. Capacity pressure comes from more stays, not longer ones —
  and bed occupancy (78.5% average) crossed the 85% elective-cancellation trigger in five
  months, peaking at 91.7% in Aug 2026.
* **A short list of diagnoses owns the beds.** Sepsis alone consumes 8.1% of all inpatient
  bed-days at 8.2 days/stay, ahead of heart failure and stroke; the top five diagnoses carry
  34% of all bed-days, which is where a case-management pathway pays for itself.
* **ED congestion is a staffing-shape problem, not a demand problem.** The 18:00 hour is the
  busiest of the day (2,445 arrivals over two years) and carries a 91-minute mean wait; LWBS
  falls monotonically with acuity (0.8% at triage 2 → 10.7% at triage 5), so the queue is
  hurting exactly the patients who can safely leave.
* **Revenue cycle is the biggest cash lever.** Only 64.1% of billed value is collected. NHIS —
  a quarter of revenue — realises 46.1% of billed value with a 14.0% denial rate and a 60-day
  payment lag, versus self-pay at 83.4% within 4 days.
* All 11 automated data-quality checks pass before the report is published.

Full narrative, charts and tables: **`reports/hospital_ops_report.html`**.

---

## Data model

Star schema, 3 conformed dimensions and 4 fact tables at different grains. Derived measures
are **STORED generated columns**, so LOS, ED wait time and occupancy have exactly one
definition in the warehouse and cannot drift between queries.

```
dim_patient ─┐                    ┌─ fact_admission ── fact_billing
dim_department ─┼─ fact_admission │        │
dim_diagnosis ─┘                  │        └─ fact_ed_visit (admission_id)
                                  └─ fact_census (department × day)
```

| Table | Grain | Notes |
|---|---|---|
| `dim_patient` | 1 row / patient | MRN, birth date, sex, Lagos district, payer |
| `dim_department` | 1 row / unit | 12 units, licensed beds, service line, cost centre |
| `dim_diagnosis` | 1 row / ICD-10 code | 29 codes, category, chronic flag |
| `fact_admission` | 1 row / inpatient stay | `length_of_stay_days` + `readmission_30d` (nullable = censored) |
| `fact_ed_visit` | 1 row / ED encounter | `wait_minutes`, `visit_minutes` generated |
| `fact_billing` | 1 row / claim | billed / allowed / paid / cost, `days_to_payment` generated |
| `fact_census` | 1 row / dept / day | midnight census, staffed beds, `occupancy_rate` generated |
| `mart_kpi_monthly` | 1 row / month | refreshed by `sp_refresh_kpi_mart()` |
| `mart_department_scorecard` | 1 row / dept / month | refreshed by the same procedure |

Indexes are built for the access paths the analysis actually uses (time-range scans,
`department × time`, `patient × time`, readmission filter).

### SQL techniques on show

* **Stored procedures** — `sp_refresh_readmissions()` derives the 30-day readmission flag
  from encounter history with self-join logic and explicit left-censoring; `sp_refresh_kpi_mart()`
  rebuilds both marts in one transaction; `sp_department_scorecard('2026-06')` is a
  parameterised, input-validating (`SIGNAL SQLSTATE`) reporting entry point.
* **Window functions** — `LAG` for month-over-month, `RANK`, `PERCENT_RANK`, `NTILE`,
  running totals, 3-row moving-average frames, cumulative Pareto revenue share.
* **CTEs, including `WITH RECURSIVE`** — a gap-free month spine in
  `08_department_scorecard.sql` (kept out of a view because MariaDB forbids `WITH` in views).
* **Cohort retention** — first-touch cohort CTE + `TIMESTAMPDIFF` month offsets.
* **Data quality as SQL** — `09_data_quality.sql` returns one tidy pass/fail row per assertion.

---

## Quick start

### Option A — Docker MySQL 8 (recommended)

```bash
cp .env.example .env
docker compose up -d --wait          # MySQL 8.0 on localhost:3306, schema owner auto-created
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m src.pipeline               # generates data, builds warehouse, report
```

### Option B — your own MySQL 8 / MariaDB instance

```bash
cp .env.example .env                 # point MYSQL_* at your server
mysql -u root -p -e "CREATE DATABASE IF NOT EXISTS hospital_ops; \
  CREATE USER IF NOT EXISTS 'analyst'@'%' IDENTIFIED BY 'analyst_pw'; \
  GRANT ALL ON hospital_ops.* TO 'analyst'@'%';"
python -m src.pipeline
```

### Option C — no MySQL server available (rootless MariaDB)

`scripts/bootstrap_db.sh --rootless` downloads a MariaDB binary tarball, initialises a
datadir under `.dbstack/` and starts it on 127.0.0.1:3306 — no root, no Docker, no system
packages. This is how the pipeline was validated for this repository.

### Make targets

| Command | What it does |
|---|---|
| `make install` | `pip install -r requirements.txt` |
| `make db-up` / `make db-down` | start / stop the MySQL container |
| `make generate` | rebuild `data/raw/*.csv` (deterministic, seed 42) |
| `make load` | create schema, load CSVs, rebuild views, procedures and marts |
| `make sql` | run the 9 analysis queries → `reports/sql_results/*.csv` |
| `make eda` | charts → `reports/figures/*.png` + `reports/findings.json` |
| `make report` | build `reports/hospital_ops_report.html` |
| `make all` | the whole pipeline |
| `make test` | pytest suite against the live warehouse |
| `make clean` | remove generated artefacts (keeps the warehouse) |

---

## Repository layout

```
.
├── sql/
│   ├── 00_schema.sql              # DDL: dims, facts, indexes, constraints, generated cols
│   ├── 02_views.sql               # semantic layer: enriched views + KPI/payer/ED views
│   ├── 03_procedures.sql          # mart tables + 3 stored procedures
│   └── analysis/
│       ├── 01_kpi_overview.sql            # headline KPIs
│       ├── 02_trends_monthly.sql          # MoM, moving averages, outlier months
│       ├── 03_readmissions.sql            # risk by department & diagnosis vs benchmark
│       ├── 04_los_analysis.sql            # bed-day consumption, ALOS percentiles
│       ├── 05_ed_congestion.sql           # hourly demand bands, LWBS, cumulative load
│       ├── 06_payer_revenue.sql           # payer Pareto, realisation, denial, AR days
│       ├── 07_cohort_retention.sql        # first-visit cohorts, retention matrix
│       ├── 08_department_scorecard.sql    # recursive month spine + multi-window ranking
│       └── 09_data_quality.sql            # 11 automated pass/fail assertions
├── src/
│   ├── config.py          # env-driven settings
│   ├── db.py              # engine, safe .sql splitter (DELIMITER aware), bulk loader
│   ├── generate_data.py   # deterministic synthetic hospital data
│   ├── load_data.py       # schema + idempotent load + mart refresh
│   ├── run_sql.py         # runs analysis queries, persists CSVs
│   ├── eda.py             # pandas KPIs, 8 charts, narrative findings
│   ├── build_report.py    # self-contained HTML report (inline CSS + base64 images)
│   └── pipeline.py        # orchestrator (5 stages)
├── tests/test_pipeline.py # warehouse invariants and KPI sanity
├── scripts/               # db bootstrap, GitHub push helper
├── .github/workflows/ci.yml  # MySQL 8 service container + full pipeline + pytest
├── reports/               # generated: report.html, figures/, sql_results/, findings.json
└── data/raw/              # generated CSVs (git-ignored)
```

---

## Data honesty / methodology notes

A serious analysis has to be explicit about where its numbers can mislead. This project
handles four issues in the warehouse itself rather than sweeping them under the rug:

1. **Left censoring (readmissions).** Stays in the first 30 days of the window cannot be
   judged — a prior discharge might exist off-window. Those flags are stored as `NULL`,
   never `0`, so every `AVG()` skips them instead of understating the rate. The first month
   of the KPI view reports the rate as `NULL` for the same reason.
2. **Right censoring (length of stay).** Stays still open at the data cut are excluded from
   ALOS, which biases the final month low. `mart_kpi_monthly.incomplete_month` flags it; the
   trend chart shades it and plots a 3-month average instead of a misleading single dip.
3. **Cold start (occupancy).** Generation includes a 90-day burn-in (`START_DATE=2024-09-02`
   vs `REPORT_START_DATE=2024-12-01`), so day 1 of the reporting window opens with patients
   already in beds instead of ramping from zero.
4. **Midnight census.** A patient occupies a bed on every night between admission and
   discharge (discharge day excluded), keeping bed-days consistent with LOS.

Data-quality gate: `09_data_quality.sql` asserts FK orphans, `discharge > admit`, negative
LOS, ED admit without an admission link, over-capacity census rows, claims paying above
allowed, future-dated admissions and mart/fact month reconciliation. Reporting only ships
when all checks pass.

The dataset is **synthetic** (deterministic, `PIPELINE_SEED=42`) — no real PHI. Volumes,
seasonality (rainy-season malaria peaks), payer mix (NHIS/HMO/self-pay), 18:00 ED surge,
readmission and denial rates are all modelled on published patterns for Nigerian tertiary
hospitals, but they are simulated, not observed.

## MySQL vs MariaDB

Code is written for **MySQL 8.0+** and validated on **MariaDB 11.4** (wire-compatible).
Both are exercised in CI. Deliberately avoided: `QUALIFY`, `PIVOT`, `PERCENTILE_CONT` and
CTEs inside view definitions (MariaDB limitation) — the same scripts run unmodified on both.

## Tests

```bash
pytest -q
```

Covers: schema presence, non-empty tables, LOS/occupancy/amount invariants, readmission flag
domain (`0/1/NULL`), ED↔admission linkage, mart-to-fact month reconciliation, and KPI sanity
(collection rate within 0–100, ALOS within plausible clinical bounds).

## Pushing this repo to GitHub

```bash
# with the GitHub CLI (creates the repo and pushes in one go)
gh repo create hospital-ops-analytics --private --source=. --remote=origin --push

# or with a personal access token
GITHUB_TOKEN=ghp_xxx ./scripts/push_to_github.sh hospital-ops-analytics
```

## Licence

MIT — see `LICENSE`.
