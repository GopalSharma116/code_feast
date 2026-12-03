from pathlib import Path

from codefeast.adapters import parse_aus, parse_flatfile, parse_ind, parse_usa

DATA = Path(__file__).resolve().parents[1] / "data"


def test_parse_aus_catches_null_literal_and_invalid_date():
    rows = list(parse_aus(DATA / "raw_sources" / "AUS.xlsx"))
    assert len(rows) == 3
    assert all(r.member_id.startswith("AUS-") for r in rows)
    assert all(r.source_country == "AUS" for r in rows)

    by_name = {r.member_name: r for r in rows}
    assert by_name["Mike"].dob == "NULL"
    assert by_name["Jonnathan"].enrollment_date == "2021-13-13"
    assert by_name["Cristina"].dob is not None


def test_parse_usa_has_no_dob_column_and_compact_dates():
    rows = list(parse_usa(DATA / "raw_sources" / "USA.xlsx"))
    assert len(rows) == 3
    assert all(r.dob is None for r in rows)
    assert all(r.member_id.startswith("USA-") for r in rows)
    by_name = {r.member_name: r for r in rows}
    assert by_name["Sam"].enrollment_date == "6152022"


def test_parse_ind_carries_member_type():
    rows = list(parse_ind(DATA / "raw_sources" / "IND.xlsx"))
    assert len(rows) == 3
    assert all(r.member_id.startswith("IND-") for r in rows)
    by_name = {r.member_name: r for r in rows}
    assert by_name["Rahul"].member_type == "C"
    assert by_name["Vikas"].member_type == "I"


def test_parse_flatfile_reads_header_driven_columns():
    rows = list(parse_flatfile(DATA / "flatfile" / "sample_feed_20240115.txt"))
    assert len(rows) == 5
    elena = next(r for r in rows if r.member_name == "Elena")
    assert elena.country == "USA"
    assert all(r.row_error is None for r in rows)


def test_parse_flatfile_later_feed_shows_elena_moved_to_au():
    rows = list(parse_flatfile(DATA / "flatfile" / "sample_feed_20250601.txt"))
    assert len(rows) == 1
    assert rows[0].member_name == "Elena"
    assert rows[0].country == "AU"


def test_parse_flatfile_flags_column_count_mismatch(tmp_path):
    bad = tmp_path / "bad.txt"
    bad.write_text(
        "|H|Member_Name|Member_Id|Country\n"
        "|D|Elena|223457|USA|EXTRA\n",
        encoding="utf-8",
    )
    rows = list(parse_flatfile(bad))
    assert len(rows) == 1
    assert rows[0].row_error is not None
    assert "column_count_mismatch" in rows[0].row_error
