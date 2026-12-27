#!/usr/bin/env python3
"""AU-NEM A3 scenario totals, summed from the 2026 ISP regional data-centre rows.

Refuses to write unless the Step Change sum reproduces the verified NEM-wide series.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # src/
from data_loaders.core.selection import RegionalTable  # noqa: E402
from scripts.shared import xlsx_reader  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[3]
ASSUMPTIONS_WORKBOOK = (
    REPO_ROOT
    / "inputs/data/australia/raw/aemo/aemo_isp_inputs_and_assumptions_2026_2026-08-22.xlsm"
)
CHART_WORKBOOK = (
    REPO_ROOT / "inputs/data/australia/raw/aemo/aemo_isp_chart_data_2026_2026-08-22.xlsx"
)
GATED_CSV = REPO_ROOT / "inputs/data/australia/au_nem_gated_values.csv"
OUT = REPO_ROOT / "outputs/australia/script_derivations/growth_projection.csv"

SHEET = "Data Centre Forecasts"
TITLE_CELL = "B2"
OXFORD_NOTE_CELL = "B3"
EXPECTED_TITLE = "Data Centre Forecasts (TWh)"
EXPECTED_OXFORD_NOTE = "Based on 2025 forecasts developed by Oxford Economics Australia."

SCENARIOS = ("Slower Growth", "Step Change", "Accelerated Transition")
REGIONS = ("NSW", "QLD", "SA", "TAS", "VIC")
HORIZONS = {
    2030: "2029-30",
    2035: "2034-35",
    2040: "2039-40",
    2050: "2049-50",
}

CHART_SHEET = "Figure 7"
CHART_TITLE_CELL = "E2"
CHART_ROW_LABEL_CELL = "B44"
CHART_HEADER_ROW = 37
CHART_VALUE_ROW = 44
CHART_TITLE_TOKENS = ("NEM", "TWh", "Step Change")

# The workbooks agree exactly except 2029-30 (regional sum 1e-6 TWh lower); bridge-only tolerance.
STEP_REPRO_TOL = 1e-6

FIELDNAMES = [
    "indicator_id",
    "scenario",
    "horizon_year",
    "financial_year",
    "value",
    "unit",
    "source_workbook",
    "sheet",
    "source_cells",
    "aggregation_method",
    "nem_boundary",
    "provenance",
]


def fail(message: str) -> None:
    raise SystemExit(f"FAIL: {message}")


def load_cells(path: Path, sheet_name: str) -> dict[str, object]:
    try:
        sheet_path = xlsx_reader.sheets(path)[sheet_name]
    except KeyError:
        fail(f"{path.relative_to(REPO_ROOT)} is missing sheet {sheet_name!r}")
    return xlsx_reader.cells(path, sheet_path)


def cell(cells: dict[str, object], ref: str) -> object:
    if ref not in cells:
        fail(f"missing required cell {ref}")
    return cells[ref]


def find_header_column(
    cells: dict[str, object],
    header_row: int,
    wanted: str,
    *,
    max_column: int = 80,
) -> str:
    hits = []
    for idx in range(1, max_column + 1):
        col = xlsx_reader.column_letter(idx)
        if cells.get(f"{col}{header_row}") == wanted:
            hits.append(col)
    if not hits:
        fail(f"missing year header {wanted!r} in row {header_row}")
    if len(hits) > 1:
        fail(f"duplicate year header {wanted!r} in row {header_row}: {hits}")
    return hits[0]


def scenario_block_row(cells: dict[str, object], scenario: str) -> int:
    hits = []
    for ref, value in cells.items():
        row, col = xlsx_reader.parse_ref(ref)
        if col == 2 and value == scenario:
            hits.append(row)
    if not hits:
        fail(f"missing scenario label {scenario!r} in column B")
    if len(hits) > 1:
        fail(f"duplicate scenario label {scenario!r} in column B: rows {hits}")
    return hits[0]


def load_scenario(
    cells: dict[str, object],
    scenario: str,
) -> dict[int, tuple[float, list[str]]]:
    block = scenario_block_row(cells, scenario)
    header_row = block + 1
    region_rows = list(range(block + 2, block + 2 + len(REGIONS)))
    labels = [cells.get(f"B{row}") for row in region_rows]
    if labels != list(REGIONS):
        fail(
            f"{scenario!r} region rows must be {list(REGIONS)}, found {labels} "
            f"at rows {region_rows}"
        )
    if len(set(labels)) != len(labels):
        fail(f"{scenario!r} has duplicate region rows: {labels}")

    out: dict[int, tuple[float, list[str]]] = {}
    for year, fy in HORIZONS.items():
        col = find_header_column(cells, header_row, fy)
        refs = [f"{col}{row}" for row in region_rows]
        values = []
        for ref in refs:
            raw = cell(cells, ref)
            if not isinstance(raw, (int, float)):
                fail(f"{scenario!r} {fy} cell {ref} is not numeric: {raw!r}")
            values.append(float(raw))
        out[year] = (sum(values), refs)
    return out


def load_assumptions() -> dict[str, dict[int, tuple[float, list[str]]]]:
    cells = load_cells(ASSUMPTIONS_WORKBOOK, SHEET)
    title = cell(cells, TITLE_CELL)
    if title != EXPECTED_TITLE:
        fail(f"{SHEET}!{TITLE_CELL} expected {EXPECTED_TITLE!r}, found {title!r}")
    if "(TWh)" not in str(title):
        fail(f"{SHEET}!{TITLE_CELL} does not identify TWh units: {title!r}")
    oxford_note = cell(cells, OXFORD_NOTE_CELL)
    if oxford_note != EXPECTED_OXFORD_NOTE:
        fail(
            f"{SHEET}!{OXFORD_NOTE_CELL} expected Oxford note "
            f"{EXPECTED_OXFORD_NOTE!r}, found {oxford_note!r}"
        )

    mapping = [cells.get(f"{xlsx_reader.column_letter(col)}7") for col in range(3, 6)]
    if mapping != list(SCENARIOS):
        fail(f"consultant forecast mapping row 7 expected {list(SCENARIOS)}, found {mapping}")

    return {scenario: load_scenario(cells, scenario) for scenario in SCENARIOS}


def load_verified_step_change_rows() -> dict[int, float]:
    table = RegionalTable(GATED_CSV)
    return {year: float(table.take("A3", year, "TWh", "step_change")["value"]) for year in HORIZONS}


def load_chart_step_change() -> dict[int, float]:
    cells = load_cells(CHART_WORKBOOK, CHART_SHEET)
    title = cell(cells, CHART_TITLE_CELL)
    if any(token not in str(title) for token in CHART_TITLE_TOKENS):
        fail(
            f"{CHART_SHEET}!{CHART_TITLE_CELL} does not identify NEM, TWh "
            f"and Step Change: {title!r}"
        )
    label = cell(cells, CHART_ROW_LABEL_CELL)
    if label != "Data Centres":
        fail(f"{CHART_SHEET}!{CHART_ROW_LABEL_CELL} expected 'Data Centres', found {label!r}")

    out: dict[int, float] = {}
    for year, fy in HORIZONS.items():
        col = find_header_column(cells, CHART_HEADER_ROW, fy)
        ref = f"{col}{CHART_VALUE_ROW}"
        raw = cell(cells, ref)
        if not isinstance(raw, (int, float)):
            fail(f"{CHART_SHEET}!{ref} is not numeric: {raw!r}")
        out[year] = float(raw)
    return out


def verify_step_change_bridge(scenarios: dict[str, dict[int, tuple[float, list[str]]]]) -> None:
    gated = load_verified_step_change_rows()
    chart = load_chart_step_change()
    print("Step Change bridge check")
    for year in HORIZONS:
        aggregated = scenarios["Step Change"][year][0]
        gated_value = gated[year]
        chart_value = chart[year]
        if abs(gated_value - chart_value) > 1e-12:
            fail(
                f"verified gated Step Change {year} ({gated_value}) does not "
                f"match chart-data workbook ({chart_value})"
            )
        gap = abs(aggregated - gated_value)
        if gap > STEP_REPRO_TOL:
            fail(
                f"Step Change regional aggregation for {year} = {aggregated}, "
                f"verified NEM series = {gated_value}, gap {gap} TWh "
                f"(tolerance {STEP_REPRO_TOL})"
            )
        print(
            f"  PASS {year}: regional sum {aggregated:.12f} vs "
            f"verified NEM {gated_value:.12f}; diff {gap:.2e}"
        )


def build_rows(scenarios: dict[str, dict[int, tuple[float, list[str]]]]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for scenario in SCENARIOS:
        for year, fy in HORIZONS.items():
            value, refs = scenarios[scenario][year]
            source_cells = "; ".join(f"{region}={ref}" for region, ref in zip(REGIONS, refs))
            rows.append(
                {
                    "indicator_id": "A3",
                    "scenario": scenario,
                    "horizon_year": str(year),
                    "financial_year": fy,
                    "value": repr(value),
                    "unit": "TWh",
                    "source_workbook": ASSUMPTIONS_WORKBOOK.relative_to(REPO_ROOT).as_posix(),
                    "sheet": SHEET,
                    "source_cells": source_cells,
                    "aggregation_method": "sum NSW, QLD, SA, TAS and VIC regional TWh rows",
                    "nem_boundary": "National Electricity Market: NSW/ACT, QLD, SA, TAS, VIC",
                    "provenance": (
                        f"{SHEET}!{TITLE_CELL}={EXPECTED_TITLE!r}; "
                        f"{SHEET}!{OXFORD_NOTE_CELL}={EXPECTED_OXFORD_NOTE!r}; "
                        f"scenario label {scenario!r}; financial-year header {fy!r}; "
                        "Step Change regional-sum bridge checked before output"
                    ),
                }
            )
    return rows


def main() -> int:
    scenarios = load_assumptions()
    verify_step_change_bridge(scenarios)
    rows = build_rows(scenarios)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)

    print("\nA3 growth-projection scenario totals (TWh)")
    print(f"  {'scenario':<24} {'year':>6} {'FY':>9} {'value':>18}  source cells")
    for row in rows:
        print(
            f"  {row['scenario']:<24} {row['horizon_year']:>6} "
            f"{row['financial_year']:>9} {float(row['value']):>18.12f}  "
            f"{row['source_cells']}"
        )
    print(f"\nwrote {OUT.relative_to(REPO_ROOT)}: {len(rows)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
