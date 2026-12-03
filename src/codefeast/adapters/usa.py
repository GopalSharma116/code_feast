"""USA legacy source extract: ID, Name, TierCode, EnrollmentDate,
FlightDate. Dates are bare integers with no separators (see dates.py for
the decoding rule), and the source never supplies DOB at all -- Age can
never be derived for a USA-origin member, which staging reports as a DQ
warning rather than a parse error."""
from __future__ import annotations

from pathlib import Path
from typing import Iterator

from ..dates import to_canonical_string
from ..raw_record import RawMemberRecord
from ._xlsx import read_rows


def parse_usa(path: Path) -> Iterator[RawMemberRecord]:
    for line_no, row in enumerate(read_rows(path), start=2):
        raw_id = row.get("ID")
        yield RawMemberRecord(
            member_name=row.get("Name"),
            member_id=f"USA-{raw_id}" if raw_id is not None else None,
            tier_code=row.get("TierCode"),
            dob=None,
            enrollment_date=to_canonical_string(row.get("EnrollmentDate")),
            last_flight_date=to_canonical_string(row.get("FlightDate")),
            record_type="ADAPTER",
            source_system="USA_LEGACY",
            source_country="USA",
            source_file=path.name,
            source_line_number=line_no,
            raw_record=repr(row),
        )
