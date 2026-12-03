"""Tiny shared xlsx reader -- avoids every adapter repeating openpyxl
boilerplate for a one-sheet, one-header-row workbook."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Iterator

import openpyxl


def read_rows(path: Path) -> Iterator[Dict[str, Any]]:
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.active
    assert ws is not None, f"workbook has no active sheet: {path}"
    rows = ws.iter_rows(values_only=True)
    header = [str(h).strip() if h is not None else "" for h in next(rows)]
    for row in rows:
        if all(v is None for v in row):
            continue
        yield dict(zip(header, row))
