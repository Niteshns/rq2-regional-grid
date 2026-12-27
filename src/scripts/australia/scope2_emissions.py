#!/usr/bin/env python3
"""AU-NEM C2 = A1 × C1 on A1's financial year.

C1 is recomputed over FY25 with australia/carbon_intensity.py's own helpers, since NEM
intensity falls ~6%/yr and a calendar pairing would mix windows. Reported to
A1's 2 s.f. A1 is site consumption and C1 is sent-out (network losses; sent-out versus delivered-electricity mismatch).
"""

from __future__ import annotations

import csv
import datetime as dt
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # src/
from data_loaders.core.selection import RegionalTable  # noqa: E402
from scripts.australia.carbon_intensity import (  # noqa: E402
    T_PER_MWH_TO_G_PER_KWH,
    aggregate_electricity_and_emissions,
    load_daily_nem_energy_and_emissions,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
GATED_CSV = REPO_ROOT / "inputs/data/australia/au_nem_gated_values.csv"
OUT = REPO_ROOT / "outputs/australia/script_derivations/scope2_emissions.csv"


SIGNIFICANT_FIGURES = 2

FIELDNAMES = [
    "indicator_id",
    "value",
    "unit",
    "year",
    "basis_year_convention",
    "window_start",
    "window_end",
    "dc_electricity_consumption_twh",
    "grid_carbon_intensity_g_per_kwh",
    "carbon_intensity_window_days",
    "unrounded_scope2_emissions_mt",
    "significant_figures",
    "formula",
    "provenance",
    "factor_full_precision_g_per_kwh",
]


def fail(message: str) -> None:
    raise SystemExit(f"FAIL: {message}")


def load_electricity_consumption_row() -> dict:
    return RegionalTable(GATED_CSV).take("A1", 2025, "TWh/yr")


def fiscal_year_intensity(days, fy_end: int) -> tuple[Decimal, int]:
    start, end = dt.date(fy_end - 1, 7, 1), dt.date(fy_end, 6, 30)
    energy, emissions, ndays = aggregate_electricity_and_emissions(
        days, lambda d: start <= d <= end
    )
    expected = (end - start).days + 1
    if not energy:
        fail(f"no CDEII coverage for FY ending {fy_end}")
    if ndays != expected:
        fail(
            f"FY ending {fy_end} is INCOMPLETE: {ndays}/{expected} days. A "
            "part-year intensity is not an annual value and is never used as one."
        )
    intensity = Decimal(repr(emissions / energy)) * Decimal(T_PER_MWH_TO_G_PER_KWH)
    return intensity, ndays


def round_significant(value: Decimal, figures: int) -> Decimal:
    if value == 0:
        return value
    quantum = Decimal(1).scaleb(value.adjusted() - figures + 1)
    return value.quantize(quantum)


def main() -> int:
    print(f"input: {GATED_CSV.relative_to(REPO_ROOT)}")
    a1 = load_electricity_consumption_row()
    fy_end = int(a1["year"])
    dc_electricity_consumption_twh = Decimal(a1["value"])
    print(
        f"  A1 row: {dc_electricity_consumption_twh} TWh/yr, year {fy_end}, verified={a1['verified']}"
    )

    days = load_daily_nem_energy_and_emissions()
    c1, ndays = fiscal_year_intensity(days, fy_end)
    start, end = dt.date(fy_end - 1, 7, 1), dt.date(fy_end, 6, 30)

    # 1 TWh × 1 g/kWh = 1e9 g = 1e-3 Mt.
    raw = dc_electricity_consumption_twh * c1 / Decimal(1000)
    value = round_significant(raw, SIGNIFICANT_FIGURES)

    print(f"\nC2 = A1 x C1, both over {start} .. {end}")
    print(f"  A1                       {dc_electricity_consumption_twh} TWh")
    print(f"  C1 (financial year)      {c1:.4f} gCO₂e/kWh   [{ndays} days]")
    print(f"  raw product              {raw:.6f} Mt")
    print(f"  reported ({SIGNIFICANT_FIGURES} sig figs)     {value} MtCO₂e")

    out_row = {
        "indicator_id": "C2",
        "value": str(value),
        "unit": "MtCO₂e/yr",
        "year": str(fy_end),
        "basis_year_convention": "financial year ending 30 June",
        "window_start": start.isoformat(),
        "window_end": end.isoformat(),
        "dc_electricity_consumption_twh": str(dc_electricity_consumption_twh),
        "grid_carbon_intensity_g_per_kwh": f"{c1:.4f}",
        "carbon_intensity_window_days": str(ndays),
        "unrounded_scope2_emissions_mt": f"{raw:.6f}",
        "significant_figures": str(SIGNIFICANT_FIGURES),
        "formula": (
            f"value = round_to_{SIGNIFICANT_FIGURES}_significant_figures("
            f"{dc_electricity_consumption_twh} TWh x {c1:.4f} gCO₂e/kWh / 1000) = {value} MtCO₂e"
        ),
        "factor_full_precision_g_per_kwh": str(c1),
        "provenance": (
            "A1 read from the verified script-derived row in au_nem_gated_values.csv "
            "and checked verified=YES; C1 recomputed over A1's own financial "
            "year from the registered AEMO CDEII files using australia/carbon_intensity.py's "
            "helpers, with full-window coverage asserted before use"
        ),
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerow(out_row)
    print(f"\nwrote {OUT.relative_to(REPO_ROOT)}: 1 row")
    return 0


if __name__ == "__main__":
    sys.exit(main())
