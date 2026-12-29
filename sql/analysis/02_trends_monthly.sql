-- ============================================================================
--  02_trends_monthly.sql
--  Question: How are volume, length of stay, ED pressure and cash collection
--            trending month over month, and which months are outliers?
--  Technique: LAG for MoM growth, AVG() OVER a 3-row frame for a moving
--             average, RANK for outlier months. Reads the mart (fast path).
-- ============================================================================
WITH m AS (
    SELECT * FROM mart_kpi_monthly
)
SELECT
    month_key,
    admissions,
    ed_visits,
    alos_days,
    occupancy_rate_pct,
    readmission_rate_pct,
    collected_millions_ngn,
    LAG(admissions) OVER (ORDER BY month_key)                     AS prev_month_admissions,
    admissions - LAG(admissions) OVER (ORDER BY month_key)        AS admissions_mom_change,
    ROUND(100 * (admissions - LAG(admissions) OVER (ORDER BY month_key))
          / NULLIF(LAG(admissions) OVER (ORDER BY month_key), 0), 1) AS admissions_mom_pct,
    ROUND(AVG(admissions) OVER (ORDER BY month_key
          ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 1)           AS admissions_3mo_moving_avg,
    ROUND(AVG(alos_days) OVER (ORDER BY month_key
          ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2)           AS alos_3mo_moving_avg,
    RANK() OVER (ORDER BY ed_visits DESC)                         AS ed_volume_rank,
    ROUND(collected_millions_ngn
          - LAG(collected_millions_ngn) OVER (ORDER BY month_key), 2) AS collected_mom_change_millions
FROM m
ORDER BY month_key;
