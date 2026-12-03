"""Raw -> staging transformation: cast raw strings to real types, backfill
`country` for the legacy adapters (which never carry one), and compute the
two derived columns the brief asks for (Age, Stale_Member). Mirrors
sql/snowflake/02_staging.sql; which date parser applies to which field
depends on which source produced the row (see dates.py for why each source
needs a different one)."""
from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field
from typing import List, Optional

from .dates import ParsedDate, parse_dob_ddmmyyyy, parse_iso_or_yyyymmdd, parse_usa_compact
from .raw_record import RawMemberRecord

STALE_AFTER_DAYS = 90

# Mandatory per the assessment's own File-Position table: Member Name,
# Member ID, Enrollment Date. Everything else (Last Flight Date, Tier,
# Agent, State, Country, Post Code, DOB, Active) is marked optional there.
_ENROLLMENT_FLIGHT_PARSERS = {
    "FLATFILE": parse_iso_or_yyyymmdd,
    "AUS_LEGACY": parse_iso_or_yyyymmdd,  # adapter already stringified to ISO text
    "IND_LEGACY": parse_iso_or_yyyymmdd,
    "USA_LEGACY": parse_usa_compact,
}

_DOB_PARSERS = {
    "FLATFILE": parse_dob_ddmmyyyy,       # canonical DOB is DDMMYYYY, not YYYYMMDD
    "AUS_LEGACY": parse_iso_or_yyyymmdd,  # AUS dob is ISO text / 'NULL' / invalid text
    "IND_LEGACY": parse_iso_or_yyyymmdd,
    "USA_LEGACY": parse_iso_or_yyyymmdd,  # never populated; parser choice is moot
}


@dataclass
class StagedMember:
    member_id: Optional[str]
    member_name: Optional[str]
    enrollment_date: Optional[_dt.date]
    last_flight_date: Optional[_dt.date]
    tier_code: Optional[str]
    agent_name: Optional[str]
    state: Optional[str]
    country: Optional[str]
    post_code: Optional[str]
    dob: Optional[_dt.date]
    is_active: Optional[str]
    member_type: Optional[str]

    age: Optional[int]
    stale_member: Optional[bool]

    is_valid: bool
    dq_flags: List[str] = field(default_factory=list)

    source_system: str = ""
    source_file: str = ""
    ingested_at: _dt.datetime = field(
        default_factory=lambda: _dt.datetime.now(_dt.timezone.utc)
    )


def compute_age(dob: Optional[_dt.date], as_of: _dt.date) -> Optional[int]:
    if dob is None:
        return None
    years = as_of.year - dob.year
    if (as_of.month, as_of.day) < (dob.month, dob.day):
        years -= 1
    return years


def compute_stale_member(
    last_flight_date: Optional[_dt.date], as_of: _dt.date
) -> Optional[bool]:
    if last_flight_date is None:
        return None
    return (as_of - last_flight_date).days > STALE_AFTER_DAYS


def _flag_if_error(flags: List[str], field_name: str, parsed: ParsedDate) -> None:
    if parsed.error and parsed.error != "missing":
        flags.append(f"{parsed.error}:{field_name}")


def stage_record(
    raw: RawMemberRecord, as_of: Optional[_dt.date] = None
) -> StagedMember:
    as_of = as_of or _dt.date.today()
    dq_flags: List[str] = []

    if raw.row_error:
        dq_flags.append(raw.row_error)

    enrollment_parser = _ENROLLMENT_FLIGHT_PARSERS.get(
        raw.source_system, parse_iso_or_yyyymmdd
    )
    dob_parser = _DOB_PARSERS.get(raw.source_system, parse_iso_or_yyyymmdd)

    enrollment = enrollment_parser(raw.enrollment_date)
    flight = enrollment_parser(raw.last_flight_date)
    dob = dob_parser(raw.dob)

    _flag_if_error(dq_flags, "enrollment_date", enrollment)
    _flag_if_error(dq_flags, "last_flight_date", flight)
    _flag_if_error(dq_flags, "dob", dob)

    if raw.dob is None and raw.source_system == "USA_LEGACY":
        dq_flags.append("dob_unavailable_for_source")

    country = raw.country or raw.source_country
    if country is None:
        dq_flags.append("missing_country")

    if raw.member_id is None:
        dq_flags.append("missing_member_id")
    if raw.member_name is None:
        dq_flags.append("missing_member_name")
    if enrollment.value is None:
        dq_flags.append("missing_enrollment_date")
    if flight.value is None:
        dq_flags.append("missing_last_flight_date")

    if (
        enrollment.value is not None
        and flight.value is not None
        and flight.value < enrollment.value
    ):
        dq_flags.append("last_flight_before_enrollment")

    is_valid = (
        raw.member_id is not None
        and raw.member_name is not None
        and enrollment.value is not None
        and raw.row_error is None
    )

    return StagedMember(
        member_id=raw.member_id,
        member_name=raw.member_name,
        enrollment_date=enrollment.value,
        last_flight_date=flight.value,
        tier_code=raw.tier_code,
        agent_name=raw.agent_name,
        state=raw.state,
        country=country,
        post_code=raw.post_code,
        dob=dob.value,
        is_active=raw.is_active,
        member_type=raw.member_type,
        age=compute_age(dob.value, as_of),
        stale_member=compute_stale_member(flight.value, as_of),
        is_valid=is_valid,
        dq_flags=dq_flags,
        source_system=raw.source_system,
        source_file=raw.source_file,
    )


def stage_records(
    raws: List[RawMemberRecord], as_of: Optional[_dt.date] = None
) -> List[StagedMember]:
    return [stage_record(r, as_of=as_of) for r in raws]
