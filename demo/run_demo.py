"""End-to-end demo: runs the real sample data through every layer of the
pipeline -- raw landing, staging (Age/Stale_Member), per-country split with
latest-record-wins, redemption flatten + member-country join, and the
validation suite -- and prints a summary at each stage.

Run from the repo root:

    python demo/run_demo.py
"""
from __future__ import annotations

import datetime as _dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from codefeast.adapters import parse_aus, parse_flatfile, parse_ind, parse_usa
from codefeast.redemptions import flatten_redemption_feed, join_to_member_country
from codefeast.split import apply_batch
from codefeast.staging import stage_records
from codefeast.validate import validate_batch

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

# The sample data spans 2010-2025; picking a fixed as_of date in that range
# (rather than the real "today") keeps Age and Stale_Member meaningful
# relative to the data instead of marking everything decades stale.
AS_OF = _dt.date(2025, 6, 1)


def _section(title: str) -> None:
    print(f"\n=== {title} ===")


def main() -> None:
    _section("1. Raw landing")
    legacy_raws = (
        list(parse_aus(DATA / "raw_sources" / "AUS.xlsx"))
        + list(parse_usa(DATA / "raw_sources" / "USA.xlsx"))
        + list(parse_ind(DATA / "raw_sources" / "IND.xlsx"))
    )
    day1_raws = list(parse_flatfile(DATA / "flatfile" / "sample_feed_20240115.txt"))
    day2_raws = list(parse_flatfile(DATA / "flatfile" / "sample_feed_20250601.txt"))
    print(f"legacy adapters (AUS+USA+IND): {len(legacy_raws)} rows landed")
    print(f"flat file 2024-01-15:          {len(day1_raws)} rows landed")
    print(f"flat file 2025-06-01:          {len(day2_raws)} rows landed")

    _section("2. Staging (Age / Stale_Member derived, as_of = {})".format(AS_OF))
    legacy_staged = stage_records(legacy_raws, as_of=AS_OF)
    day1_staged = stage_records(day1_raws, as_of=AS_OF)
    day2_staged = stage_records(day2_raws, as_of=AS_OF)
    all_staged = legacy_staged + day1_staged + day2_staged
    valid_count = sum(1 for m in all_staged if m.is_valid)
    print(f"staged rows: {len(all_staged)} total, {valid_count} valid, "
          f"{len(all_staged) - valid_count} flagged invalid")
    for m in legacy_staged:
        print(f"  {m.member_id:10} age={str(m.age):5} stale={m.stale_member} "
              f"dq_flags={m.dq_flags}")

    _section("3. Split into per-country target tables (latest record wins)")
    state = apply_batch(legacy_staged).state
    result_day1 = apply_batch(day1_staged, state=state)
    state = result_day1.state
    result_day2 = apply_batch(day2_staged, state=state)
    state = result_day2.state

    for country, rows in sorted(state.target_tables.items()):
        ids = ", ".join(r.member_id for r in rows)
        print(f"  TABLE_{country}: {len(rows)} member(s) -> {ids}")
    if result_day2.moved_members:
        print("  country moves detected on 2025-06-01 batch:")
        for mv in result_day2.moved_members:
            print(f"    {mv.member_name} ({mv.member_id}): {mv.from_country} -> {mv.to_country}")

    _section("4. Redemption feed: flatten + join to member country")
    with (DATA / "redemptions" / "sample_redemptions_20240115.json").open(encoding="utf-8") as f:
        feed = json.load(f)
    flat = flatten_redemption_feed(feed, source_file="sample_redemptions_20240115.json")
    joined = join_to_member_country(flat, state.member_country_index)
    for r in joined:
        label = r.country if not r.is_orphan else "ORPHAN (no member profile)"
        print(f"  txn {r.txn_id}: member {r.member_id} -> {label}, "
              f"{r.miles_redeemed} miles, {r.status}")

    _section("5. Validation report")
    # Uniqueness is checked per daily batch, not across the whole run's
    # history -- the same member legitimately reappears in both the
    # 2024-01-15 and 2025-06-01 feeds (that's the country-move case above),
    # which isn't a duplicate within either day's own feed.
    report = validate_batch(legacy_staged)
    report.issues += validate_batch(day1_staged, joined).issues
    report.issues += validate_batch(day2_staged).issues
    if not report.issues:
        print("  no issues found")
    else:
        by_rule: dict = {}
        for issue in report.issues:
            by_rule.setdefault(issue.rule, []).append(issue)
        for rule, issues in sorted(by_rule.items()):
            print(f"  [{rule}] {len(issues)} issue(s)")
            for issue in issues:
                print(f"    member={issue.member_id}: {issue.detail}")


if __name__ == "__main__":
    main()
