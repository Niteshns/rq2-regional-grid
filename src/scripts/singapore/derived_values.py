#!/usr/bin/env python3
"""Singapore values calculated from EMA SES 2025 -> outputs/singapore/script_derivations/derived_values.csv.

Values are read from the tidy workbook and re-asserted against the tabular one
(finer in some years; nil written as "-"). C1 = T2.4 GEF × 1000, transcribed and
never computed from shares. D1 = T2.2 shares, verbatim, asserted to sum to 100.
The NEA carbon-intensity CSV (1-3% above the GEF, undocumented basis) is not used.
"""

from __future__ import annotations

import csv
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from scripts.shared.workbook import (  # noqa: E402
    Workbook,
    WorkbookLayoutError,
)

RAW = REPO_ROOT / "inputs/data/singapore/raw"

SES_TIDY = RAW / "ema/ema_singapore_energy_statistics_tidy_2025_2026-08-25.xlsx"

SES_TABULAR = RAW / "ema/ema_singapore_energy_statistics_tabular_2025_2026-08-25.xlsx"

SES_FIRST_YEAR, SES_LAST_YEAR = 2005, 2024

#: SES T2.2 order. "Others" is published (note c: waste, biomass, imports), not computed.
FUEL_LABELS = ["Petroleum Products", "Natural Gas", "Coal", "Solar PV", "Others"]

#: Its cells must agree exactly across both layouts.
D1_YEAR = 2024


def round_half_up(value: float, places: int) -> float:
    """Statistics offices print half-up; round() is half-to-even on binary floats."""

    quantum = Decimal(1).scaleb(-places)
    return float(Decimal(repr(value)).quantize(quantum, rounding=ROUND_HALF_UP))


def tidy_rows(wb: Workbook, sheet: str) -> list[dict[str, str]]:
    """Header from row 1; single-cell footnote rows are dropped."""

    cells = wb.sheet(sheet)
    header: dict[str, str] = {}
    body: dict[int, dict[str, str]] = {}
    for ref, (_kind, text) in cells.items():
        column = "".join(c for c in ref if c.isalpha())
        row = int("".join(c for c in ref if c.isdigit()))
        if row == 1:
            header[column] = text
        else:
            body.setdefault(row, {})[column] = text
    out = []
    for row in sorted(body):
        record = {header[c]: v for c, v in body[row].items() if c in header}
        if len(record) == len(header):
            out.append(record)
    return out


def tabular_year_columns(wb: Workbook, sheet: str, header_row: int) -> dict[int, str]:
    cells = wb.sheet(sheet)
    out: dict[int, str] = {}
    for ref, (_kind, text) in cells.items():
        row = int("".join(c for c in ref if c.isdigit()))
        if row != header_row:
            continue
        try:
            year = int(float(text))
        except ValueError:
            continue  # "1H 2025" and the caption cells
        if SES_FIRST_YEAR <= year <= SES_LAST_YEAR:
            if year in out:
                raise WorkbookLayoutError(f"duplicate {sheet} year {year}")
            out[year] = "".join(c for c in ref if c.isalpha())
    return out


OUT = REPO_ROOT / "outputs/singapore/script_derivations/derived_values.csv"
#: Baseline of the A1 record's "~9x since 2005" claim.
ICT_BASELINE_YEAR = 2005

#: Five most recent complete years, matching AU; T2.4 stops at 2024.
C1_YEARS = [2020, 2021, 2022, 2023, 2024]

FIELDNAMES = [
    "indicator_id",
    "role",
    "label",
    "year",
    "value",
    "unit",
    "cell",
    "formula",
    "inputs",
]


def emit(rows, indicator_id, role, label, year, value, unit, cell, formula, inputs):
    rows.append(
        {
            "indicator_id": indicator_id,
            "role": role,
            "label": label,
            "year": year,
            "value": value,
            "unit": unit,
            "cell": cell,
            "formula": formula,
            "inputs": inputs,
        }
    )


def estimate_carbon_intensity(rows, tidy: Workbook, tabular: Workbook) -> None:
    gef = {}
    for r in tidy_rows(tidy, "T2.4"):
        year = int(float(r["year"]))
        if year in gef:
            raise WorkbookLayoutError(f"duplicate tidy T2.4 year {year}")
        gef[year] = float(r["grid_emission_factor_kgco2-per-kwh"])
    columns = tabular_year_columns(tabular, "T2.4", header_row=4)
    for year in C1_YEARS:
        if year not in gef:
            raise WorkbookLayoutError(f"SES T2.4 has no year {year}")
        printed = float(tabular.text("T2.4", f"{columns[year]}6"))
        if printed != gef[year]:
            raise WorkbookLayoutError(f"SES T2.4 {year}: tidy {gef[year]} vs tabular {printed}")
        emit(
            rows,
            "C1",
            "emitted",
            "grid_emission_factor",
            year,
            round(gef[year] * 1000.0, 6),
            "gCO₂/kWh",
            f"T2.4!{columns[year]}6",
            f"SES 2025 T2.4 Grid Emission Factor {gef[year]} kg CO2/kWh " "x 1000 -> gCO2/kWh",
            "sg_ema_ses_2025 (T2.4, 20 years)",
        )


def estimate_generation_mix(rows, tidy: Workbook, tabular: Workbook) -> None:
    shares: dict[str, float] = {}
    for r in tidy_rows(tidy, "T2.2"):
        try:
            year = int(float(r["year"]))
        except ValueError:
            continue
        if year == D1_YEAR:
            shares[r["energy_products"]] = float(r["percentage"])
    if list(shares) != FUEL_LABELS:
        raise WorkbookLayoutError(
            f"SES T2.2 {D1_YEAR} fuels are {list(shares)}, expected {FUEL_LABELS}"
        )
    total = sum(shares.values())
    if round_half_up(total, 6) != 100.0:
        raise WorkbookLayoutError(
            f"SES T2.2 {D1_YEAR} shares sum to {total}, not 100. The shares are "
            "carried verbatim and are never renormalised, so this must be "
            "resolved against the workbook, not absorbed."
        )
    columns = tabular_year_columns(tabular, "T2.2", header_row=4)
    for offset, fuel in enumerate(FUEL_LABELS):
        cell = f"{columns[D1_YEAR]}{6 + offset}"
        printed = tabular.text("T2.2", cell)
        printed_value = 0.0 if printed == "-" else float(printed)
        if printed_value != shares[fuel]:
            raise WorkbookLayoutError(
                f"SES T2.2 {D1_YEAR} {fuel}: tidy {shares[fuel]} vs tabular " f"{printed_value}"
            )
        emit(
            rows,
            "D1",
            "emitted",
            f"generation_share_{fuel.lower().replace(' ', '_')}",
            D1_YEAR,
            shares[fuel],
            "%",
            f"T2.2!{cell}",
            f"SES 2025 T2.2 Annual Fuel Mix (Output Method), {fuel} "
            f"{D1_YEAR} = {shares[fuel]}% (verbatim; the five shares sum to "
            f"{round_half_up(total, 1)})",
            "sg_ema_ses_2025 (T2.2, 5 fuels)",
        )


def estimate_system_context(rows, tabular: Workbook) -> None:
    """Context rows only, so the absences can name the denominators already in hand."""

    balance_columns = tabular_year_columns(tabular, "T4.1", header_row=4)
    consumption_cell = f"{balance_columns[D1_YEAR]}21"
    emit(
        rows,
        "B1",
        "context",
        "denominator_total_final_electricity_consumption",
        D1_YEAR,
        round_half_up(float(tabular.text("T4.1", consumption_cell)), 1),
        "GWh",
        f"T4.1!{consumption_cell}",
        "SES 2025 T4.1 Total Final Energy Consumption (electricity balance), "
        "annual consumption context. The government reports the 2024 share "
        "only as slightly above 10%.",
        "sg_ema_ses_2025 (T4.1)",
    )
    generation_cell = f"{balance_columns[D1_YEAR]}14"
    emit(
        rows,
        "B1",
        "context",
        "denominator_alternative_electricity_generation",
        D1_YEAR,
        round_half_up(float(tabular.text("T4.1", generation_cell)), 1),
        "GWh",
        f"T4.1!{generation_cell}",
        "SES 2025 T4.1 Electricity Generation, the OTHER candidate B1 "
        "denominator, ~3.4% larger than final consumption. Recorded so the "
        "choice between them is a stated decision rather than whichever cell "
        "was nearest (boundary-matching guard).",
        "sg_ema_ses_2025 (T4.1)",
    )

    peak_columns = {}
    for ref_row in range(6, 40):
        try:
            year = int(float(tabular.text("T2.3", f"A{ref_row}")))
        except (WorkbookLayoutError, ValueError):
            continue
        peak_columns[year] = ref_row
    if D1_YEAR not in peak_columns:
        raise WorkbookLayoutError(f"SES T2.3 has no year {D1_YEAR}")
    row_index = peak_columns[D1_YEAR]
    monthly = {}
    for column in "BCDEFGHIJKLM":
        try:
            monthly[column] = float(tabular.text("T2.3", f"{column}{row_index}"))
        except WorkbookLayoutError:
            continue
    peak_cell = max(monthly, key=lambda c: monthly[c])
    emit(
        rows,
        "B1",
        "context",
        "denominator_system_peak_demand",
        D1_YEAR,
        monthly[peak_cell],
        "MW",
        f"T2.3!{peak_cell}{row_index}",
        f"SES 2025 T2.3 Peak System Demand, highest of the {len(monthly)} "
        f"monthly peaks in {D1_YEAR}, the B1 peak-basis denominator. Not "
        "emitted: no Singapore data-centre coincident peak series exists, and "
        "deriving one from annual energy would require inventing a load "
        "factor (contract B1).",
        "sg_ema_ses_2025 (T2.3)",
    )

    # Some cells are cached formulas with float noise; context rows are rounded to
    # the printed 1 dp.
    ict_columns = tabular_year_columns(tabular, "T3.2", header_row=4)
    ict_cell = f"{ict_columns[D1_YEAR]}17"
    if tabular.text("T3.2", "A17") != "Information and Communications":
        raise WorkbookLayoutError(
            f"SES T3.2!A17 is {tabular.text('T3.2', 'A17')!r}, not the "
            "Information and Communications sub-sector"
        )
    baseline_cell = f"{ict_columns[ICT_BASELINE_YEAR]}17"
    emit(
        rows,
        "A1",
        "context",
        "refused_proxy_ict_subsector_consumption_baseline",
        ICT_BASELINE_YEAR,
        round_half_up(float(tabular.text("T3.2", baseline_cell)), 1),
        "GWh",
        f"T3.2!{baseline_cell}",
        "SES 2025 T3.2 Information and Communications sub-sector electricity "
        f"consumption in {ICT_BASELINE_YEAR}, the baseline the A1 record's "
        "'~9x growth' claim is measured from. Refused as an A1 numerator for "
        "the same reason as the current-year row below.",
        "sg_ema_ses_2025 (T3.2)",
    )
    emit(
        rows,
        "A1",
        "context",
        "refused_proxy_ict_subsector_consumption",
        D1_YEAR,
        round_half_up(float(tabular.text("T3.2", ict_cell)), 1),
        "GWh",
        f"T3.2!{ict_cell}",
        "SES 2025 T3.2 Information and Communications sub-sector electricity "
        "consumption, REFUSED as an A1 numerator. It is a whole ISIC "
        "sub-sector, not data centres, and contract B1 names the "
        "broader-category substitution as the common invalidating error. "
        "Recorded so the refusal is auditable, not so the number is used.",
        "sg_ema_ses_2025 (T3.2)",
    )


def main() -> int:
    for path in (SES_TIDY, SES_TABULAR):
        print(f"  input: {path.relative_to(REPO_ROOT)}")
    tidy, tabular = Workbook(SES_TIDY), Workbook(SES_TABULAR)
    print(
        f"  input rows: SES tidy T2.4 = {len(tidy_rows(tidy, 'T2.4'))}, "
        f"T2.2 = {len(tidy_rows(tidy, 'T2.2'))}"
    )

    rows: list[dict] = []
    estimate_carbon_intensity(rows, tidy, tabular)
    estimate_generation_mix(rows, tidy, tabular)
    estimate_system_context(rows, tabular)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)

    emitted = sum(1 for r in rows if r["role"] == "emitted")
    print(
        f"  wrote {OUT.relative_to(REPO_ROOT)}: {len(rows)} rows "
        f"({emitted} emitted, {len(rows) - emitted} context)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
