-- =============================================================================
-- Flatten the JSON redemption feed, and join it back to member profile data
--
-- RAW.REDEMPTION_LANDING keeps the payload as VARIANT, untouched. This
-- flattens it into one row per transaction, then joins through
-- TARGET.MEMBER_COUNTRY_INDEX (member_id -> country) to find which country
-- table actually holds that member, rather than joining the redemption feed
-- against every TABLE_<country> in turn. At billions-of-rows-a-day scale,
-- a single indexed lookup beats an N-way fan-out join, and it keeps the
-- join logic correct even as new countries appear over time.
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS SKYPOINTS.STAGING;

CREATE TABLE IF NOT EXISTS SKYPOINTS.STAGING.REDEMPTIONS_FLAT (
    member_id          STRING,
    feed_date          DATE,
    txn_id             STRING,
    txn_date           DATE,
    partner            STRING,
    miles_redeemed     INT,
    status             STRING,
    source_file        STRING,
    ingested_at        TIMESTAMP_NTZ
);

-- One LATERAL FLATTEN turns the nested `redemptions` array into one row per
-- transaction; TRY_TO_DATE never fails the whole feed on one bad date.
--
-- INSERT INTO SKYPOINTS.STAGING.REDEMPTIONS_FLAT
-- SELECT
--     r.member_id,
--     TRY_TO_DATE(r.feed_date, 'YYYYMMDD')                       AS feed_date,
--     txn.value:txn_id::STRING                                   AS txn_id,
--     TRY_TO_DATE(txn.value:txn_date::STRING, 'YYYYMMDD')         AS txn_date,
--     txn.value:partner::STRING                                  AS partner,
--     txn.value:miles_redeemed::INT                               AS miles_redeemed,
--     txn.value:status::STRING                                   AS status,
--     r.source_file,
--     r.ingested_at
-- FROM SKYPOINTS.RAW.REDEMPTION_LANDING r,
--      LATERAL FLATTEN(input => r.raw_json:redemptions) txn;

-- Joining back to member profile data: resolve country via the index (one
-- indexed lookup), then join into that specific country table. Driven by
-- dynamic SQL in practice since the table name depends on the row; shown
-- here as the logical join for a single country, USA, for clarity. An
-- unresolvable member_id (no entry in MEMBER_COUNTRY_INDEX) is a true
-- orphan transaction -- surfaced by 06_data_validations.sql, not silently
-- dropped.
--
-- SELECT
--     f.*, idx.country, m.member_name, m.tier_code
-- FROM SKYPOINTS.STAGING.REDEMPTIONS_FLAT f
-- JOIN SKYPOINTS.TARGET.MEMBER_COUNTRY_INDEX idx USING (member_id)
-- JOIN SKYPOINTS.TARGET.TABLE_USA m
--   ON m.member_id = f.member_id AND idx.country = 'USA';
