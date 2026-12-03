-- =============================================================================
-- Split staging into per-country target tables, "latest record wins"
--
-- A member_id can appear more than once in STAGING.MEMBERS over time --
-- including under a different Country, if the member moved. The winner per
-- member is whichever row is most recent (freshest ingested_at, falling back
-- to the most recent Last/Enrollment Date to break same-batch ties). The
-- winner lands in its country's target table; if that's a different country
-- than last time, the member is removed from the country table it just left,
-- so it's only ever live in exactly one.
-- =============================================================================

CREATE OR REPLACE FUNCTION SKYPOINTS.TARGET.COUNTRY_TABLE_NAME(COUNTRY_CODE STRING)
RETURNS STRING
AS
$$
    'SKYPOINTS.TARGET.TABLE_' || REGEXP_REPLACE(UPPER(COUNTRY_CODE), '[^A-Z0-9]', '_')
$$;

CREATE OR REPLACE PROCEDURE SKYPOINTS.TARGET.SP_SPLIT_MEMBERS_BY_COUNTRY()
RETURNS STRING
LANGUAGE SQL
AS
$$
BEGIN
    -- 1. One row per member_id: whichever staging row is most recent wins.
    CREATE OR REPLACE TEMPORARY TABLE SKYPOINTS.STAGING.LATEST_MEMBERS AS
    SELECT *
    FROM SKYPOINTS.STAGING.MEMBERS
    WHERE is_valid
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY member_id
        ORDER BY ingested_at DESC, last_flight_date DESC NULLS LAST,
                 enrollment_date DESC NULLS LAST
    ) = 1;

    -- 2. Make sure every country we're about to write to has a table.
    FOR c IN (SELECT DISTINCT country FROM SKYPOINTS.STAGING.LATEST_MEMBERS)
    DO
        CALL SKYPOINTS.TARGET.SP_ENSURE_COUNTRY_TABLE(:c.country);
    END FOR;

    -- 3. A member lives in exactly one country table. Remove anyone whose
    --    winning country differs from what MEMBER_COUNTRY_INDEX last
    --    recorded, from the table they're leaving, before step 4 (re)inserts
    --    them into the one they're joining.
    FOR mv IN (
        SELECT idx.country AS old_country, lm.member_id AS member_id
        FROM SKYPOINTS.TARGET.MEMBER_COUNTRY_INDEX idx
        JOIN SKYPOINTS.STAGING.LATEST_MEMBERS lm USING (member_id)
        WHERE idx.country <> lm.country
    )
    DO
        EXECUTE IMMEDIATE
            'DELETE FROM ' || SKYPOINTS.TARGET.COUNTRY_TABLE_NAME(:mv.old_country) ||
            ' WHERE member_id = ''' || :mv.member_id || '''';
    END FOR;

    -- 4. MERGE the winning rows into their (now-guaranteed-to-exist) country
    --    tables: update members already present, insert new ones.
    FOR c IN (SELECT DISTINCT country FROM SKYPOINTS.STAGING.LATEST_MEMBERS)
    DO
        EXECUTE IMMEDIATE
            'MERGE INTO ' || SKYPOINTS.TARGET.COUNTRY_TABLE_NAME(:c.country) || ' AS t
             USING (
                 SELECT * FROM SKYPOINTS.STAGING.LATEST_MEMBERS
                 WHERE country = ''' || :c.country || '''
             ) AS s
             ON t.member_id = s.member_id
             WHEN MATCHED THEN UPDATE SET
                 member_name = s.member_name, enrollment_date = s.enrollment_date,
                 last_flight_date = s.last_flight_date, tier_code = s.tier_code,
                 agent_name = s.agent_name, state = s.state, country = s.country,
                 post_code = s.post_code, dob = s.dob, is_active = s.is_active,
                 member_type = s.member_type, age = s.age, stale_member = s.stale_member,
                 source_system = s.source_system, source_file = s.source_file,
                 ingested_at = s.ingested_at
             WHEN NOT MATCHED THEN INSERT (
                 member_id, member_name, enrollment_date, last_flight_date,
                 tier_code, agent_name, state, country, post_code, dob,
                 is_active, member_type, age, stale_member, source_system,
                 source_file, ingested_at
             ) VALUES (
                 s.member_id, s.member_name, s.enrollment_date, s.last_flight_date,
                 s.tier_code, s.agent_name, s.state, s.country, s.post_code, s.dob,
                 s.is_active, s.member_type, s.age, s.stale_member, s.source_system,
                 s.source_file, s.ingested_at
             )';
    END FOR;

    -- 5. Record each member's current country so the next run can detect
    --    the next move.
    MERGE INTO SKYPOINTS.TARGET.MEMBER_COUNTRY_INDEX AS idx
    USING SKYPOINTS.STAGING.LATEST_MEMBERS AS lm
    ON idx.member_id = lm.member_id
    WHEN MATCHED THEN UPDATE SET country = lm.country, updated_at = CURRENT_TIMESTAMP()
    WHEN NOT MATCHED THEN INSERT (member_id, country, updated_at)
        VALUES (lm.member_id, lm.country, CURRENT_TIMESTAMP());

    RETURN 'split complete';
END;
$$;
