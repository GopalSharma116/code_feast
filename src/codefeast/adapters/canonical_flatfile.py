"""Canonical daily member flat file: a self-describing pipe-delimited format
-- the first line is a Header ('H') record naming its own columns, and every
following Detail ('D') record is parsed against that header rather than a
hardcoded position list. This is deliberate: the assessment's own
File-Position table lists 11 columns (including Post Code), but the sample
Header/Detail records only carry 10 -- parsing against the file's own header
survives that kind of drift instead of hardcoding a column list that's
already stale on day one."""
from __future__ import annotations

from pathlib import Path
from typing import Iterator, List

from ..raw_record import RawMemberRecord

_CANONICAL_FIELD_MAP = {
    "Member_Name": "member_name",
    "Member_Id": "member_id",
    "Enrollment_Date": "enrollment_date",
    "Last_Flight_Date": "last_flight_date",
    "Tier_Code": "tier_code",
    "Agent_Name": "agent_name",
    "State": "state",
    "Country": "country",
    "Post_Code": "post_code",
    "DOB": "dob",
    "Is_Active": "is_active",
}


def _split_pipe_record(line: str) -> List[str]:
    parts = line.split("|")
    if parts and parts[0] == "":
        parts = parts[1:]
    if parts and parts[-1] == "":
        parts = parts[:-1]
    return parts


def parse_flatfile(path: Path) -> Iterator[RawMemberRecord]:
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines:
        return

    header_parts = _split_pipe_record(lines[0])
    if not header_parts or header_parts[0] != "H":
        raise ValueError(f"{path}: first line is not a Header ('H') record")
    header_fields = header_parts[1:]

    for line_no, line in enumerate(lines[1:], start=2):
        if not line.strip():
            continue
        parts = _split_pipe_record(line)
        if not parts or parts[0] != "D":
            continue
        values = parts[1:]

        record = RawMemberRecord(
            record_type="D",
            source_system="FLATFILE",
            source_country=None,
            source_file=path.name,
            source_line_number=line_no,
            raw_record=line,
        )
        if len(values) != len(header_fields):
            record.row_error = (
                f"column_count_mismatch: header has {len(header_fields)} "
                f"fields, record has {len(values)}"
            )
        for field_name, value in zip(header_fields, values):
            attr = _CANONICAL_FIELD_MAP.get(field_name)
            if attr:
                setattr(record, attr, value if value != "" else None)
        yield record
