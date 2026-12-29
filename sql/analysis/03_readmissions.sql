-- ============================================================================
--  03_readmissions.sql
--  Question: Which departments and diagnoses drive 30-day readmissions, and
--            how far above/below the hospital benchmark are they?
--  Technique: CTEs for the benchmark, RANK + share-of-total windows,
--             HAVING to suppress low-volume noise.
--  Clinical note: benchmark is the hospital-wide rate; a department at +2pp
--            with 500+ discharges is a genuine signal worth case review.
-- ============================================================================
WITH benchmark AS (
    SELECT AVG(readmission_30d) AS hospital_rate
    FROM vw_admission_facts
    WHERE discharge_ts IS NOT NULL
),
by_department AS (
    SELECT
        f.department_id,
        f.department_name,
        COUNT(*)                                        AS discharges,
        SUM(f.readmission_30d)                          AS readmissions,
        AVG(f.readmission_30d)                          AS readmission_rate
    FROM vw_admission_facts f
    WHERE f.discharge_ts IS NOT NULL
    GROUP BY f.department_id, f.department_name
    HAVING COUNT(*) >= 50
),
by_diagnosis AS (
    SELECT
        f.diagnosis_code,
        f.diagnosis,
        f.diagnosis_category,
        f.is_chronic,
        COUNT(*)                                        AS discharges,
        SUM(f.readmission_30d)                          AS readmissions,
        AVG(f.readmission_30d)                          AS readmission_rate,
        ROUND(AVG(f.los_days), 2)                       AS alos_days
    FROM vw_admission_facts f
    WHERE f.discharge_ts IS NOT NULL
    GROUP BY f.diagnosis_code, f.diagnosis, f.diagnosis_category, f.is_chronic
    HAVING COUNT(*) >= 100
)
SELECT
    'Department'                                        AS level,
    d.department_name                                   AS entity,
    d.discharges,
    d.readmissions,
    ROUND(100 * d.readmission_rate, 2)                  AS readmission_rate_pct,
    ROUND(100 * (d.readmission_rate - b.hospital_rate), 2) AS vs_benchmark_pp,
    RANK() OVER (ORDER BY d.readmission_rate DESC)      AS risk_rank,
    ROUND(100 * d.readmissions / SUM(d.readmissions) OVER (), 2) AS pct_of_all_readmissions
FROM by_department d
CROSS JOIN benchmark b
UNION ALL
SELECT
    'Diagnosis'                                         AS level,
    CONCAT(dx.diagnosis_code, ' - ', dx.diagnosis)       AS entity,
    dx.discharges,
    dx.readmissions,
    ROUND(100 * dx.readmission_rate, 2)                  AS readmission_rate_pct,
    ROUND(100 * (dx.readmission_rate - b.hospital_rate), 2) AS vs_benchmark_pp,
    RANK() OVER (ORDER BY dx.readmission_rate DESC)      AS risk_rank,
    ROUND(100 * dx.readmissions / SUM(dx.readmissions) OVER (), 2) AS pct_of_all_readmissions
FROM by_diagnosis dx
CROSS JOIN benchmark b
ORDER BY level, risk_rank;
