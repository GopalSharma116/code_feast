-- =============================================================================
-- Target (country) tables
--
-- "All members related to India will go to Table_India, and so on for each
-- country" -- read literally, new countries can show up at any time, so
-- target tables are created on demand from a template rather than hand-
-- written per country. A thin MEMBER_COUNTRY_INDEX avoids having to fan a
-- redemption lookup out across every country table (see 05, and billions-
-- of-records-a-day in the problem statement).
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS SKYPOINTS.TARGET;

CREATE TABLE IF NOT EXISTS SKYPOINTS.TARGET.TABLE_TEMPLATE (
    member_id          STRING NOT NULL,
    member_name        STRING,
    enrollment_date     DATE,
    last_flight_date     DATE,
    tier_code           STRING,
    agent_name          STRING,
    state               STRING,
    country             STRING,
    post_code           STRING,
    dob                  DATE,
    is_active            STRING,
    member_type          STRING,
    age                  INT,
    stale_member         BOOLEAN,
    source_system         STRING,
    source_file            STRING,
    ingested_at             TIMESTAMP_NTZ,
    PRIMARY KEY (member_id)
);

CREATE TABLE IF NOT EXISTS SKYPOINTS.TARGET.MEMBER_COUNTRY_INDEX (
    member_id       STRING NOT NULL,
    country         STRING NOT NULL,
    updated_at      TIMESTAMP_NTZ,
    PRIMARY KEY (member_id)
);

CREATE OR REPLACE PROCEDURE SKYPOINTS.TARGET.SP_ENSURE_COUNTRY_TABLE(COUNTRY_CODE STRING)
RETURNS STRING
LANGUAGE SQL
AS
$$
DECLARE
    table_name STRING;
BEGIN
    table_name := 'SKYPOINTS.TARGET.TABLE_' || REGEXP_REPLACE(UPPER(COUNTRY_CODE), '[^A-Z0-9]', '_');
    EXECUTE IMMEDIATE
        'CREATE TABLE IF NOT EXISTS ' || table_name ||
        ' LIKE SKYPOINTS.TARGET.TABLE_TEMPLATE';
    RETURN table_name;
END;
$$;

-- Example (also exercised by the Python pipeline/demo against the same
-- sample data): TABLE_USA, TABLE_IND, TABLE_AUS, TABLE_PHIL, TABLE_CAN all
-- come from calling the procedure, not from hand-written DDL per country.
-- CALL SKYPOINTS.TARGET.SP_ENSURE_COUNTRY_TABLE('USA');
-- CALL SKYPOINTS.TARGET.SP_ENSURE_COUNTRY_TABLE('IND');
-- CALL SKYPOINTS.TARGET.SP_ENSURE_COUNTRY_TABLE('AUS');
