#!/usr/bin/env python3
"""Schema and uniqueness check for inputs/data/shared/rejection_ledger.csv (columns: docs/DATA.md).

Checks shape only, not whether the reasons are good. Exit 1 if malformed.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
LEDGER = REPO_ROOT / "inputs/data/shared/rejection_ledger.csv"

COLUMNS = [
    "region",
    "indicator_id",
    "source_ref",
    "source_title",
    "date_consulted",
    "verdict",
    "reason",
    "recorded_in",
]

#: source_title and reason must also meet a minimum length.
REQUIRED = set(COLUMNS)
MIN_LENGTH = {"reason": 60, "source_title": 10}

REGIONS = {"IE", "NO", "AU", "SG", "shared"}
VERDICTS = {"refused"}


FIGURES = REPO_ROOT / "outputs/shared" / "published_grid_figures.csv"
_FIGURES_MARKER = "published_grid_figures.csv::"


def _unresolved_figure_targets(rows: list[dict]) -> list[str]:
    """Every recorded_in figure_id must exist."""
    targets = [
        (i, r["recorded_in"].split("::", 1)[1].strip())
        for i, r in enumerate(rows, start=2)
        if _FIGURES_MARKER in r.get("recorded_in", "")
    ]
    if not targets:
        return []
    if not FIGURES.is_file():
        return [f"Missing local grid table {FIGURES}"]
    with open(FIGURES, encoding="utf-8") as f:
        known = {row["figure_id"] for row in csv.DictReader(f)}
    return [
        f"line {i}: recorded_in names figure_id {fid!r}, which does not "
        f"exist in {FIGURES.name}. The refusal's positive record "
        f"points nowhere."
        for i, fid in targets
        if fid not in known
    ]


def main() -> int:
    if not LEDGER.is_file():
        print(f"FAIL: {LEDGER.relative_to(REPO_ROOT)} does not exist")
        return 1

    with open(LEDGER, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != COLUMNS:
            print(f"FAIL: columns are {reader.fieldnames}, expected {COLUMNS}")
            return 1
        rows = list(reader)

    problems: list[str] = []
    seen: dict[tuple[str, str, str], int] = {}

    for i, row in enumerate(rows, start=2):  # header is line 1
        for col in REQUIRED:
            if not (row.get(col) or "").strip():
                problems.append(f"line {i}: {col} is blank")
        for col, n in MIN_LENGTH.items():
            value = (row.get(col) or "").strip()
            if value and len(value) < n:
                problems.append(
                    f"line {i}: {col} is {len(value)} chars, under {n}. "
                    "A refusal a reader cannot disagree with is not recorded."
                )
        if row["region"] not in REGIONS:
            problems.append(f"line {i}: region {row['region']!r} not in {sorted(REGIONS)}")
        if row["verdict"] not in VERDICTS:
            problems.append(f"line {i}: verdict {row['verdict']!r} not in {sorted(VERDICTS)}")

        key = (row["region"], row["indicator_id"], row["source_ref"])
        if key in seen:
            problems.append(
                f"line {i}: {key} already recorded at line {seen[key]}. The "
                "ledger is append-only and keyed on this triple; a changed "
                "verdict is a NEW row, not an edit to the old one."
            )
        seen[key] = i

    problems += _unresolved_figure_targets(rows)

    print(
        f"rejection ledger: {len(rows)} entries, "
        f"{len({r['region'] for r in rows})} region(s), "
        f"{len({(r['region'], r['indicator_id']) for r in rows})} (region, indicator) pairs"
    )
    for p in problems:
        print(f"  {p}")
    print("RESULT: " + ("well-formed" if not problems else f"{len(problems)} problem(s)"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
