-- ============================================================================
--  09_data_quality.sql
--  Question: Is the warehouse fit to report from? One tidy result set, one row
--            per automated check, with a pass/fail verdict.
--  Technique: UNION ALL of independent assertions + existence checks. Every
--             row should come back PASS before numbers are published.
-- ============================================================================
SELECT 'Orphan admissions (bad patient FK)' AS check_name,
       COUNT(*)                              AS failing_rows,
       '0'                                   AS expected,
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END AS verdict
FROM fact_admission a
LEFT JOIN dim_patient p ON p.patient_id = a.patient_id
WHERE p.patient_id IS NULL
UNION ALL
SELECT 'Discharge before admission',
       COUNT(*), '0',
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM fact_admission
WHERE discharge_ts IS NOT NULL AND discharge_ts <= admit_ts
UNION ALL
SELECT 'Negative length of stay',
       COUNT(*), '0',
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM fact_admission WHERE length_of_stay_days < 0
UNION ALL
SELECT 'Duplicate ED visit ids',
       COUNT(*) - COUNT(DISTINCT ed_visit_id), '0',
       CASE WHEN COUNT(*) = COUNT(DISTINCT ed_visit_id) THEN 'PASS' ELSE 'FAIL' END
FROM fact_ed_visit
UNION ALL
SELECT 'ED visits missing arrival time',
       COUNT(*), '0',
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM fact_ed_visit WHERE arrival_ts IS NULL
UNION ALL
SELECT 'ED disposition Admitted without admission link',
       COUNT(*), '0',
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM fact_ed_visit WHERE disposition = 'Admitted' AND admission_id IS NULL
UNION ALL
SELECT 'Census occupancy above staffed beds',
       COUNT(*), '0',
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM fact_census WHERE beds_occupied > beds_staffed
UNION ALL
SELECT 'Claims paying more than allowed',
       COUNT(*), '0',
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM fact_billing WHERE paid_amount > allowed_amount + 0.01
UNION ALL
SELECT 'Admissions still open at data cut',
       COUNT(*), 'informational',
       CASE WHEN COUNT(*) >= 0 THEN 'PASS' ELSE 'FAIL' END
FROM fact_admission WHERE discharge_ts IS NULL
UNION ALL
SELECT 'Mart KPI rows vs distinct fact months',
       ABS((SELECT COUNT(*) FROM mart_kpi_monthly)
           - (SELECT COUNT(DISTINCT DATE_FORMAT(admit_ts, '%Y-%m')) FROM fact_admission)),
       '0',
       CASE WHEN (SELECT COUNT(*) FROM mart_kpi_monthly)
                 = (SELECT COUNT(DISTINCT DATE_FORMAT(admit_ts, '%Y-%m')) FROM fact_admission)
            THEN 'PASS' ELSE 'FAIL' END
UNION ALL
SELECT 'Future-dated admissions',
       COUNT(*), '0',
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM fact_admission WHERE admit_ts > NOW()
ORDER BY CASE verdict WHEN 'FAIL' THEN 0 ELSE 1 END, check_name;
