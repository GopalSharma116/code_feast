import datetime as dt
from pathlib import Path

from codefeast.adapters import parse_aus
from codefeast.redemptions import FlatRedemption
from codefeast.staging import StagedMember, stage_records
from codefeast.validate import (
    check_member_id_uniqueness,
    check_orphan_redemptions,
    check_per_record_dq_flags,
    check_plausible_age,
    check_tier_code_domain,
    validate_batch,
)

AUS_PATH = Path("data/raw_sources/AUS.xlsx")


def _member(member_id, **overrides) -> StagedMember:
    base = dict(
        member_id=member_id,
        member_name=f"Member-{member_id}",
        enrollment_date=dt.date(2020, 1, 1),
        last_flight_date=None,
        tier_code="GLD",
        agent_name=None,
        state=None,
        country="USA",
        post_code=None,
        dob=None,
        is_active="A",
        member_type=None,
        age=None,
        stale_member=None,
        is_valid=True,
        dq_flags=[],
        source_system="FLATFILE",
        source_file="x.txt",
        ingested_at=dt.datetime.now(dt.timezone.utc),
    )
    base.update(overrides)
    return StagedMember(**base)


def test_check_per_record_dq_flags_surfaces_staging_flags():
    members = [_member("1", dq_flags=["missing_country"]), _member("2", dq_flags=[])]
    issues = check_per_record_dq_flags(members)
    assert len(issues) == 1
    assert issues[0].rule == "missing_country"
    assert issues[0].member_id == "1"


def test_check_member_id_uniqueness_flags_duplicates_only():
    members = [_member("1"), _member("1"), _member("2")]
    issues = check_member_id_uniqueness(members)
    assert len(issues) == 1
    assert issues[0].member_id == "1"
    assert "2 times" in issues[0].detail


def test_check_tier_code_domain_flags_unknown_codes():
    members = [_member("1", tier_code="GLD"), _member("2", tier_code="BRONZE")]
    issues = check_tier_code_domain(members)
    assert len(issues) == 1
    assert issues[0].member_id == "2"


def test_check_plausible_age_flags_out_of_range():
    members = [_member("1", age=40), _member("2", age=-3), _member("3", age=150)]
    issues = check_plausible_age(members)
    assert {i.member_id for i in issues} == {"2", "3"}


def test_check_orphan_redemptions_flags_only_orphans():
    redemptions = [
        FlatRedemption(
            member_id="1", feed_date=None, txn_id="T1", txn_date=None,
            partner=None, miles_redeemed=None, status=None, source_file="x",
            country="USA", is_orphan=False,
        ),
        FlatRedemption(
            member_id="999999", feed_date=None, txn_id="T2", txn_date=None,
            partner=None, miles_redeemed=None, status=None, source_file="x",
            country=None, is_orphan=True,
        ),
    ]
    issues = check_orphan_redemptions(redemptions)
    assert len(issues) == 1
    assert issues[0].member_id == "999999"


def test_validate_batch_combines_member_and_redemption_rules():
    members = [_member("1"), _member("1")]
    redemptions = [
        FlatRedemption(
            member_id="999999", feed_date=None, txn_id="T2", txn_date=None,
            partner=None, miles_redeemed=None, status=None, source_file="x",
            country=None, is_orphan=True,
        )
    ]
    report = validate_batch(members, redemptions)
    assert report.by_rule("duplicate_member_id")
    assert report.by_rule("orphan_redemption")


def test_validate_batch_against_real_aus_sample_catches_known_issues():
    # AUS.xlsx contains both the 'NULL' string literal (Mike's DOB) and an
    # outright invalid date ('2021-13-13', Jonnathan's enrollment date) --
    # real data-quality issues the whole pipeline is built to catch, not
    # synthetic test fixtures.
    raws = list(parse_aus(AUS_PATH))
    members = stage_records(raws)
    report = validate_batch(members)

    null_literal_issues = report.by_rule("null_literal")
    invalid_date_issues = report.by_rule("invalid_date")
    assert any(i.member_id == "AUS-1" for i in null_literal_issues)
    assert any(i.member_id == "AUS-2" for i in invalid_date_issues)
