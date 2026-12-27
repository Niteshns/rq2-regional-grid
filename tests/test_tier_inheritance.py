"""Contract §5: a derived record's tier is the weakest of its inputs.

Checked for C2 (A1 × C1) only; other derived records are not covered.
"""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

REGION_OUTPUTS = {
    "AU": "outputs/australia/au_records.csv",
    "IE": "outputs/ireland/ie_records.csv",
    "NO": "outputs/norway/no_records.csv",
    "SG": "outputs/singapore/sg_records.csv",
}


def _value_rows(rel: str) -> dict[str, dict[str, dict]]:
    path = ROOT / rel
    if not path.is_file():
        pytest.skip(f"{rel} not present; run the region's loader first")
    by_year: dict[str, dict[str, dict]] = {}
    with open(path, encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row["indicator_id"] in ("A1", "C1", "C2") and row.get("value"):
                by_year.setdefault(row["year"], {})[row["indicator_id"]] = row
    return by_year


@pytest.mark.parametrize("region,rel", sorted(REGION_OUTPUTS.items()))
def test_c2_tier_is_the_weakest_of_a1_and_c1(region: str, rel: str):
    by_year = _value_rows(rel)
    checked, problems = 0, []
    for year, rows in sorted(by_year.items()):
        if not {"A1", "C1", "C2"} <= set(rows):
            continue
        checked += 1
        expected = max(int(rows["A1"]["tier"]), int(rows["C1"]["tier"]))
        actual = int(rows["C2"]["tier"])
        if actual != expected:
            problems.append(
                f"{region} {year}: C2 tier {actual}, but A1 is tier "
                f"{rows['A1']['tier']} and C1 is tier {rows['C1']['tier']}, "
                f"so the weakest input is tier {expected}"
            )
    assert not problems, (
        "contract §5: a derived record inherits the weakest tier among its "
        "inputs:\n  - " + "\n  - ".join(problems)
    )
    assert checked, (
        f"{region}: no year emits A1, C1 and C2 together, so the rule was "
        "never exercised. If that is expected for this region, the region "
        "belongs in an explicit skip rather than passing silently."
    )
