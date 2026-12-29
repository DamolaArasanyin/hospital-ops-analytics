-- ============================================================================
--  02_views.sql  |  Reusable semantic layer (views + refreshable marts)
-- ----------------------------------------------------------------------------
--  Views keep business logic in ONE place so the SQL analysis, the Python EDA
--  and the report all compute the same numbers.
-- ============================================================================

DROP VIEW IF EXISTS vw_admission_facts;
DROP VIEW IF EXISTS vw_ed_visits;
DROP VIEW IF EXISTS vw_kpi_monthly_base;
DROP VIEW IF EXISTS vw_payer_mix;
DROP VIEW IF EXISTS vw_ed_daily;

-- ---------------------------------------------------------------------------
-- Enriched inpatient stays: age at admission, age bands, LOS buckets.
-- ---------------------------------------------------------------------------
CREATE VIEW vw_admission_facts AS
SELECT
    a.admission_id,
    a.patient_id,
    p.mrn,
    p.sex,
    p.payer,
    p.region,
    TIMESTAMPDIFF(YEAR, p.birth_date, a.admit_ts) AS age_at_admission,
    CASE
        WHEN TIMESTAMPDIFF(YEAR, p.birth_date, a.admit_ts) < 5   THEN '0-4'
        WHEN TIMESTAMPDIFF(YEAR, p.birth_date, a.admit_ts) < 15  THEN '5-14'
        WHEN TIMESTAMPDIFF(YEAR, p.birth_date, a.admit_ts) < 25  THEN '15-24'
        WHEN TIMESTAMPDIFF(YEAR, p.birth_date, a.admit_ts) < 45  THEN '25-44'
        WHEN TIMESTAMPDIFF(YEAR, p.birth_date, a.admit_ts) < 65  THEN '45-64'
        ELSE '65+'
    END AS age_band,
    d.department_id,
    d.department_name,
    d.service_line,
    d.beds,
    dx.diagnosis_code,
    dx.description AS diagnosis,
    dx.category    AS diagnosis_category,
    dx.is_chronic,
    a.admitted_via,
    a.admit_ts,
    DATE(a.admit_ts) AS admit_date,
    DATE_FORMAT(a.admit_ts, '%Y-%m') AS month_key,
    a.discharge_ts,
    a.discharge_disposition,
    a.drg_weight,
    a.readmission_30d,
    a.length_of_stay_days AS los_days,
    CASE
        WHEN a.length_of_stay_days IS NULL      THEN 'In progress'
        WHEN a.length_of_stay_days < 1          THEN '<1 day'
        WHEN a.length_of_stay_days < 3          THEN '1-2 days'
        WHEN a.length_of_stay_days < 7          THEN '3-6 days'
        WHEN a.length_of_stay_days < 14         THEN '7-13 days'
        ELSE '14+ days'
    END AS los_bucket,
    CASE WHEN a.discharge_disposition = 'Died' THEN 1 ELSE 0 END AS died
FROM fact_admission a
JOIN dim_patient    p  ON p.patient_id    = a.patient_id
JOIN dim_department d  ON d.department_id = a.department_id
JOIN dim_diagnosis  dx ON dx.diagnosis_code = a.diagnosis_code;

-- ---------------------------------------------------------------------------
-- ED encounters with calendar attributes used by the congestion analysis.
-- ---------------------------------------------------------------------------
CREATE VIEW vw_ed_visits AS
SELECT
    e.ed_visit_id,
    e.patient_id,
    p.payer,
    e.arrival_ts,
    DATE(e.arrival_ts)                        AS arrival_date,
    DATE_FORMAT(e.arrival_ts, '%Y-%m')        AS month_key,
    HOUR(e.arrival_ts)                        AS arrival_hour,
    DAYNAME(e.arrival_ts)                     AS arrival_day_name,
    WEEKDAY(e.arrival_ts)                     AS arrival_dow,
    e.triage_level,
    e.arrival_mode,
    e.wait_minutes,
    e.visit_minutes,
    e.disposition,
    e.admission_id,
    CASE WHEN e.disposition = 'LWBS' THEN 1 ELSE 0 END AS left_without_being_seen
FROM fact_ed_visit e
JOIN dim_patient p ON p.patient_id = e.patient_id
WHERE e.departure_ts IS NOT NULL;

-- ---------------------------------------------------------------------------
-- Monthly KPI base: one row per month with the hospital-wide operating KPIs.
-- Left join to the census table supplies bed-days, so months with no
-- admissions still appear with zeros instead of disappearing.
-- ---------------------------------------------------------------------------
CREATE VIEW vw_kpi_monthly_base AS
WITH admissions AS (
    SELECT
        month_key,
        COUNT(*)                                                    AS admissions,
        SUM(CASE WHEN discharge_ts IS NOT NULL THEN 1 ELSE 0 END)   AS discharges,
        AVG(los_days)                                               AS alos_days,
        SUM(died)                                                   AS deaths,
        AVG(readmission_30d)                                        AS readmission_rate,
        SUM(drg_weight)                                             AS case_mix_weighted_stays,
        AVG(drg_weight)                                             AS avg_case_mix_index
    FROM vw_admission_facts
    GROUP BY month_key
),
ed AS (
    SELECT
        month_key,
        COUNT(*)                                                    AS ed_visits,
        AVG(wait_minutes)                                           AS ed_avg_wait_minutes,
        SUM(left_without_being_seen) / NULLIF(COUNT(*), 0)          AS lwbs_rate,
        SUM(CASE WHEN disposition = 'Admitted' THEN 1 ELSE 0 END)   AS ed_admissions
    FROM vw_ed_visits
    GROUP BY month_key
),
census AS (
    SELECT
        DATE_FORMAT(census_date, '%Y-%m')                AS month_key,
        SUM(beds_occupied)                               AS bed_days_occupied,
        SUM(beds_staffed)                                AS bed_days_staffed
    FROM fact_census
    GROUP BY DATE_FORMAT(census_date, '%Y-%m')
),
revenue AS (
    -- Revenue is attributed to the month the service was delivered (admission
    -- month), not the month the claim happened to be submitted in, otherwise a
    -- late claim would create an activity-free month in the mart.
    SELECT
        DATE_FORMAT(a.admit_ts, '%Y-%m')                 AS month_key,
        SUM(b.billed_amount)                             AS billed_ngn,
        SUM(b.paid_amount)                               AS collected_ngn,
        SUM(b.cost_amount)                               AS cost_ngn,
        AVG(b.denied)                                    AS denial_rate,
        AVG(b.days_to_payment)                           AS avg_days_to_payment
    FROM fact_billing b
    JOIN fact_admission a ON a.admission_id = b.admission_id
    GROUP BY DATE_FORMAT(a.admit_ts, '%Y-%m')
),
months AS (
    SELECT month_key FROM admissions
    UNION SELECT month_key FROM ed
    UNION SELECT month_key FROM census
    UNION SELECT month_key FROM revenue
)
SELECT
    m.month_key,
    COALESCE(a.admissions, 0)                                   AS admissions,
    a.discharges,
    ROUND(a.alos_days, 2)                                       AS alos_days,
    a.deaths,
    -- The first month of the window has no look-back history, so its
    -- readmission rate would be biased: report it as NULL rather than zero.
    CASE WHEN m.month_key = (SELECT DATE_FORMAT(MIN(admit_ts), '%Y-%m') FROM fact_admission)
         THEN NULL
         ELSE ROUND(100 * COALESCE(a.readmission_rate, 0), 2)
    END                                                          AS readmission_rate_pct,
    ROUND(100 * a.deaths / NULLIF(a.discharges, 0), 2)          AS mortality_rate_pct,
    ROUND(a.avg_case_mix_index, 4)                              AS avg_case_mix_index,
    COALESCE(e.ed_visits, 0)                                    AS ed_visits,
    ROUND(e.ed_avg_wait_minutes, 1)                             AS ed_avg_wait_minutes,
    ROUND(100 * COALESCE(e.lwbs_rate, 0), 2)                    AS lwbs_rate_pct,
    COALESCE(e.ed_admissions, 0)                                AS ed_admissions,
    ROUND(100 * c.bed_days_occupied / NULLIF(c.bed_days_staffed, 0), 2) AS occupancy_rate_pct,
    ROUND(r.billed_ngn / 1000000.0, 2)                          AS billed_millions_ngn,
    ROUND(r.collected_ngn / 1000000.0, 2)                       AS collected_millions_ngn,
    ROUND(100 * r.collected_ngn / NULLIF(r.billed_ngn, 0), 2)    AS collection_rate_pct,
    ROUND(r.cost_ngn / 1000000.0, 2)                            AS cost_millions_ngn,
    ROUND(100 * COALESCE(r.denial_rate, 0), 2)                  AS denial_rate_pct,
    ROUND(r.avg_days_to_payment, 1)                             AS avg_days_to_payment,
    -- Right censoring: stays still open at the data cut are excluded from ALOS,
    -- which biases the final month low. Flag it so consumers can drop it.
    CASE WHEN m.month_key = (SELECT DATE_FORMAT(MAX(admit_ts), '%Y-%m') FROM fact_admission)
         THEN 1 ELSE 0 END                                      AS incomplete_month
FROM months m
LEFT JOIN admissions a ON a.month_key = m.month_key
LEFT JOIN ed         e ON e.month_key = m.month_key
LEFT JOIN census     c ON c.month_key = m.month_key
LEFT JOIN revenue    r ON r.month_key = m.month_key
ORDER BY m.month_key;

-- ---------------------------------------------------------------------------
-- Payer mix: volume, revenue and profitability by payer.
-- ---------------------------------------------------------------------------
CREATE VIEW vw_payer_mix AS
SELECT
    p.payer,
    COUNT(DISTINCT p.patient_id)                                 AS patients,
    COUNT(a.admission_id)                                        AS admissions,
    ROUND(AVG(a.length_of_stay_days), 2)                         AS alos_days,
    ROUND(100 * AVG(a.readmission_30d), 2)                       AS readmission_rate_pct,
    ROUND(SUM(b.billed_amount) / 1000000.0, 2)                   AS billed_millions_ngn,
    ROUND(SUM(b.paid_amount) / 1000000.0, 2)                     AS collected_millions_ngn,
    ROUND(100 * SUM(b.paid_amount) / NULLIF(SUM(b.billed_amount), 0), 2) AS collection_rate_pct,
    ROUND(100 * SUM(b.denied) / NULLIF(COUNT(b.claim_id), 0), 2) AS denial_rate_pct,
    ROUND(AVG(b.days_to_payment), 1)                             AS avg_days_to_payment
FROM dim_patient p
LEFT JOIN fact_admission a ON a.patient_id    = p.patient_id
LEFT JOIN fact_billing   b ON b.admission_id  = a.admission_id
GROUP BY p.payer;

-- ---------------------------------------------------------------------------
-- Daily ED load: used for the hour x weekday heatmap and daily trend charts.
-- ---------------------------------------------------------------------------
CREATE VIEW vw_ed_daily AS
SELECT
    arrival_date,
    COUNT(*)                                                    AS ed_visits,
    ROUND(AVG(wait_minutes), 1)                                 AS avg_wait_minutes,
    ROUND(100 * SUM(left_without_being_seen) / COUNT(*), 2)     AS lwbs_rate_pct,
    SUM(CASE WHEN disposition = 'Admitted' THEN 1 ELSE 0 END)   AS admissions_from_ed
FROM vw_ed_visits
GROUP BY arrival_date;
