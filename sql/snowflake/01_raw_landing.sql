-- =============================================================================
-- Raw / Landing layer
--
-- Schema-on-read: every column is a STRING, exactly as received. Ingestion must
-- never fail because of a bad date, a stray 'NULL' literal, or a value that
-- doesn't fit an expected type -- those are staging's problem, not landing's.
-- Provenance columns (source_file, source_country, ingested_at, record_type)
-- let every row be traced back to the file and adapter that produced it.
-- =============================================================================

CREATE DATABASE IF NOT EXISTS SKYPOINTS;
CREATE SCHEMA IF NOT EXISTS SKYPOINTS.RAW;

-- One row per Detail ("D") record from the daily member flat file, OR per
-- member row produced by a per-country source adapter (AUS/USA/IND legacy
-- extracts) after it has been mapped onto this same canonical column set.
CREATE TABLE IF NOT EXISTS SKYPOINTS.RAW.MEMBER_LANDING (
    member_name          STRING,
    member_id            STRING,   -- globally unique for the canonical flat file;
                                    -- "<COUNTRY>-<raw_id>" for legacy per-country
                                    -- adapters whose raw ids collide (see README)
    enrollment_date       STRING,  -- unparsed; staging casts with the shared
    last_flight_date      STRING,  -- messy-date parser (dates.py / TRY_TO_DATE)
    tier_code             STRING,
    agent_name            STRING,
    state                 STRING,
    country               STRING,  -- may be NULL for legacy per-country sources;
                                    -- staging backfills it from source_country
    post_code             STRING,
    dob                   STRING,
    is_active              STRING,
    member_type            STRING, -- additive: IND source's "Individual or
                                    -- Corporate" flag; NULL for every other source
    record_type            STRING, -- 'H' or 'D' for the canonical flat file;
                                    -- 'ADAPTER' for rows produced by a source adapter
    source_system          STRING, -- 'FLATFILE' | 'AUS_LEGACY' | 'USA_LEGACY' | 'IND_LEGACY'
    source_country         STRING, -- adapter's own country tag, independent of the
                                    -- `country` column (which may be absent/garbled)
    source_file            STRING,
    source_line_number      INT,
    raw_record              STRING, -- full original raw line/row, for audit
    row_error                STRING, -- set when a row is structurally broken
                                    -- (e.g. wrong field count for the flat
                                    -- file's header) -- NULL otherwise
    ingested_at             TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

-- One row per member_id per daily JSON feed file. The payload is kept as
-- VARIANT and only flattened downstream (see 05_redemptions_flatten.sql) --
-- landing never inspects or validates the JSON shape.
CREATE TABLE IF NOT EXISTS SKYPOINTS.RAW.REDEMPTION_LANDING (
    member_id       STRING,
    feed_date       STRING,
    raw_json        VARIANT,
    source_file     STRING,
    ingested_at     TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

-- Typical load pattern (external stage omitted -- point PUT/COPY at wherever
-- the daily files land):
--
-- COPY INTO SKYPOINTS.RAW.MEMBER_LANDING (... )
-- FROM @skypoints_stage/flatfile/
-- FILE_FORMAT = (TYPE = CSV FIELD_DELIMITER = '|' SKIP_HEADER = 0)
-- PATTERN = '.*\\.txt';
--
-- COPY INTO SKYPOINTS.RAW.REDEMPTION_LANDING (member_id, feed_date, raw_json, source_file)
-- FROM (
--     SELECT $1:member_id, $1:feed_date, $1, METADATA$FILENAME
--     FROM @skypoints_stage/redemptions/ (FILE_FORMAT => 'JSON_FORMAT')
-- );
