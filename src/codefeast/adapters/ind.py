"""IND legacy source extract: ID, Name, DOB, TierCode, EnrollmentDate,
Individual or Corporate, FlightDate. Cleanest of the three legacy sources
(real datetime cells throughout), but adds a member-type field ("I"/"C")
no other source has -- carried through as an additive, nullable column
rather than forced onto sources that don't have it."""
from __future__ import annotations

from pathlib import Path
from typing import Iterator

from ..dates import to_canonical_string
from ..raw_record import RawMemberRecord
from ._xlsx import read_rows


def parse_ind(path: Path) -> Iterator[RawMemberRecord]:
    for line_no, row in enumerate(read_rows(path), start=2):
        raw_id = row.get("ID")
        yield RawMemberRecord(
            member_name=row.get("Name"),
            member_id=f"IND-{raw_id}" if raw_id is not None else None,
            tier_code=row.get("TierCode"),
            dob=to_canonical_string(row.get("DOB")),
            enrollment_date=to_canonical_string(row.get("EnrollmentDate")),
            last_flight_date=to_canonical_string(row.get("FlightDate")),
            member_type=row.get("Individual or Corporate"),
            record_type="ADAPTER",
            source_system="IND_LEGACY",
            source_country="IND",
            source_file=path.name,
            source_line_number=line_no,
            raw_record=repr(row),
        )
