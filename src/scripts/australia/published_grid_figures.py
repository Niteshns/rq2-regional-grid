#!/usr/bin/env python3
"""Build the NEM-wide demand denominator rows in outputs/shared/published_grid_figures.csv.

Numerator (A3, Figure 7 "Data Centres") and denominator (Figure 6 "Operational
Consumption") come from the same AEMO 2026 ISP workbook and Step Change
scenario; the script refuses to write unless the A3 values match. The basis
equals the observed operational sent-out series; only an edition step remains
(2025 ESOO 177.644 vs ISP 176.087 TWh for FY2025), stated on every row. No
interpolation, Step Change only. Rebuild all other regions from controlled evidence.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # src/
from scripts.shared import grid_evidence as grid  # noqa: E402
from scripts.shared import xlsx_reader

REPO_ROOT = Path(__file__).resolve().parents[3]
CHART_WORKBOOK = (
    REPO_ROOT / "inputs/data/australia/raw/aemo/aemo_isp_chart_data_2026_2026-08-22.xlsx"
)
FIGURES_CSV = REPO_ROOT / "outputs/shared/published_grid_figures.csv"
AU_RECORDS = REPO_ROOT / "outputs/australia/au_records.csv"

DEMAND_SHEET = "Figure 6"
DEMAND_TITLE_CELL = "E2"
DEMAND_TITLE = "Electricity consumption, NEM (TWh, 2009-10 to 2049-50, " "Step Change)"
DEMAND_HEADER_ROW = 37
DEMAND_LABEL_CELL = "B39"
DEMAND_LABEL = "Operational Consumption"
DEMAND_VALUE_ROW = 39

DC_SHEET = "Figure 7"
DC_TITLE_CELL = "E2"
DC_TITLE = (
    "Business and industry electricity consumption, NEM (TWh, " "2025-26 to 2049-50, Step Change)"
)
DC_HEADER_ROW = 37
DC_LABEL_CELL = "B44"
DC_LABEL = "Data Centres"
DC_VALUE_ROW = 44

#: Record year = FY ending, as for A3 (2030 = "2029-30").
YEARS = {year: f"{year - 1}-{str(year)[-2:]}" for year in range(2026, 2036)}

#: Reproducing AU's emitted A3 Step Change values proves the shared workbook and scenario.
SCENARIO_TIE_YEARS = (2030, 2035)
SCENARIO_TIE_TOL = 1e-9

SOURCE_ID = "au_nem_aemo_isp_2026_chart_data"
FIGURE_PREFIX = "au_isp2026_step_change_operational_consumption_"

PUBLISHED_BASIS = (
    "isp2026_step_change_nem_operational_consumption_twh_" "sent_out_financial_year_ending"
)

AREA_LABEL = (
    "Australia NEM projected operational (sent-out) electricity "
    "consumption, AEMO 2026 ISP Step Change"
)

ADJACENT_CAVEAT = (
    "SCOPE: a MODELLED PROJECTION on AEMO's Step Change scenario, not a "
    "measurement. It is NEM-wide OPERATIONAL consumption on the SENT-OUT "
    "plane — the same quantity as the observed B1 denominator (NEM "
    "operational sent-out consumption, 2025 ESOO), so the projected share "
    "does NOT change basis the way Norway's does. WHAT DOES CHANGE IS THE "
    "EDITION: the observed denominator is the 2025 ESOO's 177.644 TWh for "
    "financial year 2025 and this workbook prints 176.087 TWh for the same "
    "year — two AEMO publications of one quantity, 0.9% apart. The first "
    "segment of any projected denominator path therefore crosses an EDITION "
    "boundary, and that step is real. Rooftop PV, on-site generation and "
    "energy efficiency are OUTSIDE operational consumption (they appear as "
    "separate rows of the same figure), so this must never be read as total "
    "electricity consumed. SCENARIO: Step Change only — this figure is not "
    "printed for the other two ISP scenarios, so no band exists and none is "
    "constructed. The numerator this denominator pairs with (A3 data-centre "
    "TWh) is Figure 7 of the SAME workbook on the SAME scenario, which is "
    "what makes the quotient a single-scenario quantity."
)

FIELDS_NOTE = (
    "AEMO prints a value for EVERY financial year, so every row here is a "
    "printed figure and nothing between them is interpolated — the same "
    "shape as Ireland's AIRAA TER median line and unlike Norway's LA25, "
    "which prints anchor years only. Rows run to FY ending 2035 to match "
    "the AIRAA span. The annual sector and system levels are supplied "
    "for evaluation separately from any transfer of growth rates. Read by "
    "scripts/australia/published_grid_figures.py, which checks the "
    "chart title, the row label and the year header before reading any cell "
    "and refuses to write unless the data-centre row of Figure 7 in the same "
    "workbook still reproduces AU's emitted A3 Step Change values — the "
    "check that establishes numerator and denominator share one scenario."
)


def load_workbook_row(sheet_name, title_cell, title, header_row, label_cell, label, value_row):
    cells = xlsx_reader.cells(CHART_WORKBOOK, xlsx_reader.sheets(CHART_WORKBOOK)[sheet_name])
    found_title = cells.get(title_cell)
    if found_title != title:
        raise ValueError(
            f"[{sheet_name}] {title_cell}: expected chart title {title!r}, "
            f"found {found_title!r}. The workbook layout moved"
        )
    found_label = cells.get(label_cell)
    if found_label != label:
        raise ValueError(
            f"[{sheet_name}] {label_cell}: expected row label {label!r}, "
            f"found {found_label!r}. The row this reads is not the one it "
            f"names"
        )
    headers = {}
    for key, value in cells.items():
        if key.endswith(str(header_row)) and isinstance(value, str):
            column = key[: -len(str(header_row))]
            if column.isalpha():
                if value in headers and value in YEARS.values():
                    raise ValueError(f"duplicate {sheet_name} {value}")
                headers[value] = column
    out = {}
    for year, header in YEARS.items():
        column = headers.get(header)
        if column is None:
            raise ValueError(f"missing {sheet_name} {header}")
        ref = f"{column}{value_row}"
        raw = cells.get(ref)
        if not isinstance(raw, (int, float)) or not grid.positive(raw):
            raise ValueError(f"{sheet_name}!{ref}")
        out[year] = (raw, f"{sheet_name}!{ref}")
    return out


def emitted_a3_step_change() -> dict[int, float]:
    out = {}
    with open(AU_RECORDS, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["indicator_id"] != "A3":
                continue
            if "isp2026_step_change" not in row["basis"]:
                continue
            if int(row["year"]) in out:
                raise ValueError("duplicate A3 year")
            out[int(row["year"])] = float(row["value"])
    return out


def main() -> int:
    print(f"workbook: {CHART_WORKBOOK.relative_to(REPO_ROOT)}")
    demand = load_workbook_row(
        DEMAND_SHEET,
        DEMAND_TITLE_CELL,
        DEMAND_TITLE,
        DEMAND_HEADER_ROW,
        DEMAND_LABEL_CELL,
        DEMAND_LABEL,
        DEMAND_VALUE_ROW,
    )
    print(
        f"  [{DEMAND_SHEET}] row {DEMAND_VALUE_ROW} {DEMAND_LABEL!r}: "
        f"{len(demand)} years {min(demand)}-{max(demand)}"
    )

    centres = load_workbook_row(
        DC_SHEET, DC_TITLE_CELL, DC_TITLE, DC_HEADER_ROW, DC_LABEL_CELL, DC_LABEL, DC_VALUE_ROW
    )
    print(
        f"  [{DC_SHEET}] row {DC_VALUE_ROW} {DC_LABEL!r}: "
        f"{len(centres)} years {min(centres)}-{max(centres)}"
    )

    print(
        "\nscenario tie: the numerator this denominator pairs with must "
        "come from this workbook and this scenario"
    )
    emitted = emitted_a3_step_change()
    ok = True
    for year in SCENARIO_TIE_YEARS:
        got, want = centres[year][0], emitted.get(year)
        if got is None or want is None:
            print(f"  [FAIL] A3 {year}: workbook {got}, emitted {want}")
            ok = False
            continue
        gap = abs(got - want)
        good = gap <= SCENARIO_TIE_TOL
        ok &= good
        print(
            f"  [{'PASS' if good else 'FAIL'}] A3 {year}: workbook "
            f"{got:.10f} vs emitted {want:.10f}  diff {gap:.2e}"
        )
    if not ok:
        print(
            "\nREFUSING TO WRITE: the data-centre row in this workbook is "
            "not the series AU's A3 rows were built from, so a share taken "
            "against Figure 6 would not be a single-scenario quantity."
        )
        return 1

    new_rows = []
    for year in sorted(YEARS):
        value = demand[year][0]
        new_rows.append(
            {
                "region": "AU",
                "figure_id": f"{FIGURE_PREFIX}{year}",
                "role": "denominator",
                "figure_kind": "demand_series",
                "quantity_kind": "energy_twh",
                "value": repr(value),
                "value_low": "",
                "value_high": "",
                "unit": "TWh",
                "year": str(year),
                "year_to": "",
                "boundary": "boundary_au_nem",
                "area_label": f"{AREA_LABEL}, financial year ending {year}",
                "adjacent_caveat": ADJACENT_CAVEAT,
                "comparison_basis": "energy_twh",
                "published_basis": PUBLISHED_BASIS,
                "tier": "2",
                "source_id": SOURCE_ID,
                "document": "AEMO, 2026 ISP Chart Data workbook",
                "page": (
                    f"[{DEMAND_SHEET}] row {DEMAND_VALUE_ROW} "
                    f"'{DEMAND_LABEL}', column header '{YEARS[year]}'"
                ),
                "vintage": "2026 ISP",
                "verified": "YES",
                "verification_note": (
                    "verified=YES by MACHINE READ, not by hand transcription: "
                    "scripts/australia/published_grid_figures.py opens the "
                    "registered workbook at build time and asserts the chart "
                    "title, the row label and the year column header before it "
                    "reads the cell, so a workbook whose layout moved aborts the "
                    "run instead of yielding a wrong number. No value on this "
                    "row was typed by a human. The same precedent as AU's A3 and "
                    "C1 rows, which are verified=YES / extraction_method=computed."
                ),
                "absence_reason": "",
                "notes": FIELDS_NOTE,
            }
        )
        print(f"  {year} ({YEARS[year]}): {value!r} TWh")

    rows = [*grid.controlled_rows(), *new_rows]
    grid.validate(rows)
    pairs = []
    for year in YEARS:
        sector, sector_cell = centres[year]
        system, system_cell = demand[year]
        if sector >= system:
            raise ValueError(year)
        pairs.append(
            dict(
                fy_end=year,
                sector_twh=sector,
                system_twh=system,
                scenario="Step Change",
                source_id=SOURCE_ID,
                sector_cell=sector_cell,
                system_cell=system_cell,
            )
        )
    grid.write_table(
        AU_RECORDS.parent / "script_derivations/annual_step_change.csv", pairs[0].keys(), pairs
    )
    grid.write_table(FIGURES_CSV, grid.FIELDS, rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
