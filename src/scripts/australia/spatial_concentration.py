#!/usr/bin/env python3
"""AU-NEM B2: each NEM region's share of data-centre consumption (2026 ISP Data Centre Forecasts, unsummed).

NEM regions are dispatch regions, i.e. operational zones (contract B2).
FY2025-26 is the first forecast year of Oxford's 2025 projection, not a metered
split. Gated on the regional Step Change cells summing to Figure 7 row 44.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # src/
from scripts.shared import xlsx_reader  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[3]
ASSUMPTIONS_WORKBOOK = (
    REPO_ROOT
    / "inputs/data/australia/raw/aemo/aemo_isp_inputs_and_assumptions_2026_2026-08-22.xlsm"
)
CHART_WORKBOOK = (
    REPO_ROOT / "inputs/data/australia/raw/aemo/aemo_isp_chart_data_2026_2026-08-22.xlsx"
)
OUT = REPO_ROOT / "outputs/australia/script_derivations/spatial_concentration.csv"

SHEET = "Data Centre Forecasts"
TITLE_CELL = "B2"
OXFORD_NOTE_CELL = "B3"
EXPECTED_TITLE = "Data Centre Forecasts (TWh)"
EXPECTED_OXFORD_NOTE = "Based on 2025 forecasts developed by Oxford Economics Australia."

SCENARIOS = ("Slower Growth", "Step Change", "Accelerated Transition")
REGIONS = ("NSW", "QLD", "SA", "TAS", "VIC")

#: Later horizons show the concentration trend. Keys: contract year; values: FY header.
HORIZONS = {
    2026: "2025-26",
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

#: Same 2029-30 gap and tolerance as australia/growth_projection.py.
STEP_REPRO_TOL = 1e-6

SHARE_CLOSURE_TOL = 1e-9

FIELDNAMES = [
    "indicator_id",
    "scenario",
    "horizon_year",
    "financial_year",
    "nem_region",
    "regional_electricity_consumption_twh",
    "share_pct",
    "nem_electricity_consumption_twh",
    "is_top_zone",
    "unit",
    "source_workbook",
    "sheet",
    "source_cell",
    "nem_total_cells",
    "formula",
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
) -> dict[int, dict[str, tuple[float, str]]]:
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

    out: dict[int, dict[str, tuple[float, str]]] = {}
    for year, fy in HORIZONS.items():
        col = find_header_column(cells, header_row, fy)
        per_region: dict[str, tuple[float, str]] = {}
        for region, row in zip(REGIONS, region_rows):
            ref = f"{col}{row}"
            raw = cell(cells, ref)
            if not isinstance(raw, (int, float)):
                fail(f"{scenario!r} {fy} cell {ref} is not numeric: {raw!r}")
            per_region[region] = (float(raw), ref)
        out[year] = per_region
    return out


def load_assumptions() -> dict[str, dict[int, dict[str, tuple[float, str]]]]:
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
    return {scenario: load_scenario(cells, scenario) for scenario in SCENARIOS}


def load_chart_step_change() -> dict[int, tuple[float, str]]:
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

    out: dict[int, tuple[float, str]] = {}
    for year, fy in HORIZONS.items():
        col = find_header_column(cells, CHART_HEADER_ROW, fy)
        ref = f"{col}{CHART_VALUE_ROW}"
        raw = cell(cells, ref)
        if not isinstance(raw, (int, float)):
            fail(f"{CHART_SHEET}!{ref} is not numeric: {raw!r}")
        out[year] = (float(raw), ref)
    return out


def verify_step_change_bridge(
    scenarios: dict[str, dict[int, dict[str, tuple[float, str]]]],
) -> None:
    chart = load_chart_step_change()
    print("Step Change regional-sum bridge (assumptions workbook vs chart data)")
    for year, fy in HORIZONS.items():
        aggregated = sum(v for v, _ in scenarios["Step Change"][year].values())
        chart_value, chart_ref = chart[year]
        gap = abs(aggregated - chart_value)
        if gap > STEP_REPRO_TOL:
            fail(
                f"Step Change regional aggregation for {fy} = {aggregated}, "
                f"chart-data NEM cell {chart_ref} = {chart_value}, gap {gap} TWh "
                f"(tolerance {STEP_REPRO_TOL})"
            )
        print(
            f"  PASS {fy}: regional sum {aggregated:.12f} vs "
            f"{CHART_SHEET}!{chart_ref} {chart_value:.12f}; diff {gap:.2e}"
        )


def build_rows(
    scenarios: dict[str, dict[int, dict[str, tuple[float, str]]]],
) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for scenario in SCENARIOS:
        for year, fy in HORIZONS.items():
            per_region = scenarios[scenario][year]
            total = sum(v for v, _ in per_region.values())
            if total <= 0:
                fail(f"{scenario!r} {fy}: NEM total is not positive ({total})")
            shares = {r: per_region[r][0] / total * 100.0 for r in REGIONS}
            closure = abs(sum(shares.values()) - 100.0)
            if closure > SHARE_CLOSURE_TOL:
                fail(f"{scenario!r} {fy}: shares sum to {sum(shares.values())}, not 100")
            top = max(REGIONS, key=lambda r: shares[r])
            total_cells = "; ".join(f"{r}={per_region[r][1]}" for r in REGIONS)
            for region in REGIONS:
                value, ref = per_region[region]
                rows.append(
                    {
                        "indicator_id": "B2",
                        "scenario": scenario,
                        "horizon_year": str(year),
                        "financial_year": fy,
                        "nem_region": region,
                        "regional_electricity_consumption_twh": repr(value),
                        "share_pct": repr(shares[region]),
                        "nem_electricity_consumption_twh": repr(total),
                        "is_top_zone": "YES" if region == top else "NO",
                        "unit": "%",
                        "source_workbook": ASSUMPTIONS_WORKBOOK.relative_to(REPO_ROOT).as_posix(),
                        "sheet": SHEET,
                        "source_cell": ref,
                        "nem_total_cells": total_cells,
                        "formula": (f"share_pct = {ref} / sum({total_cells}) x 100"),
                        "provenance": (
                            f"{SHEET}!{TITLE_CELL}={EXPECTED_TITLE!r}; "
                            f"{SHEET}!{OXFORD_NOTE_CELL}={EXPECTED_OXFORD_NOTE!r}; "
                            f"scenario label {scenario!r}; financial-year header {fy!r}; "
                            "Step Change regional-sum bridge against "
                            f"{CHART_SHEET} row {CHART_VALUE_ROW} checked before output"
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

    print("\nB2 shares of NEM data-centre consumption, Step Change (top zone in caps)")
    header = "  " + f"{'FY':<9}" + "".join(f"{r:>10}" for r in REGIONS) + f"{'NEM TWh':>12}"
    print(header)
    for year, fy in HORIZONS.items():
        per_region = scenarios["Step Change"][year]
        total = sum(v for v, _ in per_region.values())
        cells_out = []
        for region in REGIONS:
            share = per_region[region][0] / total * 100.0
            cells_out.append(f"{share:>9.2f}%")
        print("  " + f"{fy:<9}" + "".join(cells_out) + f"{total:>12.4f}")

    print(
        f"\nwrote {OUT.relative_to(REPO_ROOT)}: {len(rows)} rows "
        f"({len(SCENARIOS)} scenarios x {len(HORIZONS)} horizons x {len(REGIONS)} regions)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
