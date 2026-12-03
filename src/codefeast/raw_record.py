"""Canonical raw/landing row shape, shared by every adapter and the
canonical flat-file parser. Mirrors sql/snowflake/01_raw_landing.sql."""
from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class RawMemberRecord:
    member_name: Optional[str] = None
    member_id: Optional[str] = None
    enrollment_date: Optional[str] = None
    last_flight_date: Optional[str] = None
    tier_code: Optional[str] = None
    agent_name: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    post_code: Optional[str] = None
    dob: Optional[str] = None
    is_active: Optional[str] = None
    member_type: Optional[str] = None
    record_type: str = "ADAPTER"
    source_system: str = ""
    source_country: Optional[str] = None
    source_file: str = ""
    source_line_number: Optional[int] = None
    raw_record: str = ""
    ingested_at: _dt.datetime = field(
        default_factory=lambda: _dt.datetime.now(_dt.timezone.utc)
    )
    # Set by a parser that can already tell a record is structurally broken
    # (e.g. wrong field count for the flat file's own header) -- distinct
    # from staging-level validation, which runs on parsed/typed data.
    row_error: Optional[str] = None
