-- ============================================================================
--  05_ed_congestion.sql
--  Question: When is the emergency department under most pressure, and where
--            do patients leave without being seen?
--  Technique: grouped aggregation on derived hour buckets, running totals and
--             NTILE(4) to rank hours into pressure bands.
-- ============================================================================
WITH hourly AS (
    SELECT
        arrival_hour,
        COUNT(*)                                            AS visits,
        ROUND(AVG(wait_minutes), 1)                         AS avg_wait_minutes,
        MAX(wait_minutes)                                   AS max_wait_minutes,
        ROUND(100 * AVG(left_without_being_seen), 2)         AS lwbs_rate_pct,
        ROUND(100 * SUM(CASE WHEN disposition = 'Admitted' THEN 1 ELSE 0 END) / COUNT(*), 2) AS admit_rate_pct,
        ROUND(AVG(visit_minutes), 0)                        AS avg_visit_minutes
    FROM vw_ed_visits
    WHERE wait_minutes IS NOT NULL
    GROUP BY arrival_hour
),
banded AS (
    SELECT
        h.*,
        NTILE(4) OVER (ORDER BY visits DESC)                AS demand_quartile,
        SUM(visits) OVER (ORDER BY arrival_hour)             AS cumulative_visits,
        ROUND(100 * SUM(visits) OVER (ORDER BY arrival_hour)
              / SUM(visits) OVER (), 2)                      AS cumulative_pct_of_visits
    FROM hourly h
)
SELECT
    arrival_hour,
    CONCAT(LPAD(arrival_hour, 2, '0'), ':00-', LPAD(arrival_hour, 2, '0'), ':59') AS hour_block,
    visits,
    avg_wait_minutes,
    max_wait_minutes,
    avg_visit_minutes,
    lwbs_rate_pct,
    admit_rate_pct,
    demand_quartile,
    CASE WHEN demand_quartile = 1 THEN 'Peak demand - staff up'
         WHEN demand_quartile = 2 THEN 'High demand'
         WHEN demand_quartile = 3 THEN 'Moderate'
         ELSE 'Quiet - elective/procedural work' END     AS staffing_signal,
    cumulative_visits,
    cumulative_pct_of_visits
FROM banded
ORDER BY arrival_hour;
