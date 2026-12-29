-- ============================================================================
--  04_los_analysis.sql
--  Question: Which diagnoses consume the most bed-days, and how does their
--            length of stay sit against the hospital distribution?
--  Technique: PERCENT_RANK / NTILE over the diagnosis-level distribution,
--             cursors-free "top decile" flagging, bed-day contribution share.
-- ============================================================================
WITH by_diagnosis AS (
    SELECT
        diagnosis_code,
        diagnosis,
        diagnosis_category,
        is_chronic,
        COUNT(*)                                        AS discharges,
        ROUND(AVG(los_days), 2)                         AS alos_days,
        ROUND(SUM(los_days), 0)                         AS total_bed_days,
        ROUND(STDDEV_SAMP(los_days), 2)                 AS los_std_dev,
        ROUND(AVG(drg_weight), 4)                       AS avg_case_mix_index
    FROM vw_admission_facts
    WHERE los_days IS NOT NULL
    GROUP BY diagnosis_code, diagnosis, diagnosis_category, is_chronic
    HAVING COUNT(*) >= 100
),
scored AS (
    SELECT
        b.*,
        PERCENT_RANK() OVER (ORDER BY alos_days)        AS alos_percentile,
        NTILE(4) OVER (ORDER BY total_bed_days DESC)    AS bed_day_quartile,
        100.0 * total_bed_days / SUM(total_bed_days) OVER () AS pct_of_all_bed_days
    FROM by_diagnosis b
)
SELECT
    diagnosis_code,
    diagnosis,
    diagnosis_category,
    is_chronic,
    discharges,
    alos_days,
    los_std_dev,
    total_bed_days,
    ROUND(pct_of_all_bed_days, 2)                       AS pct_of_all_bed_days,
    bed_day_quartile,
    ROUND(alos_percentile, 3)                           AS alos_percentile,
    CASE WHEN alos_percentile >= 0.90 THEN 'Long-stay outlier'
         WHEN alos_percentile >= 0.70 THEN 'Above median'
         WHEN alos_percentile >= 0.30 THEN 'Typical'
         ELSE 'Short-stay' END                          AS los_segment,
    CASE WHEN is_chronic = 1 AND alos_percentile >= 0.70
         THEN 'Chronic + long stay: case-management candidate'
         WHEN is_chronic = 1 THEN 'Chronic: ambulatory pathway candidate'
         ELSE 'Acute' END                               AS ops_recommendation
FROM scored
ORDER BY total_bed_days DESC;
