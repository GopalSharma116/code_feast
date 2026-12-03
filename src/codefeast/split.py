"""Splits staged members into per-country target tables, applying "latest
record wins" -- including when a member has moved countries. Mirrors
sql/snowflake/03_target_country_tables.sql and 04_split_latest_wins.sql:
new countries get a table on demand, a member can only be live in one
country table at a time, and `member_country_index` is what a redemption
join uses to find the right table instead of scanning every one of them.

Modelled as applying one incoming batch to a persisted TARGET state, the
same way the SQL stored procedure MERGEs into (and DELETEs from) tables
that already exist from previous runs -- not as a one-shot recomputation
from scratch every time.
"""
from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .staging import StagedMember


@dataclass
class MemberMove:
    member_id: str
    member_name: Optional[str]
    from_country: str
    to_country: str


@dataclass
class SplitState:
    target_tables: Dict[str, List[StagedMember]] = field(default_factory=dict)
    member_country_index: Dict[str, str] = field(default_factory=dict)


@dataclass
class SplitResult:
    state: SplitState
    moved_members: List[MemberMove]


def _recency_key(m: StagedMember):
    return (
        m.ingested_at,
        m.last_flight_date or _dt.date.min,
        m.enrollment_date or _dt.date.min,
    )


def _find_row(
    target_tables: Dict[str, List[StagedMember]], country: str, member_id: str
) -> Optional[StagedMember]:
    for row in target_tables.get(country, []):
        if row.member_id == member_id:
            return row
    return None


def _remove_row(target_tables: Dict[str, List[StagedMember]], country: str, member_id: str) -> None:
    bucket = target_tables.get(country)
    if bucket:
        target_tables[country] = [r for r in bucket if r.member_id != member_id]


def apply_batch(staged_batch: List[StagedMember], state: Optional[SplitState] = None) -> SplitResult:
    state = state or SplitState()
    target_tables = {c: list(rows) for c, rows in state.target_tables.items()}
    index = dict(state.member_country_index)
    moves: List[MemberMove] = []

    incoming_by_member: Dict[str, List[StagedMember]] = {}
    for row in staged_batch:
        if not row.is_valid or row.member_id is None or row.country is None:
            continue
        incoming_by_member.setdefault(row.member_id, []).append(row)

    for member_id, rows in incoming_by_member.items():
        candidate = max(rows, key=_recency_key)

        previous_country = index.get(member_id)
        existing_row = (
            _find_row(target_tables, previous_country, member_id)
            if previous_country
            else None
        )

        winner = candidate
        if existing_row is not None and _recency_key(existing_row) > _recency_key(candidate):
            winner = existing_row

        if previous_country and previous_country != winner.country:
            moves.append(
                MemberMove(member_id, winner.member_name, previous_country, winner.country)
            )
            _remove_row(target_tables, previous_country, member_id)

        _remove_row(target_tables, winner.country, member_id)
        target_tables.setdefault(winner.country, []).append(winner)
        index[member_id] = winner.country

    return SplitResult(
        state=SplitState(target_tables=target_tables, member_country_index=index),
        moved_members=moves,
    )
