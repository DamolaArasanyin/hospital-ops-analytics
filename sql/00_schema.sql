-- ============================================================================
--  00_schema.sql  |  Star-schema warehouse for hospital operations analytics
-- ----------------------------------------------------------------------------
--  Engine : InnoDB (transactional, row-level locking, FK support)
--  Target : MySQL 8.0+ / MariaDB 10.5+   (validated on MariaDB 11.4)
--
--  Design notes
--  ------------
--  * Conformed dimensions: patient, department, diagnosis (ICD-10), date.
--  * Four fact tables at different grains:
--        fact_admission  -> 1 row per inpatient stay
--        fact_ed_visit   -> 1 row per emergency-department encounter
--        fact_billing    -> 1 row per claim (1:1 with a closed admission)
--        fact_census     -> 1 row per department per day (bed occupancy)
--  * Derived measures use STORED generated columns so the same definition of
--    LOS / ED wait time is reused by every query and cannot drift.
--  * DECIMAL (not FLOAT) for money; DATETIME (not VARCHAR) for timestamps so
--    range scans and window functions use indexes.
--  * Indexes are added against the access paths the analysis layer actually
--    uses: time-range scans, department x time, patient history, readmission
--    flag filter.
-- ============================================================================

SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS mart_department_scorecard;
DROP TABLE IF EXISTS mart_kpi_monthly;
DROP TABLE IF EXISTS fact_billing;
DROP TABLE IF EXISTS fact_census;
DROP TABLE IF EXISTS fact_ed_visit;
DROP TABLE IF EXISTS fact_admission;
DROP TABLE IF EXISTS dim_diagnosis;
DROP TABLE IF EXISTS dim_department;
DROP TABLE IF EXISTS dim_patient;
SET FOREIGN_KEY_CHECKS = 1;

-- ---------------------------------------------------------------------------
-- Dimensions
-- ---------------------------------------------------------------------------
CREATE TABLE dim_patient (
    patient_id      INT UNSIGNED    NOT NULL,
    mrn             VARCHAR(12)     NOT NULL COMMENT 'Medical record number',
    birth_date      DATE            NOT NULL,
    sex             CHAR(1)         NOT NULL,
    region          VARCHAR(40)     NOT NULL COMMENT 'Lagos district of residence',
    payer           VARCHAR(40)     NOT NULL COMMENT 'Primary payer at registration',
    registered_date DATE            NOT NULL,
    PRIMARY KEY (patient_id),
    UNIQUE KEY uq_patient_mrn (mrn),
    KEY ix_patient_payer (payer),
    CONSTRAINT chk_patient_sex   CHECK (sex IN ('F', 'M', 'U')),
    CONSTRAINT chk_patient_birth CHECK (birth_date > '1900-01-01')
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci;

CREATE TABLE dim_department (
    department_id   TINYINT UNSIGNED NOT NULL,
    department_name VARCHAR(60)      NOT NULL,
    service_line    VARCHAR(40)      NOT NULL,
    beds            SMALLINT UNSIGNED NOT NULL COMMENT 'Licensed bed count',
    cost_centre     VARCHAR(8)       NOT NULL,
    PRIMARY KEY (department_id),
    UNIQUE KEY uq_department_name (department_name),
    CONSTRAINT chk_department_beds CHECK (beds > 0)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci;

CREATE TABLE dim_diagnosis (
    diagnosis_code VARCHAR(8)   NOT NULL COMMENT 'ICD-10 code',
    description    VARCHAR(120) NOT NULL,
    category       VARCHAR(40)  NOT NULL,
    is_chronic     TINYINT(1)   NOT NULL DEFAULT 0,
    PRIMARY KEY (diagnosis_code),
    KEY ix_diagnosis_category (category)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------------
-- Fact: inpatient admissions
-- ---------------------------------------------------------------------------
CREATE TABLE fact_admission (
    admission_id          BIGINT UNSIGNED  NOT NULL,
    patient_id            INT UNSIGNED     NOT NULL,
    department_id         TINYINT UNSIGNED NOT NULL,
    diagnosis_code        VARCHAR(8)       NOT NULL,
    admitted_via          ENUM('Emergency', 'Outpatient', 'Referral', 'Transfer') NOT NULL,
    admit_ts              DATETIME         NOT NULL,
    discharge_ts          DATETIME         NULL COMMENT 'NULL = still inpatient',
    discharge_disposition ENUM('Home', 'Transfer', 'Rehab', 'AMA', 'Died') NULL,
    drg_weight            DECIMAL(5, 4)    NOT NULL COMMENT 'Case-mix weight',
    readmission_30d       TINYINT(1)       NULL DEFAULT NULL
        COMMENT 'NULL = not observable (30-day look-back incomplete); 0/1 otherwise',
    length_of_stay_days   DECIMAL(7, 2)
        GENERATED ALWAYS AS (TIMESTAMPDIFF(MINUTE, admit_ts, discharge_ts) / 1440.0) STORED,
    PRIMARY KEY (admission_id),
    KEY ix_adm_admit_ts (admit_ts),
    KEY ix_adm_dept_admit (department_id, admit_ts),
    KEY ix_adm_patient_admit (patient_id, admit_ts),
    KEY ix_adm_diagnosis (diagnosis_code),
    KEY ix_adm_readmission (readmission_30d),
    CONSTRAINT fk_adm_patient    FOREIGN KEY (patient_id)    REFERENCES dim_patient (patient_id),
    CONSTRAINT fk_adm_department FOREIGN KEY (department_id) REFERENCES dim_department (department_id),
    CONSTRAINT fk_adm_diagnosis  FOREIGN KEY (diagnosis_code) REFERENCES dim_diagnosis (diagnosis_code),
    CONSTRAINT chk_adm_discharge CHECK (discharge_ts IS NULL OR discharge_ts > admit_ts)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------------
-- Fact: emergency department encounters
-- ---------------------------------------------------------------------------
CREATE TABLE fact_ed_visit (
    ed_visit_id  BIGINT UNSIGNED  NOT NULL,
    patient_id   INT UNSIGNED     NOT NULL,
    arrival_ts   DATETIME         NOT NULL,
    triage_level TINYINT UNSIGNED NOT NULL COMMENT '1 = immediate .. 5 = non-urgent',
    arrival_mode ENUM('Walk-in', 'Ambulance', 'Referral') NOT NULL,
    first_seen_ts DATETIME        NULL COMMENT 'Time clinician first assessed patient',
    departure_ts  DATETIME        NULL,
    disposition   ENUM('Admitted', 'Discharged', 'LWBS', 'Transferred', 'Died') NOT NULL,
    admission_id  BIGINT UNSIGNED NULL COMMENT 'Populated when disposition = Admitted',
    wait_minutes  INT GENERATED ALWAYS AS
        (TIMESTAMPDIFF(MINUTE, arrival_ts, first_seen_ts)) STORED,
    visit_minutes INT GENERATED ALWAYS AS
        (TIMESTAMPDIFF(MINUTE, arrival_ts, departure_ts)) STORED,
    PRIMARY KEY (ed_visit_id),
    UNIQUE KEY uq_ed_admission (admission_id),
    KEY ix_ed_arrival (arrival_ts),
    KEY ix_ed_patient (patient_id, arrival_ts),
    KEY ix_ed_triage (triage_level),
    CONSTRAINT fk_ed_patient   FOREIGN KEY (patient_id)   REFERENCES dim_patient (patient_id),
    CONSTRAINT fk_ed_admission FOREIGN KEY (admission_id) REFERENCES fact_admission (admission_id),
    CONSTRAINT chk_ed_triage CHECK (triage_level BETWEEN 1 AND 5)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------------
-- Fact: claims / revenue cycle
-- ---------------------------------------------------------------------------
CREATE TABLE fact_billing (
    claim_id        BIGINT UNSIGNED NOT NULL,
    admission_id    BIGINT UNSIGNED NOT NULL,
    payer           VARCHAR(40)     NOT NULL,
    billed_amount   DECIMAL(12, 2)  NOT NULL COMMENT 'NGN',
    allowed_amount  DECIMAL(12, 2)  NOT NULL COMMENT 'Contracted / reimbursable NGN',
    paid_amount     DECIMAL(12, 2)  NOT NULL COMMENT 'Collected NGN',
    cost_amount     DECIMAL(12, 2)  NOT NULL COMMENT 'Fully-loaded cost NGN',
    denied          TINYINT(1)      NOT NULL DEFAULT 0,
    submitted_date  DATE            NOT NULL,
    paid_date       DATE            NULL,
    days_to_payment INT GENERATED ALWAYS AS (DATEDIFF(paid_date, submitted_date)) STORED,
    PRIMARY KEY (claim_id),
    UNIQUE KEY uq_billing_admission (admission_id),
    KEY ix_billing_payer (payer),
    KEY ix_billing_submitted (submitted_date),
    CONSTRAINT fk_billing_admission FOREIGN KEY (admission_id) REFERENCES fact_admission (admission_id),
    CONSTRAINT chk_billing_amounts CHECK (allowed_amount >= 0 AND paid_amount >= 0 AND cost_amount >= 0)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------------
-- Fact: daily bed census (department x day)
-- ---------------------------------------------------------------------------
CREATE TABLE fact_census (
    census_date      DATE              NOT NULL,
    department_id    TINYINT UNSIGNED  NOT NULL,
    beds_staffed     SMALLINT UNSIGNED NOT NULL,
    beds_occupied    SMALLINT UNSIGNED NOT NULL,
    nurses_on_shift  SMALLINT UNSIGNED NOT NULL,
    admissions_count SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    discharges_count SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    occupancy_rate   DECIMAL(5, 4) GENERATED ALWAYS AS
        (CASE WHEN beds_staffed = 0 THEN 0 ELSE beds_occupied / beds_staffed END) STORED,
    PRIMARY KEY (census_date, department_id),
    KEY ix_census_department (department_id, census_date),
    CONSTRAINT fk_census_department FOREIGN KEY (department_id) REFERENCES dim_department (department_id),
    CONSTRAINT chk_census_occupied CHECK (beds_occupied >= 0)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci;
