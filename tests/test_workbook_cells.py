"""A value transcribed from a workbook equals the cell that its row cites.

Covers every `workbook_cell` row of the regional value tables. The row names the
workbook in `source_file` and the position in `page_or_cell` as "sheet '<name>'; cell <ref>".
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from scripts.shared.workbook import Workbook  # noqa: E402

CELL_REF = re.compile(r"sheet '([^']+)';? cell ([A-Z]+[0-9]+)")


def test_workbook_cell_values_equal_the_cited_cells():
    books: dict[str, Workbook] = {}
    checked, problems, absent = 0, [], set()
    counts = {}
    for table in sorted((ROOT / "inputs/data").glob("*/*_gated_values.csv")):
        with open(table, encoding="utf-8-sig", newline="") as fh:
            rows = [r for r in csv.DictReader(fh) if r["extraction_method"] == "workbook_cell"]
        for row in rows:
            source = row["source_file"]
            label = f"{table.name} {row['indicator_id']} {row['year']}"
            if not (ROOT / source).is_file():
                absent.add(source)
                continue
            refs = CELL_REF.findall(row["page_or_cell"])
            if len(refs) != 1:
                problems.append(f"{label}: no single sheet and cell in {row['page_or_cell']!r}")
                continue
            book = books.setdefault(source, Workbook(ROOT / source))
            cell = book.text(*refs[0])
            # Same number, not same text: a workbook stores 35.2 as 35.200000000000003.
            if float(cell) != float(row["value"]):
                problems.append(f"{label}: table has {row['value']}, {refs[0]} has {cell}")
            counts[table.parent.name] = counts.get(table.parent.name, 0) + 1
            checked += 1
    assert not problems, "\n".join(problems)
    if absent:
        # The public copy leaves out raw files without an open licence.
        pytest.skip(f"{checked} cells checked; workbooks not in this copy: {sorted(absent)}")
    assert counts == {"ireland": 54, "australia": 4}
