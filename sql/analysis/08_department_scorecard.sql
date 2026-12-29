-- ============================================================================
--  08_department_scorecard.sql
--  Question: For each department and month, how does performance rank against
--            peers, and is the trend above or below its own baseline?
--  Technique: WITH RECURSIVE date spine (guarantees gap-free months even when
--             a department had no activity), CROSS JOIN to departments, LEFT
--             JOIN to facts, then RANK / LAG / running-total windows.
--  Note: the recursive CTE lives in the query, not in a view, because MariaDB
--        does not allow WITH inside a CREATE VIEW.
-- ============================================================================
WITH RECURSIVE month_spine AS (
    SELECT DATE_FORMAT(MIN(admit_ts), '%Y-%m-01') AS month_start
    FROM fact_admission
    UNION ALL
    SELECT DATE_ADD(month_start, INTERVAL 1 MONTH)
    FROM month_spine
    WHERE month_start < (SELECT DATE_FORMAT(MAX(admit_ts), '%Y-%m-01') FROM fact_admission)
),
dept_month AS (
    SELECT
        DATE_FORMAT(s.month_start, '%Y-%m')                 AS month_key,
        d.department_id,
        d.department_name,
        d.service_line,
        COUNT(f.admission_id)                               AS admissions,
        ROUND(AVG(f.los_days), 2)                           AS alos_days,
        ROUND(100 * AVG(f.readmission_30d), 2)              AS readmission_rate_pct,
        ROUND(100 * SUM(f.died) / NULLIF(COUNT(f.admission_id), 0), 2) AS mortality_rate_pct,
        ROUND(AVG(f.drg_weight), 4)                         AS avg_case_mix_index
    FROM month_spine s
    CROSS JOIN dim_department d
    LEFT JOIN vw_admission_facts f
           ON DATE_FORMAT(f.admit_ts, '%Y-%m-01') = s.month_start
          AND f.department_id                     = d.department_id
    GROUP BY s.month_start, d.department_id, d.department_name, d.service_line
)
SELECT
    month_key,
    department_name,
    service_line,
    admissions,
    alos_days,
    readmission_rate_pct,
    mortality_rate_pct,
    avg_case_mix_index,
    RANK() OVER (PARTITION BY month_key ORDER BY admissions DESC)          AS volume_rank_in_month,
    RANK() OVER (PARTITION BY month_key ORDER BY readmission_rate_pct DESC) AS readmission_rank_in_month,
    ROUND(AVG(alos_days) OVER (PARTITION BY department_id), 2)             AS department_alos_baseline,
    ROUND(alos_days - AVG(alos_days) OVER (PARTITION BY department_id), 2) AS alos_vs_own_baseline,
    SUM(admissions) OVER (PARTITION BY department_id ORDER BY month_key
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)                  AS cumulative_admissions,
    ROUND(AVG(admissions) OVER (PARTITION BY department_id ORDER BY month_key
        ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 1)                      AS admissions_3mo_ma,
    CASE WHEN admissions = 0 THEN 'No activity'
         WHEN alos_days > 1.25 * AVG(alos_days) OVER (PARTITION BY department_id)
              THEN 'Escalate: ALOS well above own baseline'
         WHEN readmission_rate_pct > 15 THEN 'Escalate: readmission review'
         ELSE 'Stable' END                                                 AS exception_flag
FROM dept_month
ORDER BY month_key, volume_rank_in_month;
