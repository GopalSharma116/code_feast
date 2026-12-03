"""Flattens the daily JSON redemption feed and joins it back to member
profile data. Mirrors sql/snowflake/05_redemptions_flatten.sql: one row per
transaction, then a single lookup against member_country_index (built by
split.py) instead of fanning the join out across every TABLE_<country>.
"""
from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .dates import parse_iso_or_yyyymmdd


@dataclass
class FlatRedemption:
    member_id: Optional[str]
    feed_date: Optional[_dt.date]
    txn_id: Optional[str]
    txn_date: Optional[_dt.date]
    partner: Optional[str]
    miles_redeemed: Optional[int]
    status: Optional[str]
    source_file: str

    ingested_at: _dt.datetime = field(
        default_factory=lambda: _dt.datetime.now(_dt.timezone.utc)
    )
    country: Optional[str] = None
    is_orphan: bool = False


def flatten_redemption_feed(
    feed: List[Dict[str, Any]], source_file: str = ""
) -> List[FlatRedemption]:
    """The LATERAL FLATTEN equivalent: each feed entry's nested `redemptions`
    array becomes one row per transaction, carrying the parent's member_id
    and feed_date down onto every row."""
    rows: List[FlatRedemption] = []
    for entry in feed:
        raw_member_id = entry.get("member_id")
        member_id = str(raw_member_id) if raw_member_id is not None else None
        feed_date = parse_iso_or_yyyymmdd(entry.get("feed_date")).value

        for txn in entry.get("redemptions", []):
            rows.append(
                FlatRedemption(
                    member_id=member_id,
                    feed_date=feed_date,
                    txn_id=txn.get("txn_id"),
                    txn_date=parse_iso_or_yyyymmdd(txn.get("txn_date")).value,
                    partner=txn.get("partner"),
                    miles_redeemed=txn.get("miles_redeemed"),
                    status=txn.get("status"),
                    source_file=source_file,
                )
            )
    return rows


def join_to_member_country(
    rows: List[FlatRedemption], member_country_index: Dict[str, str]
) -> List[FlatRedemption]:
    """Resolves each row's country via member_country_index (member_id ->
    country), the same index split.py maintains as members move. A
    member_id absent from the index is a true orphan transaction: the
    redemption feed references a member with no matching profile, not a
    parsing failure, so it's flagged rather than dropped."""
    for row in rows:
        country = member_country_index.get(row.member_id) if row.member_id else None
        row.country = country
        row.is_orphan = country is None
    return rows
