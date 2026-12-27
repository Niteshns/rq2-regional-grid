"""Ember global yearly release: C1 CI (as published) and D1 generation-mix shares.

The global release has only Coal and Wind, not the Europe export's finer split.
Net imports is dropped: it is a source, not a fuel, and breaks the sum-to-100 check.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

from data_loaders.core.common import SHARED_INPUTS, LoaderAbort

DEFAULT_EMBER_CSV = (
    SHARED_INPUTS / "raw/ember/ember_yearly_global_electricity_generation_2026-08-27.csv"
)

#: The unit is parsed from the header rather than restated.
_TOTAL_ROW = "Total generation"
_CI_COLUMN = "Emissions intensity (gCO2e/kWh)"

_SHARE_COLUMN = "Share of generation (%)"
_CAPACITY_COLUMN = "Capacity (GW)"

_NOT_A_FUEL = "Net imports"

#: pp; Ember rounding drifts ~0.002 pp, more means a non-fuel is being counted.
_SHARE_SUM_TOLERANCE_PP = 0.5

_REQUIRED_COLUMNS = (
    "Area",
    "Year",
    "Electricity source",
    "Is aggregated source",
    _CI_COLUMN,
    _SHARE_COLUMN,
)


def load_ember(csv_path: Path, area: str) -> dict:
    assert _SHARE_COLUMN != _CAPACITY_COLUMN
    assert "generation" in _SHARE_COLUMN.lower()

    ci: dict[int, float] = {}
    mix: dict[int, dict[str, float]] = {}
    vintage = 0
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = [c for c in _REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise LoaderAbort(
                f"Ember file {csv_path} is missing column(s) {missing}; this "
                "reader expects the wide global yearly release, not the "
                "long-format Europe export."
            )
        for r in reader:
            if r["Area"] != area:
                continue
            year = int(r["Year"])
            vintage = max(vintage, year)
            source = r["Electricity source"]
            if source == _TOTAL_ROW and r[_CI_COLUMN]:
                ci[year] = float(r[_CI_COLUMN])
            if r["Is aggregated source"] == "False" and source != _NOT_A_FUEL and r[_SHARE_COLUMN]:
                mix.setdefault(year, {})[source] = float(r[_SHARE_COLUMN])
    if not ci or not mix:
        raise LoaderAbort(
            f"Ember file {csv_path} has no {area} CO2-intensity or "
            "generation-mix rows; wrong file?"
        )
    for year, shares in sorted(mix.items()):
        total = sum(shares.values())
        if abs(total - 100.0) > _SHARE_SUM_TOLERANCE_PP:
            raise LoaderAbort(
                f"Ember {area} {year} generation shares sum to {total:.3f}%, "
                f"not 100 (drift {abs(total - 100.0):.3f}pp); is a non-fuel "
                "electricity source being counted as a fuel?"
            )
    return {
        "ci": ci,
        "mix": mix,
        "vintage_year": vintage,
        "ci_unit_as_printed": _ci_unit_from_header(),
    }


def _ci_unit_from_header() -> str:
    m = re.search(r"\(([^)]+)\)", _CI_COLUMN)
    assert m, f"no unit in parentheses in {_CI_COLUMN!r}"
    return m.group(1)
