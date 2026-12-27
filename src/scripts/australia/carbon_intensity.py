#!/usr/bin/env python3
"""AU-NEM C1 per calendar year = Σ TOTAL_EMISSIONS / Σ TOTAL_SENT_OUT_ENERGY from the AEMO CDEII files, in gCO₂e/kWh.

Uses the published NEM rows. Contract years start on the last Sunday of December, so all files are
assembled before calendar years are cut; 2020 (five days) and partial 2026 are
excluded. Fiscal years are printed, not emitted. The June 2014 emission-factor
break does not reach 2021+. Refuses to write unless the QED quarterly CDEII
anchors reconcile.
"""

from __future__ import annotations

import csv
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # src/
from scripts.shared import xlsx_reader  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[3]
CDEII_DIR = REPO_ROOT / "inputs/data/australia/raw/aemo/cdeii"
QED_DIR = REPO_ROOT / "inputs/data/australia/raw/aemo"
OUT = REPO_ROOT / "outputs/australia/script_derivations/carbon_intensity.csv"

NEM = "NEM"
COMPLETE_YEARS = [2021, 2022, 2023, 2024, 2025]

#: 1 t = 1e6 g, 1 MWh = 1e3 kWh.
T_PER_MWH_TO_G_PER_KWH = 1000.0

QED_ANCHORS = {
    1: ("aemo_qed_databook_2026_q1_2026-08-22.xlsx", "Figure 55", "B", "D", 11, 20),
    2: ("aemo_qed_databook_2026_q2_2026-08-22.xlsx", "Figure 55", "B", "D", 11, 21),
    3: ("aemo_qed_databook_2025_q3_2026-08-22.xlsx", "Figure 50", "N", "P", 10, 20),
    4: ("aemo_qed_databook_2025_q4_2026-08-22.xlsx", "Figure 52", "B", "D", 11, 21),
}

QED_SERIES_LABEL = "Emissions Intensity (CDEII)"

#: Same settlement quantities, so anything above float noise is a defect.
RECON_TOL = 1e-9

#: QED Q3 2025 predates the 2025 CDEII file's 2026-01-05 revision. Named so any
#: new divergence still fails.
RECONCILIATION_EXCEPTIONS = {
    (2025, 3): (
        1.0e-3,
        "AEMO settlement revision: QED Q3 2025 (published ~Oct 2025) "
        "pre-dates the 2025 CDEII file (publication stamp 2026-01-05). "
        "The CDEII file is the later and governing figure.",
    ),
}


def parse_date(raw: str) -> dt.date:
    """AEMO has published two formats."""

    head = raw.strip().split(" ")[0]
    for fmt in ("%Y/%m/%d", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(head, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognised SETTLEMENTDATE format: {raw!r}")


def load_daily_nem_energy_and_emissions() -> dict[dt.date, tuple[float, float]]:
    days: dict[dt.date, tuple[float, float]] = {}
    files = sorted(CDEII_DIR.glob("*.csv"))
    print(f"inputs: {CDEII_DIR.relative_to(REPO_ROOT)}")
    for path in files:
        with open(path, newline="", encoding="utf-8-sig") as f:
            raw = list(csv.reader(f))
        header = [r for r in raw if r and r[0] == "I"][0]
        index = {name: i for i, name in enumerate(header)}
        kept = 0
        for row in raw:
            if not row or row[0] != "D":
                continue
            if row[index["REGIONID"]] != NEM:
                continue
            day = parse_date(row[index["SETTLEMENTDATE"]])
            days[day] = (
                float(row[index["TOTAL_SENT_OUT_ENERGY"]]),
                float(row[index["TOTAL_EMISSIONS"]]),
            )
            kept += 1
        print(f"  {path.name}: {kept} NEM rows")
    return days


def aggregate_electricity_and_emissions(days, predicate) -> tuple[float, float, int]:
    energy = emissions = 0.0
    count = 0
    for day, (e, m) in days.items():
        if predicate(day):
            energy += e
            emissions += m
            count += 1
    return energy, emissions, count


def reconcile(days) -> bool:
    print(
        "\nreconciliation against AEMO Quarterly Energy Dynamics "
        "('Emissions Intensity (CDEII)', tCO2e/MWh)"
    )
    ok = True
    for quarter, (rel, sheet, year_col, value_col, first, last) in sorted(QED_ANCHORS.items()):
        path = QED_DIR / rel
        cells = xlsx_reader.cells(path, xlsx_reader.sheets(path)[sheet])
        # Checked so a column reorder cannot silently read the wrong series.
        label = cells.get(f"{value_col}{first - 1}")
        if label != QED_SERIES_LABEL:
            print(
                f"  [FAIL] {rel} [{sheet}] {value_col}{first - 1}: expected "
                f"{QED_SERIES_LABEL!r}, found {label!r}"
            )
            ok = False
            continue
        for row in range(first, last + 1):
            year, published = cells.get(f"{year_col}{row}"), cells.get(f"{value_col}{row}")
            if year is None or published is None:
                continue
            year = int(year)
            if year not in COMPLETE_YEARS:
                continue
            energy, emissions, ndays = aggregate_electricity_and_emissions(
                days, lambda d, y=year, q=quarter: d.year == y and (d.month - 1) // 3 + 1 == q
            )
            if not energy:
                continue
            computed = emissions / energy
            gap = abs(computed - published)
            allowed, why = RECONCILIATION_EXCEPTIONS.get((year, quarter), (RECON_TOL, ""))
            good = gap <= allowed
            ok &= good
            flag = "PASS" if good else "FAIL"
            note = f"  <- declared exception: {why}" if why else ""
            print(
                f"  [{flag}] {year} Q{quarter} ({ndays:2d}d): computed {computed:.10f} "
                f"vs QED {published:.10f}  diff {gap:.2e}{note}"
            )
        print(f"         source: {rel} [{sheet}] column {value_col} = {label!r}")
    return ok


def main() -> int:
    days = load_daily_nem_energy_and_emissions()
    print(f"  assembled: {len(days)} NEM days, " f"{min(days)} .. {max(days)}")

    for year in sorted({d.year for d in days}):
        _, _, n = aggregate_electricity_and_emissions(days, lambda d, y=year: d.year == y)
        expect = 366 if (year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)) else 365
        mark = "complete" if n == expect else "PARTIAL - excluded, not an annual value"
        print(f"  calendar {year}: {n}/{expect} days ({mark})")

    if not reconcile(days):
        print(
            "\nREFUSING TO WRITE: the computed intensities do not reconcile "
            "against the independent QED anchor. Establish which side moved "
            "before emitting anything."
        )
        return 1
    print("  reconciliation holds")

    rows_out = []
    print("\nC1 - NEM-wide annual carbon intensity")
    print(
        f"  {'year':>6} {'sent-out MWh':>18} {'emissions tCO2e':>18} "
        f"{'tCO2e/MWh':>11} {'gCO₂e/kWh':>10}"
    )
    for year in COMPLETE_YEARS:
        energy, emissions, ndays = aggregate_electricity_and_emissions(
            days, lambda d, y=year: d.year == y
        )
        intensity = emissions / energy
        value = round(intensity * T_PER_MWH_TO_G_PER_KWH, 4)
        print(
            f"  {year:>6} {energy:>18.4f} {emissions:>18.4f} "
            f"{intensity:>11.6f} {value:>10.4f}   ({ndays} days)"
        )
        rows_out.append(
            {
                "indicator_id": "C1",
                "zone": "NEM",
                "year": year,
                "value": value,
                "unit": "gCO₂e/kWh",
                "formula": (
                    "1000 x sum(TOTAL_EMISSIONS) / sum(TOTAL_SENT_OUT_ENERGY) over "
                    f"all {ndays} days of calendar {year}, REGIONID=NEM; "
                    "tCO2e/MWh x 1000 -> gCO₂e/kWh"
                ),
                "inputs": f"au_nem_aemo_cdeii ({ndays} daily NEM rows)",
            }
        )

    print("\nfiscal-year (1 July - 30 June) equivalents - PRINTED ONLY, NOT EMITTED")
    print(f"  {'FY ending':>10} {'tCO2e/MWh':>11} {'gCO₂e/kWh':>10}  coverage")
    for fy_end in [2022, 2023, 2024, 2025]:
        start, end = dt.date(fy_end - 1, 7, 1), dt.date(fy_end, 6, 30)
        energy, emissions, ndays = aggregate_electricity_and_emissions(
            days, lambda d, s=start, e=end: s <= d <= e
        )
        expect = (end - start).days + 1
        if not energy:
            continue
        intensity = emissions / energy
        print(
            f"  {fy_end:>10} {intensity:>11.6f} "
            f"{intensity * T_PER_MWH_TO_G_PER_KWH:>10.4f}  {ndays}/{expect} days"
            f"{'' if ndays == expect else '  INCOMPLETE'}"
        )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["indicator_id", "zone", "year", "value", "unit", "formula", "inputs"]
        )
        writer.writeheader()
        writer.writerows(rows_out)
    print(f"\nwrote {OUT.relative_to(REPO_ROOT)}: {len(rows_out)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
