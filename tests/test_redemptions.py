import datetime as dt
import json
from pathlib import Path

from codefeast.redemptions import flatten_redemption_feed, join_to_member_country

SAMPLE_PATH = Path("data/redemptions/sample_redemptions_20240115.json")


def _load_sample():
    with SAMPLE_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def test_flatten_redemption_feed_produces_one_row_per_transaction():
    rows = flatten_redemption_feed(_load_sample(), source_file=str(SAMPLE_PATH))
    # 2 + 1 + 1 transactions across 3 members
    assert len(rows) == 4
    assert rows[0].member_id == "223457"
    assert rows[0].feed_date == dt.date(2024, 1, 15)
    assert rows[0].txn_id == "RX10091"
    assert rows[0].txn_date == dt.date(2024, 1, 10)
    assert rows[0].partner == "AeroLink"
    assert rows[0].miles_redeemed == 12000
    assert rows[0].status == "COMPLETED"


def test_flatten_preserves_member_grouping():
    rows = flatten_redemption_feed(_load_sample())
    by_member = {}
    for r in rows:
        by_member.setdefault(r.member_id, []).append(r.txn_id)
    assert by_member["223457"] == ["RX10091", "RX10092"]
    assert by_member["223458"] == ["RX10093"]
    assert by_member["999999"] == ["RX10094"]


def test_join_to_member_country_resolves_known_members():
    rows = flatten_redemption_feed(_load_sample())
    index = {"223457": "AU", "223458": "USA"}
    joined = join_to_member_country(rows, index)

    resolved = {r.member_id: r for r in joined}
    assert resolved["223457"].country == "AU"
    assert resolved["223457"].is_orphan is False
    assert resolved["223458"].country == "USA"
    assert resolved["223458"].is_orphan is False


def test_join_to_member_country_flags_orphan_transaction():
    # member 999999 appears in the sample redemption feed but never in any
    # member profile -- deliberately included to exercise this path.
    rows = flatten_redemption_feed(_load_sample())
    index = {"223457": "AU", "223458": "USA"}
    joined = join_to_member_country(rows, index)

    orphan = next(r for r in joined if r.member_id == "999999")
    assert orphan.country is None
    assert orphan.is_orphan is True


def test_join_to_member_country_empty_index_flags_everyone_orphan():
    rows = flatten_redemption_feed(_load_sample())
    joined = join_to_member_country(rows, {})
    assert all(r.is_orphan for r in joined)
