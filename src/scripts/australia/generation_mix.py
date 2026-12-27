#!/usr/bin/env python3
"""AU-NEM D1 fuel shares from the 2026 ISP chart data (Figure 2), latest actual financial year.

The denominator is summed from the workbook at run time, not transcribed.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # src/
from scripts.shared import xlsx_reader  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[3]
WORKBOOK = REPO_ROOT / "inputs/data/australia/raw/aemo/aemo_isp_chart_data_2026_2026-08-22.xlsx"
OUT = REPO_ROOT / "outputs/australia/script_derivations/generation_mix.csv"

SHEET = "Figure 2"
TITLE_CELL = "G2"
NOTE_CELL = "B33"
HEADER_ROW = 35
YEAR_COLUMN = "B"
VALUE_ROW = 51
NEXT_ROW = 52

EXPECTED_TITLE = "NEM annual generation (TWh, 2010 to 2050, Step Change, financial year ending)"
EXPECTED_YEAR = "2024-25"
EXPECTED_NEXT_YEAR = "2025-26*"
EXPECTED_FUELS = (
    "Black coal",
    "Brown coal",
    "Mid-merit gas",
    "Flexible gas",
    "Hydro",
    "Onshore wind",
    "Utility solar",
    "Rooftop solar and other small-scale solar",
    "Biomass",
    "Offshore wind",
)
NOTE_TOKENS = (
    "projection of electricity generation by fuel type",
    "Battery charge and discharge",
    "pumped hydro production",
    "excluded",
)

FIELDNAMES = [
    "indicator_id",
    "fuel",
    "year",
    "financial_year",
    "value",
    "unit",
    "source_workbook",
    "sheet",
    "source_cell",
    "source_year_cell",
    "source_header_cell",
    "source_row_sum_same_units",
    "formula",
    "provenance",
]


def fail(message: str) -> None:
    raise SystemExit(f"FAIL: {message}")


def cell(cells: dict[str, object], ref: str) -> object:
    if ref not in cells:
        fail(f"missing required cell {ref}")
    return cells[ref]


def load_cells() -> dict[str, object]:
    try:
        sheet_path = xlsx_reader.sheets(WORKBOOK)[SHEET]
    except KeyError:
        fail(f"{WORKBOOK.relative_to(REPO_ROOT)} is missing sheet {SHEET!r}")
    return xlsx_reader.cells(WORKBOOK, sheet_path)


def fuel_columns(cells: dict[str, object]) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for idx in range(1, 80):
        col = xlsx_reader.column_letter(idx)
        label = cells.get(f"{col}{HEADER_ROW}")
        if label in EXPECTED_FUELS:
            found.append((col, str(label)))

    labels = [label for _, label in found]
    if labels != list(EXPECTED_FUELS):
        fail(f"{SHEET} fuel headers expected {list(EXPECTED_FUELS)}, " f"found {labels}")
    if len(set(labels)) != len(labels):
        fail(f"{SHEET} has duplicate fuel headers: {labels}")
    return found


def build_rows(cells: dict[str, object]) -> list[dict[str, str]]:
    title = cell(cells, TITLE_CELL)
    if title != EXPECTED_TITLE:
        fail(f"{SHEET}!{TITLE_CELL} expected {EXPECTED_TITLE!r}, found {title!r}")
    if not all(token in str(title) for token in ("NEM", "annual generation", "TWh")):
        fail(f"{SHEET}!{TITLE_CELL} does not identify NEM, generation and TWh")

    note = cell(cells, NOTE_CELL)
    missing_note_tokens = [token for token in NOTE_TOKENS if token not in str(note)]
    if missing_note_tokens:
        fail(f"{SHEET}!{NOTE_CELL} is missing note tokens {missing_note_tokens}")

    year = cell(cells, f"{YEAR_COLUMN}{VALUE_ROW}")
    if year != EXPECTED_YEAR:
        fail(f"{SHEET}!{YEAR_COLUMN}{VALUE_ROW} expected {EXPECTED_YEAR!r}, found {year!r}")
    next_year = cell(cells, f"{YEAR_COLUMN}{NEXT_ROW}")
    if next_year != EXPECTED_NEXT_YEAR:
        fail(
            f"{SHEET}!{YEAR_COLUMN}{NEXT_ROW} expected first forecast row "
            f"{EXPECTED_NEXT_YEAR!r}, found {next_year!r}"
        )

    pairs: list[tuple[str, str, float]] = []
    for col, fuel in fuel_columns(cells):
        ref = f"{col}{VALUE_ROW}"
        raw = cell(cells, ref)
        if not isinstance(raw, (int, float)):
            fail(f"{SHEET}!{ref} for {fuel!r} is not numeric: {raw!r}")
        value = float(raw)
        if value < 0:
            fail(f"{SHEET}!{ref} for {fuel!r} is negative: {value}")
        pairs.append((col, fuel, value))

    total = sum(value for _, _, value in pairs)
    if total <= 0:
        fail(f"{SHEET} {EXPECTED_YEAR} generation row sum is not positive: {total}")

    rows: list[dict[str, str]] = []
    for col, fuel, source_value in pairs:
        source_cell = f"{col}{VALUE_ROW}"
        header_cell = f"{col}{HEADER_ROW}"
        share = source_value / total * 100.0
        rows.append(
            {
                "indicator_id": "D1",
                "fuel": fuel,
                "year": "2025",
                "financial_year": EXPECTED_YEAR,
                "value": f"{share:.10f}",
                "unit": "%",
                "source_workbook": str(WORKBOOK.relative_to(REPO_ROOT)),
                "sheet": SHEET,
                "source_cell": source_cell,
                "source_year_cell": f"{YEAR_COLUMN}{VALUE_ROW}",
                "source_header_cell": header_cell,
                "source_row_sum_same_units": f"{total:.10f}",
                "formula": (
                    f"100 x {source_cell} / sum(C51:L51); all cells read from "
                    "Figure 2 row 2024-25 at runtime; same-unit scale cancels"
                ),
                "provenance": (
                    f"{SHEET}!{TITLE_CELL} = {title!r}; {SHEET}!{NOTE_CELL} "
                    "states battery charge/discharge and pumped hydro production "
                    "are excluded; 2024-25 is the latest actual row because "
                    "2025-26 is marked with an asterisk"
                ),
            }
        )
    return rows


def write(rows: list[dict[str, str]]) -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    print(f"input: {WORKBOOK.relative_to(REPO_ROOT)}")
    rows = build_rows(load_cells())
    total_share = sum(float(row["value"]) for row in rows)
    if abs(total_share - 100.0) > 5e-9:
        fail(f"D1 shares sum to {total_share}, not 100")
    for row in rows:
        print(
            f"  {row['fuel']}: {float(row['value']):.6f}% " f"({row['sheet']}!{row['source_cell']})"
        )
    print(f"  total share: {total_share:.10f}%")
    write(rows)
    print(f"wrote {len(rows)} rows: {OUT.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
