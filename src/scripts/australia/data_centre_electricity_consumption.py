#!/usr/bin/env python3
"""AU-NEM A1 = Oxford's printed FY25 Australia total (3.9 TWh) × NEM share (98%).

The verified A1 row supplies the national total and the NEM percentage. Reported to
the inputs' 2 significant figures (3.8 TWh); the rounding interval goes in
prose, not unc_low/unc_high (methodology rule 4: preserve meaning).
"""

from __future__ import annotations

import csv
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # src/
from data_loaders.core.selection import RegionalTable  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[3]
GATED_CSV = REPO_ROOT / "inputs/data/australia/au_nem_gated_values.csv"
OUT = REPO_ROOT / "outputs/australia/script_derivations/data_centre_electricity_consumption.csv"


SIGNIFICANT_FIGURES = 2

FIELDNAMES = [
    "indicator_id",
    "value",
    "unit",
    "year",
    "boundary",
    "australia_electricity_consumption_twh",
    "nem_share_pct",
    "unrounded_electricity_consumption_twh",
    "significant_figures",
    "rounding_interval_low_twh",
    "rounding_interval_high_twh",
    "source_row_basis",
    "source_row_page",
    "formula",
    "provenance",
]


def fail(message: str) -> None:
    raise SystemExit(f"FAIL: {message}")


def load_source_row() -> dict:
    return RegionalTable(GATED_CSV).take("A1", 2025, "TWh/yr", "national")


def parse_inputs(row: dict) -> tuple[Decimal, Decimal]:
    if row["unit"] != "TWh/yr" or row["year"] != "2025":
        fail("expected FY2025 Australia consumption in TWh/yr")
    try:
        australia = Decimal(row["value"])
        nem_share = Decimal(row["nem_share_pct"])
    except (InvalidOperation, KeyError, TypeError):
        fail("A1 requires numeric value and nem_share_pct fields")
    if not nem_share.is_finite() or not 0 < nem_share <= 100:
        fail(f"NEM share {nem_share} is not a percentage")
    if not australia.is_finite() or australia <= 0:
        fail(f"invalid Australia total {australia}")
    return australia, nem_share


def round_significant(value: Decimal, figures: int) -> Decimal:
    if value == 0:
        return value
    exponent = value.adjusted()  # floor(log10(|value|))
    quantum = Decimal(1).scaleb(exponent - figures + 1)
    return value.quantize(quantum)


def rounding_interval(australia: Decimal, share: Decimal) -> tuple[Decimal, Decimal]:
    def half_step(value: Decimal) -> Decimal:
        return Decimal(1).scaleb(value.as_tuple().exponent) / 2

    a_lo, a_hi = australia - half_step(australia), australia + half_step(australia)
    s_lo, s_hi = share - half_step(share), share + half_step(share)
    return (a_lo * s_lo / 100, a_hi * s_hi / 100)


def main() -> int:
    print(f"input: {GATED_CSV.relative_to(REPO_ROOT)}")
    row = load_source_row()
    print(
        f"  source row: A1, year {row['year']}, verified={row['verified']}, "
        f"page {row['page_or_cell']}"
    )

    australia, share = parse_inputs(row)
    print(f"  verified inputs: {australia} TWh x {share}%")

    raw = australia * share / 100
    value = round_significant(raw, SIGNIFICANT_FIGURES)
    lo, hi = rounding_interval(australia, share)

    print("\nA1 on the NEM boundary")
    print(f"  raw product              {raw}")
    print(f"  reported ({SIGNIFICANT_FIGURES} sig figs)     {value} TWh")
    print(
        f"  rounding interval        [{lo:.4f}, {hi:.4f}] TWh "
        "(propagated -- prose only, never unc_low/unc_high)"
    )

    out_row = {
        "indicator_id": "A1",
        "value": str(value),
        "unit": "TWh/yr",
        "year": row["year"],
        "boundary": "AU_NEM (NSW/ACT, QLD, SA, TAS, VIC)",
        "australia_electricity_consumption_twh": str(australia),
        "nem_share_pct": str(share),
        "unrounded_electricity_consumption_twh": str(raw),
        "significant_figures": str(SIGNIFICANT_FIGURES),
        "rounding_interval_low_twh": f"{lo:.6f}",
        "rounding_interval_high_twh": f"{hi:.6f}",
        "source_row_basis": row["basis"],
        "source_row_page": row["page_or_cell"],
        "formula": (
            f"value = round_to_{SIGNIFICANT_FIGURES}_significant_figures("
            f"{australia} TWh x {share} / 100) = {value} TWh"
        ),
        "provenance": f"Verified Australian A1 row in {GATED_CSV.name}, value and nem_share_pct.",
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
