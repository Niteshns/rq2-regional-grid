#!/usr/bin/env python3
"""Boundary coverage rule.

A record carries exactly one boundary_* flag iff its quantity is bounded by an
electricity system; no flag claims there is no grid boundary. D2 (climate zone)
and D3a (catchment) are exempt.
"""

from __future__ import annotations

import csv
import glob
import sys
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]

EXEMPT = {
    "D2": "climate zone, a property of the site's climate, not of a grid",
    "D3a": "Aqueduct baseline water stress, defined on a hydrological "
    "catchment, which does not follow a market boundary",
}

#: The five boundary tokens of contract §5.
VALID = {
    "boundary_republic_only",
    "boundary_all_island",
    "boundary_no_mainland",
    "boundary_au_nem",
    "boundary_sg_single_area",
}


def main() -> int:
    problems: list[str] = []
    counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    files = sorted(glob.glob(str(REPO_ROOT / "outputs/*/??_records.csv")))
    if not files:
        print("FAIL: no records files found")
        return 1

    for path in files:
        region = Path(path).stem.split("_")[0].upper()
        with open(path, encoding="utf-8") as f:
            rows = list(csv.DictReader(f))

        for i, row in enumerate(rows):
            indicator = row["indicator_id"]
            if row["region"] != region:
                problems.append(f"{region} row {i}: region mismatch")
            flags = [t.strip() for t in (row.get("convention_flags") or "").split(";") if t.strip()]
            boundary = [t for t in flags if t.startswith("boundary_")]

            unknown = [t for t in boundary if t not in VALID]
            if unknown:
                problems.append(
                    f"{region} row {i} ({indicator}): boundary value(s) "
                    f"{unknown} are not in the frozen §5 enum {sorted(VALID)}"
                )

            if len(boundary) > 1:
                problems.append(
                    f"{region} row {i} ({indicator}): {len(boundary)} boundary "
                    f"flags {boundary}. Exactly one, or none: two boundaries "
                    f"on one quantity is not a boundary."
                )

            if indicator in EXEMPT:
                counts[region]["exempt"] += 1
                if boundary:
                    problems.append(
                        f"{region} row {i} ({indicator}): carries {boundary} "
                        f"but {indicator} is exempt: {EXEMPT[indicator]}. A "
                        f"boundary flag here claims a grid boundary the "
                        f"quantity does not have."
                    )
                continue

            if boundary:
                counts[region]["flagged"] += 1
            else:
                problems.append(
                    f"{region} row {i} ({indicator}): a grid quantity with no "
                    f"boundary flag. Add one from {sorted(VALID)}, or, if it "
                    f"genuinely has no electricity-system boundary, add "
                    f"{indicator} to EXEMPT with a reason."
                )

    print(
        "Boundary flag coverage (rule: exactly one boundary_* flag iff the "
        "quantity is bounded by an electricity system)\n"
    )
    print(f"  {'region':8}{'flagged':>9}{'exempt':>9}")
    print("  " + "-" * 26)
    for region in sorted(counts):
        c = counts[region]
        print(f"  {region:8}{c['flagged']:>9}{c['exempt']:>9}")

    if problems:
        print(f"\n{len(problems)} problem(s):")
        for p in problems:
            print(f"  {p}")
        return 1

    print("\nRESULT: every emitted record satisfies the boundary rule.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
