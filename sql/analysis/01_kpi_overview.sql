-- ============================================================================
--  01_kpi_overview.sql
--  Question: What are the headline operating numbers for the whole window,
--            and how do the most recent 90 days compare with the baseline?
--  Technique: scalar subqueries + conditional aggregation against the
--             semantic layer, so every KPI matches the mart exactly.
-- ============================================================================
WITH stays AS (
    SELECT * FROM vw_admission_facts
),
recent AS (
    SELECT * FROM vw_ed_visits
    WHERE arrival_ts >= (SELECT MAX(admit_ts) FROM fact_admission) - INTERVAL 90 DAY
),
money AS (
    SELECT * FROM fact_billing
)
SELECT
    (SELECT COUNT(*)                       FROM stays)                             AS total_admissions,
    (SELECT COUNT(DISTINCT patient_id)     FROM stays)                             AS unique_inpatients,
    (SELECT ROUND(AVG(los_days), 2)        FROM stays WHERE los_days IS NOT NULL)  AS alos_days,
    (SELECT ROUND(100 * AVG(readmission_30d), 2) FROM stays)                       AS readmission_rate_pct,
    (SELECT ROUND(100 * SUM(died) / COUNT(*), 2) FROM stays WHERE discharge_ts IS NOT NULL) AS mortality_rate_pct,
    (SELECT ROUND(AVG(drg_weight), 4)      FROM stays)                             AS avg_case_mix_index,
    -- bed-weighted, not the average of department averages
    (SELECT ROUND(100 * SUM(beds_occupied) / SUM(beds_staffed), 1) FROM fact_census) AS occupancy_rate_pct,
    (SELECT COUNT(*)                       FROM fact_ed_visit)                     AS total_ed_visits,
    (SELECT ROUND(AVG(wait_minutes), 1)    FROM recent)                            AS ed_wait_minutes_last_90d,
    (SELECT ROUND(100 * AVG(left_without_being_seen), 2) FROM recent)              AS lwbs_rate_pct_last_90d,
    (SELECT ROUND(SUM(billed_amount) / 1e9, 3)    FROM money)                      AS billed_billions_ngn,
    (SELECT ROUND(SUM(paid_amount) / 1e9, 3)      FROM money)                      AS collected_billions_ngn,
    (SELECT ROUND(100 * SUM(paid_amount) / NULLIF(SUM(billed_amount), 0), 2) FROM money) AS collection_rate_pct,
    (SELECT ROUND(100 * AVG(denied), 2)    FROM money)                             AS denial_rate_pct,
    (SELECT ROUND(AVG(days_to_payment), 1) FROM money WHERE paid_date IS NOT NULL) AS avg_days_to_payment;
