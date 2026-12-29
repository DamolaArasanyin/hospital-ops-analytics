-- ============================================================================
--  06_payer_revenue.sql
--  Question: Which payers actually fund the hospital, and how is cash
--            collection performing month to month?
--  Technique: Pareto analysis - cumulative window total + share of running
--             revenue, plus a 3-month moving average on collections.
-- ============================================================================
WITH payer_totals AS (
    SELECT
        payer,
        patients,
        admissions,
        alos_days,
        billed_millions_ngn,
        collected_millions_ngn,
        collection_rate_pct,
        denial_rate_pct,
        avg_days_to_payment
    FROM vw_payer_mix
),
ranked AS (
    SELECT
        p.*,
        SUM(collected_millions_ngn) OVER (ORDER BY collected_millions_ngn DESC
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)      AS cumulative_collected,
        SUM(collected_millions_ngn) OVER ()                         AS total_collected,
        RANK() OVER (ORDER BY collected_millions_ngn DESC)          AS revenue_rank,
        ROUND(100 * collected_millions_ngn
              / SUM(collected_millions_ngn) OVER (), 2)             AS share_of_revenue_pct
    FROM payer_totals p
)
SELECT
    revenue_rank,
    payer,
    patients,
    admissions,
    ROUND(admissions / NULLIF(patients, 0), 2)                      AS admissions_per_patient,
    alos_days,
    billed_millions_ngn,
    collected_millions_ngn,
    share_of_revenue_pct,
    ROUND(100 * cumulative_collected / NULLIF(total_collected, 0), 2) AS cumulative_share_pct,
    collection_rate_pct,
    denial_rate_pct,
    avg_days_to_payment,
    CASE WHEN collection_rate_pct < 60 THEN 'Contract review: low realisation'
         WHEN denial_rate_pct  > 10 THEN 'Denial management review'
         WHEN avg_days_to_payment > 45 THEN 'AR follow-up required'
         ELSE 'Healthy' END                                         AS finance_action
FROM ranked
ORDER BY revenue_rank;
