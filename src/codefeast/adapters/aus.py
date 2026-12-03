"""AUS legacy source extract: Unique ID, Member Name, Tier Type, Date of
Birth, Date of Enrollment, Date of Flight. No Country column -- AUS is
implied by which file the row came from. Dates may already be datetime
cells, the string 'NULL', or an outright invalid date string
('2021-13-13') -- all three appear in the sample file; staging decides
what to do with them, this adapter just preserves them as-is."""
from __future__ import annotations

from pathlib import Path
from typing import Iterator

from ..dates import to_canonical_string
from ..raw_record import RawMemberRecord
from ._xlsx import read_rows


def parse_aus(path: Path) -> Iterator[RawMemberRecord]:
    for line_no, row in enumerate(read_rows(path), start=2):
        raw_id = row.get("Unique ID")
        yield RawMemberRecord(
            member_name=row.get("Member Name"),
            member_id=f"AUS-{raw_id}" if raw_id is not None else None,
            tier_code=row.get("Tier Type"),
            dob=to_canonical_string(row.get("Date of Birth")),
            enrollment_date=to_canonical_string(row.get("Date of Enrollment")),
            last_flight_date=to_canonical_string(row.get("Date of Flight")),
            record_type="ADAPTER",
            source_system="AUS_LEGACY",
            source_country="AUS",
            source_file=path.name,
            source_line_number=line_no,
            raw_record=repr(row),
        )
