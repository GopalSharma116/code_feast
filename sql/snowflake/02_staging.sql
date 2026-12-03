-- =============================================================================
-- Staging layer
--
-- This is where raw strings get cast to real types, missing/garbled values
-- get flagged (never silently dropped), and the two derived columns the
-- brief asks for -- Age and Stale_Member -- get computed. `country` is
-- backfilled from `source_country` for the legacy per-country adapters,
-- which never carry a Country column of their own.
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS SKYPOINTS.STAGING;

CREATE TABLE IF NOT EXISTS SKYPOINTS.STAGING.MEMBERS (
    member_id            STRING,
    member_name          STRING,
    enrollment_date       DATE,
    last_flight_date       DATE,
    tier_code             STRING,
    agent_name            STRING,
    state                 STRING,
    country               STRING,
    post_code             STRING,
    dob                    DATE,
    is_active              STRING,
    member_type            STRING,

    age                    INT,          -- NULL when dob is missing/invalid
    stale_member             BOOLEAN,    -- NULL when last_flight_date is missing/invalid

    is_valid                BOOLEAN,     -- false if any mandatory field failed
    dq_flags                ARRAY,       -- e.g. ['null_literal:dob', 'missing_last_flight_date']

    source_system            STRING,
    source_file               STRING,
    ingested_at               TIMESTAMP_NTZ
);

-- Example load from RAW.MEMBER_LANDING, Snowflake-flavoured. `country` falls
-- back to source_country for rows the legacy adapters produced (those never
-- populate `country` directly -- see 01_raw_landing.sql). Date parsing uses
-- TRY_TO_DATE so a bad value becomes NULL + a dq_flag rather than failing
-- the whole batch; the source-specific compact/DDMMYYYY formats are resolved
-- upstream, in the Python adapters (dates.py), before they ever reach this
-- table, since Snowflake has no single format mask flexible enough for all
-- three date schemes in one expression.
--
-- INSERT INTO SKYPOINTS.STAGING.MEMBERS
-- SELECT
--     member_id,
--     member_name,
--     TRY_TO_DATE(enrollment_date, 'YYYYMMDD')           AS enrollment_date,
--     TRY_TO_DATE(last_flight_date, 'YYYYMMDD')          AS last_flight_date,
--     tier_code, agent_name, state,
--     COALESCE(country, source_country)                  AS country,
--     post_code,
--     TRY_TO_DATE(dob, 'DDMMYYYY')                        AS dob,
--     is_active, member_type,
--     DATEDIFF(year, TRY_TO_DATE(dob, 'DDMMYYYY'), CURRENT_DATE())
--         - IFF(... birthday not yet occurred this year ..., 1, 0)        AS age,
--     DATEDIFF(day, TRY_TO_DATE(last_flight_date, 'YYYYMMDD'), CURRENT_DATE()) > 90
--                                                          AS stale_member,
--     (member_name IS NOT NULL AND member_id IS NOT NULL
--      AND TRY_TO_DATE(enrollment_date, 'YYYYMMDD') IS NOT NULL)          AS is_valid,
--     ARRAY_CONSTRUCT_COMPACT(
--         IFF(member_id IS NULL, 'missing_member_id', NULL),
--         IFF(last_flight_date IS NULL, 'missing_last_flight_date', NULL)
--     )                                                     AS dq_flags,
--     source_system, source_file, ingested_at
-- FROM SKYPOINTS.RAW.MEMBER_LANDING;
