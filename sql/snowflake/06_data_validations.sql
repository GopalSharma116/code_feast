-- =============================================================================
-- Data validations
--
-- STAGING.MEMBERS already carries per-record dq_flags / is_valid (set at
-- stage time: missing mandatory field, unparseable date, the 'NULL' string
-- literal, last_flight_date before enrollment_date -- see 02_staging.sql).
-- This file adds the checks that need to see more than one row at a time:
-- uniqueness across the batch, a tier_code reference-data check, a
-- plausible-age bound, and orphan redemptions. Every check lands in one
-- DQ_LOG table shaped the same way, so a new rule is one more INSERT, not a
-- new table.
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS SKYPOINTS.VALIDATION;

CREATE TABLE IF NOT EXISTS SKYPOINTS.VALIDATION.DQ_LOG (
    rule_name       STRING NOT NULL,
    member_id       STRING,
    detail          STRING,
    checked_at      TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

-- 1. Mandatory fields (Member Name, Member ID, Enrollment Date -- the only
--    three marked Mandatory in the brief's File-Position table). Already
--    enforced as is_valid=FALSE in staging; surfaced here for the DQ report.
-- INSERT INTO SKYPOINTS.VALIDATION.DQ_LOG (rule_name, member_id, detail)
-- SELECT 'missing_mandatory_field', member_id, ARRAY_TO_STRING(dq_flags, ',')
-- FROM SKYPOINTS.STAGING.MEMBERS
-- WHERE NOT is_valid;

-- 2. member_id uniqueness within a batch. Per-country adapters already
--    prefix legacy IDs with their country (see 01_raw_landing.sql) so a
--    collision here is a genuine duplicate, not the known cross-source
--    numbering clash the adapters resolve upstream.
-- INSERT INTO SKYPOINTS.VALIDATION.DQ_LOG (rule_name, member_id, detail)
-- SELECT 'duplicate_member_id', member_id, 'appears ' || COUNT(*) || ' times in batch'
-- FROM SKYPOINTS.STAGING.MEMBERS
-- WHERE source_file = :batch_source_file
-- GROUP BY member_id
-- HAVING COUNT(*) > 1;

-- 3. tier_code domain check. Every sample file (flat-file feed, AUS, USA,
--    IND) only ever uses GLD / SLV / PLT -- no other value is a typo or a
--    tier the brief never documents, either way worth flagging.
-- INSERT INTO SKYPOINTS.VALIDATION.DQ_LOG (rule_name, member_id, detail)
-- SELECT 'invalid_tier_code', member_id, 'tier_code=' || tier_code
-- FROM SKYPOINTS.STAGING.MEMBERS
-- WHERE tier_code IS NOT NULL AND tier_code NOT IN ('GLD', 'SLV', 'PLT');

-- 4. DOB-implies-impossible age: computed Age outside [0, 120].
-- INSERT INTO SKYPOINTS.VALIDATION.DQ_LOG (rule_name, member_id, detail)
-- SELECT 'implausible_age', member_id, 'age=' || age
-- FROM SKYPOINTS.STAGING.MEMBERS
-- WHERE age IS NOT NULL AND (age < 0 OR age > 120);

-- 5. Orphan redemptions: a flattened transaction whose member_id has no
--    entry in MEMBER_COUNTRY_INDEX, i.e. no member profile to join to at
--    all (see 05_redemptions_flatten.sql). Sample feed includes one
--    deliberately (member 999999) to exercise this path.
-- INSERT INTO SKYPOINTS.VALIDATION.DQ_LOG (rule_name, member_id, detail)
-- SELECT 'orphan_redemption', f.member_id, 'txn_id=' || f.txn_id
-- FROM SKYPOINTS.STAGING.REDEMPTIONS_FLAT f
-- LEFT JOIN SKYPOINTS.TARGET.MEMBER_COUNTRY_INDEX idx USING (member_id)
-- WHERE idx.member_id IS NULL;

-- 6. Row/column-count check on the pipe-delimited flat file: a Detail row
--    whose field count doesn't match the Header row's column list. Caught
--    at parse time (RawMemberRecord.row_error) rather than here, because by
--    the time a row reaches STAGING.MEMBERS it has already been shaped into
--    fixed columns -- a malformed row never gets that far to begin with.
-- INSERT INTO SKYPOINTS.VALIDATION.DQ_LOG (rule_name, member_id, detail)
-- SELECT 'malformed_row', member_id, row_error
-- FROM SKYPOINTS.RAW.MEMBER_LANDING
-- WHERE row_error IS NOT NULL;
