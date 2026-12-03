import datetime as dt

from codefeast.dates import (
    parse_dob_ddmmyyyy,
    parse_iso_or_yyyymmdd,
    parse_usa_compact,
    to_canonical_string,
)


def test_parse_iso_or_yyyymmdd_canonical_flatfile_format():
    assert parse_iso_or_yyyymmdd("20101012").value == dt.date(2010, 10, 12)


def test_parse_iso_or_yyyymmdd_rejects_invalid_date_without_crashing():
    parsed = parse_iso_or_yyyymmdd("2021-13-13")
    assert not parsed.ok
    assert parsed.error is not None and "invalid_date" in parsed.error


def test_parse_iso_or_yyyymmdd_null_literal():
    parsed = parse_iso_or_yyyymmdd("NULL")
    assert parsed.value is None
    assert parsed.error == "null_literal"


def test_parse_iso_or_yyyymmdd_passthrough_datetime():
    parsed = parse_iso_or_yyyymmdd(dt.datetime(2022, 5, 11))
    assert parsed.value == dt.date(2022, 5, 11)


def test_parse_dob_ddmmyyyy_sample_value():
    # 03051985 only makes sense as 03-May-1985 (DDMMYYYY); see dates.py docstring
    assert parse_dob_ddmmyyyy("03051985").value == dt.date(1985, 5, 3)


def test_parse_usa_compact_unambiguous_single_digit_month():
    # 61 is not a valid month, so M(6)-DD(15) is the only valid reading
    assert parse_usa_compact("6152022").value == dt.date(2022, 6, 15)
    assert parse_usa_compact("8202022").value == dt.date(2022, 8, 20)


def test_parse_usa_compact_two_digit_month():
    assert parse_usa_compact("12282021").value == dt.date(2021, 12, 28)
    assert parse_usa_compact("12302021").value == dt.date(2021, 12, 30)


def test_parse_usa_compact_resolves_ambiguous_7_digit_consistently():
    # 1052022 could be Jan-5-2022 (M-DD) or Oct-5-2022 (MM-D); the single-digit
    # -month reading is applied consistently -- see dates.py docstring.
    assert parse_usa_compact("1052022").value == dt.date(2022, 1, 5)


def test_to_canonical_string_preserves_null_literal_and_invalid_text():
    assert to_canonical_string("NULL") == "NULL"
    assert to_canonical_string("2021-13-13") == "2021-13-13"
    assert to_canonical_string(dt.datetime(2022, 5, 11)) == "2022-05-11"
    assert to_canonical_string(None) is None
