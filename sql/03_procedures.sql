-- ============================================================================
--  03_procedures.sql  |  Refreshable marts + stored procedures
-- ----------------------------------------------------------------------------
--  Why a mart at all?  The KPI view aggregates ~170k fact rows; the reporting
--  layer hits it dozens of times. Materialising it once per refresh keeps the
--  dashboard fast while keeping a single definition of every KPI.
-- ============================================================================

DROP PROCEDURE IF EXISTS sp_refresh_readmissions;
DROP PROCEDURE IF EXISTS sp_refresh_kpi_mart;
DROP PROCEDURE IF EXISTS sp_department_scorecard;

CREATE TABLE IF NOT EXISTS mart_kpi_monthly (
    month_key                VARCHAR(7)     NOT NULL,
    admissions               INT            NOT NULL,
    discharges               INT            NULL,
    alos_days                DECIMAL(6, 2)  NULL,
    deaths                   INT            NULL,
    readmission_rate_pct     DECIMAL(6, 2)  NULL,
    mortality_rate_pct       DECIMAL(6, 2)  NULL,
    avg_case_mix_index       DECIMAL(6, 4)  NULL,
    ed_visits                INT            NULL,
    ed_avg_wait_minutes      DECIMAL(6, 1)  NULL,
    lwbs_rate_pct            DECIMAL(6, 2)  NULL,
    ed_admissions            INT            NULL,
    occupancy_rate_pct       DECIMAL(6, 2)  NULL,
    billed_millions_ngn      DECIMAL(12, 2) NULL,
    collected_millions_ngn   DECIMAL(12, 2) NULL,
    collection_rate_pct      DECIMAL(6, 2)  NULL,
    cost_millions_ngn        DECIMAL(12, 2) NULL,
    denial_rate_pct          DECIMAL(6, 2)  NULL,
    avg_days_to_payment      DECIMAL(6, 1)  NULL,
    incomplete_month         TINYINT(1)     NOT NULL DEFAULT 0,
    refreshed_at             TIMESTAMP      NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (month_key)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS mart_department_scorecard (
    month_key          VARCHAR(7)     NOT NULL,
    department_id      TINYINT UNSIGNED NOT NULL,
    department_name    VARCHAR(60)    NOT NULL,
    admissions         INT            NOT NULL,
    alos_days          DECIMAL(6, 2)  NULL,
    occupancy_rate_pct DECIMAL(6, 2)  NULL,
    readmission_rate_pct DECIMAL(6, 2) NULL,
    mortality_rate_pct DECIMAL(6, 2)  NULL,
    avg_case_mix_index DECIMAL(6, 4)  NULL,
    collection_rate_pct DECIMAL(6, 2) NULL,
    refreshed_at       TIMESTAMP      NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (month_key, department_id),
    KEY ix_scorecard_department (department_id, month_key)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------------
-- 1. Derive the 30-day readmission flag from the encounter history itself.
--    A stay is a readmission when the same patient has any earlier discharge
--    within the 30 days preceding this admission.
--    Left censoring: stays in the first 30 days of the window keep NULL, so a
--    missing prior history is never misreported as "not readmitted".
-- ---------------------------------------------------------------------------
DELIMITER //

CREATE PROCEDURE sp_refresh_readmissions()
BEGIN
    DECLARE v_flagged INT DEFAULT 0;
    DECLARE v_total   INT DEFAULT 0;
    DECLARE v_start   DATETIME;

    START TRANSACTION;

    SELECT MIN(admit_ts) INTO v_start FROM fact_admission;

    UPDATE fact_admission SET readmission_30d = NULL;

    -- Stays admitted inside the first 30 days of the window cannot be judged:
    -- an earlier discharge may exist but was never captured. Leave them NULL so
    -- every AVG() skips them instead of counting a false zero.
    UPDATE fact_admission
    SET readmission_30d = 0
    WHERE admit_ts >= v_start + INTERVAL 30 DAY;

    UPDATE fact_admission cur
    JOIN fact_admission prev
      ON prev.patient_id    = cur.patient_id
     AND prev.admission_id  <> cur.admission_id
     AND prev.discharge_ts  IS NOT NULL
     AND cur.admit_ts       >  prev.discharge_ts
     AND cur.admit_ts       <= prev.discharge_ts + INTERVAL 30 DAY
     AND cur.admit_ts       >= v_start + INTERVAL 30 DAY
    SET cur.readmission_30d = 1;

    COMMIT;

    SELECT COUNT(*) INTO v_total FROM fact_admission;
    SELECT COUNT(*) INTO v_flagged FROM fact_admission WHERE readmission_30d = 1;

    SELECT v_total AS admissions_checked,
           (SELECT COUNT(*) FROM fact_admission WHERE readmission_30d IS NULL)
               AS not_observable,
           v_flagged AS readmissions_flagged,
           ROUND(100 * v_flagged / NULLIF(v_total, 0), 2) AS readmission_rate_pct;
END //

-- ---------------------------------------------------------------------------
-- 2. Rebuild the monthly KPI mart from the semantic layer.
-- ---------------------------------------------------------------------------
CREATE PROCEDURE sp_refresh_kpi_mart()
BEGIN
    DECLARE v_rows INT DEFAULT 0;

    START TRANSACTION;

    DELETE FROM mart_kpi_monthly;

    INSERT INTO mart_kpi_monthly (
        month_key, admissions, discharges, alos_days, deaths,
        readmission_rate_pct, mortality_rate_pct, avg_case_mix_index,
        ed_visits, ed_avg_wait_minutes, lwbs_rate_pct, ed_admissions,
        occupancy_rate_pct, billed_millions_ngn, collected_millions_ngn,
        collection_rate_pct, cost_millions_ngn, denial_rate_pct, avg_days_to_payment,
        incomplete_month
    )
    SELECT
        month_key, admissions, discharges, alos_days, deaths,
        readmission_rate_pct, mortality_rate_pct, avg_case_mix_index,
        ed_visits, ed_avg_wait_minutes, lwbs_rate_pct, ed_admissions,
        occupancy_rate_pct, billed_millions_ngn, collected_millions_ngn,
        collection_rate_pct, cost_millions_ngn, denial_rate_pct, avg_days_to_payment,
        incomplete_month
    FROM vw_kpi_monthly_base;

    SET v_rows = ROW_COUNT();

    DELETE FROM mart_department_scorecard;

    INSERT INTO mart_department_scorecard (
        month_key, department_id, department_name, admissions, alos_days,
        occupancy_rate_pct, readmission_rate_pct, mortality_rate_pct,
        avg_case_mix_index, collection_rate_pct
    )
    SELECT
        f.month_key,
        f.department_id,
        f.department_name,
        COUNT(*)                                        AS admissions,
        ROUND(AVG(f.los_days), 2)                       AS alos_days,
        ROUND(100 * AVG(c.occupancy_rate), 2)           AS occupancy_rate_pct,
        ROUND(100 * AVG(f.readmission_30d), 2)          AS readmission_rate_pct,
        ROUND(100 * SUM(f.died) / NULLIF(COUNT(*), 0), 2) AS mortality_rate_pct,
        ROUND(AVG(f.drg_weight), 4)                     AS avg_case_mix_index,
        ROUND(100 * SUM(b.paid_amount) / NULLIF(SUM(b.billed_amount), 0), 2) AS collection_rate_pct
    FROM vw_admission_facts f
    LEFT JOIN fact_census  c ON c.department_id = f.department_id
                            AND c.census_date   = f.admit_date
    LEFT JOIN fact_billing b ON b.admission_id  = f.admission_id
    GROUP BY f.month_key, f.department_id, f.department_name;

    COMMIT;

    SELECT v_rows AS kpi_rows_written,
           (SELECT COUNT(*) FROM mart_department_scorecard) AS scorecard_rows_written;
END //

-- ---------------------------------------------------------------------------
-- 3. Parameterised department scorecard with input validation.
--    Usage: CALL sp_department_scorecard('2026-06');
-- ---------------------------------------------------------------------------
CREATE PROCEDURE sp_department_scorecard(IN p_month VARCHAR(7))
BEGIN
    IF p_month IS NULL OR p_month NOT REGEXP '^[0-9]{4}-(0[1-9]|1[0-2])$' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'p_month must use the YYYY-MM format, e.g. 2026-06';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM mart_kpi_monthly WHERE month_key = p_month) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'No KPI rows for that month - run sp_refresh_kpi_mart() first';
    END IF;

    SELECT
        s.department_name,
        s.admissions,
        s.alos_days,
        s.occupancy_rate_pct,
        s.readmission_rate_pct,
        s.mortality_rate_pct,
        s.avg_case_mix_index,
        s.collection_rate_pct,
        RANK() OVER (ORDER BY s.admissions DESC)             AS volume_rank,
        ROUND(s.admissions - AVG(s.admissions) OVER (), 1)    AS vs_hospital_avg_admissions
    FROM mart_department_scorecard s
    WHERE s.month_key = p_month
    ORDER BY s.admissions DESC;
END //

DELIMITER ;
