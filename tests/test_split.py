import datetime as dt

from codefeast.staging import StagedMember
from codefeast.split import MemberMove, apply_batch


def _member(member_id, country, ingested_at, last_flight_date=None, **overrides) -> StagedMember:
    base = dict(
        member_id=member_id,
        member_name=f"Member-{member_id}",
        enrollment_date=dt.date(2020, 1, 1),
        last_flight_date=last_flight_date,
        tier_code="GLD",
        agent_name=None,
        state=None,
        country=country,
        post_code=None,
        dob=None,
        is_active="A",
        member_type=None,
        age=None,
        stale_member=None,
        is_valid=True,
        source_system="FLATFILE",
        source_file="x.txt",
        ingested_at=ingested_at,
    )
    base.update(overrides)
    return StagedMember(**base)


def test_apply_batch_single_country_simple_insert():
    batch = [_member("223457", "USA", dt.datetime(2024, 1, 15, tzinfo=dt.timezone.utc))]
    result = apply_batch(batch)
    assert result.state.target_tables["USA"][0].member_id == "223457"
    assert result.state.member_country_index["223457"] == "USA"
    assert result.moved_members == []


def test_apply_batch_intra_batch_duplicate_resolved_by_recency():
    t1 = dt.datetime(2024, 1, 15, tzinfo=dt.timezone.utc)
    batch = [
        _member("223457", "USA", t1, last_flight_date=dt.date(2012, 10, 13)),
        _member("223457", "AU", t1, last_flight_date=dt.date(2025, 6, 1)),
    ]
    result = apply_batch(batch)
    # same ingested_at -> tiebreak on last_flight_date -> AU wins
    assert list(result.state.target_tables.keys()) == ["AU"]
    assert result.state.member_country_index["223457"] == "AU"


def test_apply_batch_detects_member_moved_country_across_runs():
    day1 = dt.datetime(2024, 1, 15, tzinfo=dt.timezone.utc)
    run1 = apply_batch(
        [_member("223457", "USA", day1, last_flight_date=dt.date(2012, 10, 13))]
    )

    day2 = dt.datetime(2025, 6, 1, tzinfo=dt.timezone.utc)
    run2 = apply_batch(
        [_member("223457", "AU", day2, last_flight_date=dt.date(2025, 6, 1))],
        state=run1.state,
    )

    assert run2.moved_members == [MemberMove("223457", "Member-223457", "USA", "AU")]
    assert "223457" not in [r.member_id for r in run2.state.target_tables["USA"]]
    assert run2.state.target_tables["AU"][0].member_id == "223457"
    assert run2.state.member_country_index["223457"] == "AU"


def test_apply_batch_stale_existing_row_not_overwritten_by_older_batch_row():
    day2 = dt.datetime(2025, 6, 1, tzinfo=dt.timezone.utc)
    run1 = apply_batch(
        [_member("223457", "AU", day2, last_flight_date=dt.date(2025, 6, 1))]
    )
    day1 = dt.datetime(2024, 1, 15, tzinfo=dt.timezone.utc)
    run2 = apply_batch(
        [_member("223457", "USA", day1, last_flight_date=dt.date(2012, 10, 13))],
        state=run1.state,
    )
    # the incoming row is OLDER than what's already in AU -> AU stays authoritative
    assert run2.state.member_country_index["223457"] == "AU"
    assert run2.moved_members == []


def test_apply_batch_invalid_or_countryless_rows_are_skipped():
    batch = [
        _member("1", "USA", dt.datetime.now(dt.timezone.utc), is_valid=False),
        _member("2", None, dt.datetime.now(dt.timezone.utc)),
    ]
    result = apply_batch(batch)
    assert result.state.target_tables == {}
    assert result.state.member_country_index == {}
