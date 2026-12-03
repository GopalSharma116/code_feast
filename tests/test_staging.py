import datetime as dt

from codefeast.raw_record import RawMemberRecord
from codefeast.staging import compute_age, compute_stale_member, stage_record

AS_OF = dt.date(2024, 1, 15)


def _flatfile_row(**overrides) -> RawMemberRecord:
    base = dict(
        member_name="Elena",
        member_id="223457",
        enrollment_date="20101012",
        last_flight_date="20121013",
        tier_code="GLD",
        agent_name="Sam",
        state="CA",
        country="USA",
        dob="03051985",
        is_active="A",
        record_type="D",
        source_system="FLATFILE",
        source_file="sample_feed_20240115.txt",
    )
    base.update(overrides)
    return RawMemberRecord(**base)


def test_compute_age_handles_birthday_not_yet_reached():
    assert compute_age(dt.date(1985, 5, 3), AS_OF) == 38  # birthday not reached in Jan
    assert compute_age(dt.date(1985, 1, 1), AS_OF) == 39  # birthday already passed
    assert compute_age(None, AS_OF) is None


def test_compute_stale_member_threshold():
    assert compute_stale_member(dt.date(2023, 10, 1), AS_OF) is True   # >90 days
    assert compute_stale_member(dt.date(2024, 1, 1), AS_OF) is False   # <90 days
    assert compute_stale_member(None, AS_OF) is None


def test_stage_record_flatfile_happy_path():
    staged = stage_record(_flatfile_row(), as_of=AS_OF)
    assert staged.dob == dt.date(1985, 5, 3)
    assert staged.enrollment_date == dt.date(2010, 10, 12)
    assert staged.age == 38
    assert staged.stale_member is True  # last flight 2012-10-13, long stale
    assert staged.is_valid is True
    assert staged.dq_flags == []


def test_stage_record_aus_null_literal_and_invalid_date_are_flagged_not_fatal():
    row = RawMemberRecord(
        member_name="Mike",
        member_id="AUS-1",
        enrollment_date="2022-05-11",
        last_flight_date="2022-08-01",
        tier_code="PLT",
        dob="NULL",
        source_system="AUS_LEGACY",
        source_country="AUS",
        source_file="AUS.xlsx",
    )
    staged = stage_record(row, as_of=AS_OF)
    assert staged.dob is None
    assert staged.age is None
    assert staged.is_valid is True  # dob isn't mandatory
    assert "null_literal:dob" in staged.dq_flags
    assert staged.country == "AUS"  # backfilled from source_country

    row2 = RawMemberRecord(
        member_name="Jonnathan",
        member_id="AUS-2",
        enrollment_date="2021-13-13",
        last_flight_date="2022-01-05",
        source_system="AUS_LEGACY",
        source_country="AUS",
        source_file="AUS.xlsx",
    )
    staged2 = stage_record(row2, as_of=AS_OF)
    assert staged2.enrollment_date is None
    assert any(f.startswith("invalid_date:") and f.endswith("enrollment_date") for f in staged2.dq_flags)
    assert staged2.is_valid is False  # enrollment_date IS mandatory


def test_stage_record_usa_missing_dob_is_a_warning_not_a_failure():
    row = RawMemberRecord(
        member_name="Sam",
        member_id="USA-1",
        enrollment_date="6152022",
        last_flight_date="8202022",
        tier_code="PLT",
        dob=None,
        source_system="USA_LEGACY",
        source_country="USA",
        source_file="USA.xlsx",
    )
    staged = stage_record(row, as_of=AS_OF)
    assert staged.age is None
    assert staged.is_valid is True
    assert "dob_unavailable_for_source" in staged.dq_flags
    assert staged.enrollment_date == dt.date(2022, 6, 15)


def test_stage_record_flags_flight_before_enrollment():
    row = _flatfile_row(enrollment_date="20240601", last_flight_date="20240101")
    staged = stage_record(row, as_of=dt.date(2024, 7, 1))
    assert "last_flight_before_enrollment" in staged.dq_flags


def test_stage_record_mandatory_field_missing_is_invalid():
    row = _flatfile_row(member_id=None)
    staged = stage_record(row, as_of=AS_OF)
    assert staged.is_valid is False
    assert "missing_member_id" in staged.dq_flags


def test_stage_record_propagates_row_error_and_marks_invalid():
    row = _flatfile_row(row_error="column_count_mismatch: expected 10, got 11")
    staged = stage_record(row, as_of=AS_OF)
    assert staged.is_valid is False
    assert "column_count_mismatch: expected 10, got 11" in staged.dq_flags
