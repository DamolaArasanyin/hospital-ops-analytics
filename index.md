# Hospital operations analytics

Two years of hospital operations data (Lagos teaching-hospital model), analysed in a MySQL
star schema and reported at two levels: a plain-English brief for anyone, and the full
analyst report with charts, tables and the SQL behind every number.

## Start here

* **[Read the 3-minute plain-English brief →](reports/PLAIN_ENGLISH_BRIEF.md)**
  Six findings, the numbers at a glance, four charts, a glossary. No data background needed.

* **[Open the full report →](reports/hospital_ops_report.html)**
  All eight charts, the KPI detail, monthly trends, readmission risk, bed-day consumption,
  ED congestion, payer economics and the data-quality gate.

## What the data says, in one paragraph

The hospital ran at 78% bed occupancy on average and pushed past the 85% danger mark in five
of twenty-four months. Admissions grew 12% year on year while the average stay stayed flat at
about 4.5 days — so the pressure is volume, not longer stays. A handful of conditions
(sepsis, heart failure, stroke) hold a third of all bed-nights. About 1 in 7 discharged
patients is back within 30 days. Casualty peaks at 18:00 with a 91-minute wait, and 1 in 9 of
the lowest-urgency patients leaves unseen. Financially, only ₦64 of every ₦100 billed is
collected; NHIS pays ₦46 of every ₦100 after about 60 days.

## Under the hood

| Layer | What it is |
|---|---|
| Warehouse | MySQL 8 star schema — 3 dimensions, 4 fact tables, 2 refreshable marts, stored procedures, generated columns |
| Analysis | 9 SQL files in `sql/analysis/` — window functions, recursive CTEs, cohort retention, data-quality assertions |
| Code | `src/` — deterministic data generator, loader, query runner, pandas EDA, report builder |
| Quality | 11 automated data-quality checks + 27 pytest assertions, both enforced in CI on MySQL 8 |
| Reproduce | `make all` (or `python -m src.pipeline`) — regenerate everything from a clean clone |

Built with MySQL 8 / MariaDB, Python (pandas, SQLAlchemy, matplotlib). Synthetic data
throughout — no real patient information.
