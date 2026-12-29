-- ============================================================================
--  07_cohort_retention.sql
--  Question: Of patients whose first inpatient stay was in month X, how many
--            came back k months later? (retention / repeat-care cohort matrix)
--  Technique: first-touch cohort CTE, self-join on patient, month offset via
--             TIMESTAMPDIFF, then a conditional-aggregation pivot and
--             percentage-of-cohort sizing.
-- ============================================================================
WITH first_stay AS (
    SELECT
        patient_id,
        MIN(admit_ts)                        AS first_admit_ts,
        DATE_FORMAT(MIN(admit_ts), '%Y-%m')  AS cohort_month
    FROM fact_admission
    GROUP BY patient_id
),
cohort_size AS (
    SELECT cohort_month, COUNT(*) AS cohort_patients
    FROM first_stay
    GROUP BY cohort_month
),
activity AS (
    SELECT
        f.cohort_month,
        TIMESTAMPDIFF(MONTH, STR_TO_DATE(CONCAT(f.cohort_month, '-01'), '%Y-%m-%d'),
                      a.admit_ts)        AS month_offset,
        COUNT(DISTINCT a.patient_id)     AS active_patients
    FROM first_stay f
    JOIN fact_admission a ON a.patient_id = f.patient_id
    GROUP BY f.cohort_month, month_offset
)
SELECT
    act.cohort_month,
    cs.cohort_patients,
    act.month_offset,
    act.active_patients,
    ROUND(100 * act.active_patients / cs.cohort_patients, 2)   AS retention_pct,
    SUM(act.active_patients) OVER (PARTITION BY act.cohort_month
        ORDER BY act.month_offset
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)      AS cumulative_returns,
    ROUND(100 * SUM(act.active_patients) OVER (PARTITION BY act.cohort_month
        ORDER BY act.month_offset
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
        / cs.cohort_patients, 2)                                AS cumulative_return_pct,
    RANK() OVER (PARTITION BY act.month_offset ORDER BY cs.cohort_patients DESC) AS cohort_size_rank
FROM activity act
JOIN cohort_size cs ON cs.cohort_month = act.cohort_month
WHERE act.month_offset BETWEEN 0 AND 12
ORDER BY act.cohort_month, act.month_offset;
