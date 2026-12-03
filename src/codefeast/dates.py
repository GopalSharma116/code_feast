"""Shared messy-date parsing used by every source adapter and the staging layer.

Each source encodes dates differently and inconsistently. Rather than
scattering ad-hoc parsing through adapters, every format observed in the
sample data is handled -- and its ambiguity documented -- in one place.
"""
from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass
from typing import Any, Optional

_NULL_LITERALS = {"NULL", "null", "None", "none", "", "N/A", "NA"}


@dataclass
class ParsedDate:
    value: Optional[_dt.date]
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.error is None


def _build(y: str, m: str, d: str, original: str) -> ParsedDate:
    try:
        return ParsedDate(_dt.date(int(y), int(m), int(d)))
    except ValueError as exc:
        return ParsedDate(None, f"invalid_date:{original!r}:{exc}")


def _passthrough_or_null(raw: Any) -> Optional[ParsedDate]:
    """Shared prefix every parser below starts with: handle already-typed
    dates (adapters reading Excel date cells), and the 'NULL' string literal
    some sources use in place of a real null. Returns None if the caller
    still needs to parse `raw` as text."""
    if raw is None:
        return ParsedDate(None, "missing")
    if isinstance(raw, _dt.datetime):
        return ParsedDate(raw.date())
    if isinstance(raw, _dt.date):
        return ParsedDate(raw)
    if isinstance(raw, float) and raw.is_integer():
        raw = int(raw)
    text = str(raw).strip()
    if text in _NULL_LITERALS:
        return ParsedDate(None, "null_literal")
    return None


def parse_iso_or_yyyymmdd(raw: Any) -> ParsedDate:
    """Canonical flat-file Enrollment_Date / Last_Flight_Date: 8-digit
    YYYYMMDD. Also accepts an ISO 'YYYY-MM-DD' string, which is how adapters
    stringify Excel date cells before they reach the raw/landing layer."""
    parsed = _passthrough_or_null(raw)
    if parsed is not None:
        return parsed

    text = str(raw).strip()
    if len(text) == 8 and text.isdigit():
        return _build(text[0:4], text[4:6], text[6:8], text)
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        return _build(text[0:4], text[5:7], text[8:10], text)
    return ParsedDate(None, f"unrecognized_format:{text!r}")


def parse_dob_ddmmyyyy(raw: Any) -> ParsedDate:
    """Canonical flat file's DOB field is 8 digits but NOT YYYYMMDD: the
    sample value 03051985 only parses as 03-May-1985 (DDMMYYYY) -- a
    YYYYMMDD reading would need a plausible 4-digit year first, and 0305
    isn't one. Documented assumption, see README "Date format assumptions"."""
    parsed = _passthrough_or_null(raw)
    if parsed is not None:
        return parsed

    text = str(raw).strip()
    if len(text) == 8 and text.isdigit():
        return _build(text[4:8], text[2:4], text[0:2], text)
    return ParsedDate(None, f"unrecognized_format:{text!r}")


def parse_usa_compact(raw: Any) -> ParsedDate:
    """USA legacy extract encodes dates as a bare integer with no separators
    and no fixed width: day is always zero-padded to 2 digits, but month
    drops its leading zero when under 10 -- so the same scheme produces a
    7-digit value for a single-digit month and an 8-digit value for a
    two-digit month (6152022 == 15-Jun-2022, 12282021 == 28-Dec-2021). This
    is confirmed unambiguous in the sample: 6152022 read as MM(61)-D(5) would
    be an invalid month, so M(6)-DD(15) is the only valid reading, and the
    same split is applied consistently to every 7-digit value for the
    genuinely ambiguous cases. Documented assumption, see README."""
    parsed = _passthrough_or_null(raw)
    if parsed is not None:
        return parsed

    text = str(raw).strip()
    if not text.isdigit():
        return ParsedDate(None, f"unrecognized_format:{text!r}")
    if len(text) == 8:
        m, d, y = text[0:2], text[2:4], text[4:8]
    elif len(text) == 7:
        m, d, y = text[0:1], text[1:3], text[3:7]
    else:
        return ParsedDate(None, f"unrecognized_format:{text!r}")
    return _build(y, m, d, text)


def to_canonical_string(raw: Any) -> Optional[str]:
    """Stringify a value for storage in the all-STRING raw/landing layer,
    preserving oddities (the 'NULL' literal, the invalid '2021-13-13') as-is
    so staging -- not landing -- is responsible for deciding they're bad."""
    if raw is None:
        return None
    if isinstance(raw, _dt.datetime):
        return raw.date().isoformat()
    if isinstance(raw, _dt.date):
        return raw.isoformat()
    if isinstance(raw, float) and raw.is_integer():
        return str(int(raw))
    return str(raw).strip()
