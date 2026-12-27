#!/usr/bin/env python3
"""Norway calculated values -> outputs/norway/script_derivations/derived_values.csv.

B1 uses the Elhub numerator, never NVE (boundary-matching guard: one boundary). D1 drops
Net imports (a source, not a fuel). Each formula is written into the row's
`formula` column.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
ELHUB = (
    REPO_ROOT
    / "inputs/data/norway/raw/elhub/elhub_norway_data_centre_daily_consumption_by_price_area_2026-09-05.csv"
)
SSB = (
    REPO_ROOT
    / "inputs/data/norway/raw/ssb/ssb_annual_electricity_consumption_2009_2025_2026-07-02.csv"
)
# Mirrors the readers' canonical paths so the script runs standalone.
EMBER = (
    REPO_ROOT
    / "inputs/data/shared/raw/ember/ember_yearly_global_electricity_generation_2026-08-27.csv"
)
OUT = REPO_ROOT / "outputs/norway/script_derivations/derived_values.csv"

ZONES = ["NO1", "NO2", "NO3", "NO4", "NO5"]
# 2026 is partial in the extract.
FULL_YEARS = [2022, 2023, 2024, 2025]


def load_csv_rows(path: Path) -> list[dict[str, str]]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def main() -> None:
    rows_out: list[dict[str, object]] = []

    def emit(indicator, value, unit, year, zone, formula, inputs):
        rows_out.append(
            {
                "indicator_id": indicator,
                "zone": zone,
                "year": year,
                "value": value,
                "unit": unit,
                "formula": formula,
                "inputs": inputs,
            }
        )

    elhub = load_csv_rows(ELHUB)
    ssb = {int(r["year"]): r for r in load_csv_rows(SSB)}
    ember = [r for r in load_csv_rows(EMBER) if r["Area"] == "Norway"]
    print("INPUTS")
    print(f"  {ELHUB.relative_to(REPO_ROOT)}  rows={len(elhub)}")
    print(f"  {SSB.relative_to(REPO_ROOT)}  rows={len(ssb)}")
    print(f"  {EMBER.relative_to(REPO_ROOT)}  Norway rows={len(ember)}")

    by_year_zone: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    days: dict[int, set[str]] = defaultdict(set)
    for r in elhub:
        y = int(r["USAGE_DATE"][:4])
        by_year_zone[y][r["PRICE_AREA"]] += float(r["VOLUME_KWH"])
        days[y].add(r["USAGE_DATE"])

    print("\nA1 / B1 / B2")
    for y in FULL_YEARS:
        twh = sum(by_year_zone[y].values()) / 1e9
        emit(
            "A1",
            round(twh, 6),
            "TWh/yr",
            y,
            "NO",
            "sum(Elhub daily VOLUME_KWH, all price areas) / 1e9",
            f"no_elhub_dc_price_area ({len(days[y])} days)",
        )
        net_twh = float(ssb[y]["net_consumption_gwh"]) / 1000.0
        gross_twh = float(ssb[y]["gross_consumption_gwh"]) / 1000.0
        b1 = 100.0 * twh / net_twh
        emit(
            "B1",
            round(b1, 4),
            "%",
            y,
            "NO",
            "100 x A1(Elhub) / SSB 08307 net_consumption_gwh, same year",
            "no_elhub_dc_price_area / no_ssb_08307",
        )
        print(
            f"  {y}: A1={twh:.6f} TWh  B1(net)={b1:.4f}%  "
            f"[gross basis would be {100 * twh / gross_twh:.4f}%]  days={len(days[y])}"
        )
        nat = sum(by_year_zone[y].values())
        for z in ZONES:
            share = 100.0 * by_year_zone[y][z] / nat
            emit(
                "B2",
                round(share, 4),
                "% in top zone",
                y,
                z,
                "100 x sum(VOLUME_KWH for price area) / national sum",
                "no_elhub_dc_price_area",
            )

    # Mirrors src/data_loaders/readers/ember.py's parse rules, for standalone use.
    ci_by_year: dict[int, float] = {}
    print("\nC1 / D1 (Ember)")
    for r in ember:
        if r["Electricity source"] == "Total generation" and r["Emissions intensity (gCO2e/kWh)"]:
            y = int(r["Year"])
            ci_by_year[y] = float(r["Emissions intensity (gCO2e/kWh)"])
            if y in FULL_YEARS:
                emit(
                    "C1",
                    ci_by_year[y],
                    "gCO₂e/kWh",
                    y,
                    "NO",
                    "Ember Norway production life-cycle CO₂e intensity, read directly",
                    "ember_yearly_global",
                )
    # D1 = latest Ember year, as for IE and AU (SG stays at 2024: EMA has no later year).
    D1_YEAR = 2025
    shares_d1 = {
        r["Electricity source"]: float(r["Share of generation (%)"])
        for r in ember
        if int(r["Year"]) == D1_YEAR
        and r["Is aggregated source"] == "False"
        and r["Electricity source"] != "Net imports"
        and r["Share of generation (%)"]
    }
    assert (
        abs(sum(shares_d1.values()) - 100.0) < 0.5
    ), f"{D1_YEAR} generation shares sum to {sum(shares_d1.values()):.3f}, not 100"
    for fuel, share in sorted(shares_d1.items()):
        emit(
            "D1",
            share,
            "% shares",
            D1_YEAR,
            "NO",
            f"Ember Norway generation share, fuel={fuel}",
            "ember_yearly_global",
        )
    print("  C1: " + ", ".join(f"{y}={ci_by_year[y]}" for y in FULL_YEARS if y in ci_by_year))

    print("\nC2 (A1 x C1)")
    for y in FULL_YEARS:
        if y not in ci_by_year:
            continue
        twh = sum(by_year_zone[y].values()) / 1e9
        mt = twh * ci_by_year[y] / 1000.0
        emit(
            "C2",
            round(mt, 6),
            "MtCO₂e/yr",
            y,
            "NO",
            "A1(Elhub) TWh x C1 gCO₂e/kWh / 1000 -> MtCO₂e; A1 series = Elhub "
            "metered (NOT the NVE estimate)",
            "no_elhub_dc_price_area x ember_yearly_global",
        )
        print(f"  {y}: {twh:.6f} TWh x {ci_by_year[y]} = {mt:.6f} MtCO₂e")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f, fieldnames=["indicator_id", "zone", "year", "value", "unit", "formula", "inputs"]
        )
        w.writeheader()
        w.writerows(rows_out)
    print(f"\nwrote {OUT.relative_to(REPO_ROOT)}: {len(rows_out)} rows")


if __name__ == "__main__":
    main()
