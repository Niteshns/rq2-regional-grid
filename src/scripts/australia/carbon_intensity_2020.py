#!/usr/bin/env python3
"""AU-NEM C1 for calendar 2020 from the QED quarterly CDEII anchors.

No CDEII file covers 2020 (contract years start 2020-12-27). Per quarter,
sent-out MWh = 1e6 × emissions Mt / intensity t/MWh; C1 = 1000 × Σemissions / Σenergy.
Gated on reproducing the CDEII C1 for 2021-2024; 2025 is excluded because its
QED Q3 anchor predates the 2026-01-05 CDEII revision. Anchors are the latest
full-precision revisions; the 2020-vintage books are only a vintage check
(Q3 2020 prints emissions to 3 s.f.).
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # src/
from scripts.shared import xlsx_reader  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[3]
QED_DIR = REPO_ROOT / "inputs/data/australia/raw/aemo"
CDEII_C1 = REPO_ROOT / "outputs/australia/script_derivations/carbon_intensity.csv"
OUT = REPO_ROOT / "outputs/australia/script_derivations/carbon_intensity_2020.csv"

TARGET_YEAR = 2020

#: 1 t = 1e6 g, 1 MWh = 1e3 kWh.
T_PER_MWH_TO_G_PER_KWH = 1000.0

#: Applied where energy is formed so the printed energy is right, even though the ratio is scale-free.
MT_TO_T = 1.0e6

#: The four workbook/sheet pairs australia/carbon_intensity.py reconciles against, plus the emissions column.
ANCHORS = {
    1: ("aemo_qed_databook_2026_q1_2026-08-22.xlsx", "Figure 55", "B", "C", "D", 11, 20),
    2: ("aemo_qed_databook_2026_q2_2026-08-22.xlsx", "Figure 55", "B", "C", "D", 11, 21),
    3: ("aemo_qed_databook_2025_q3_2026-08-22.xlsx", "Figure 50", "N", "O", "P", 10, 20),
    4: ("aemo_qed_databook_2025_q4_2026-08-22.xlsx", "Figure 52", "B", "C", "D", 11, 21),
}

#: Checked so a column reorder aborts instead of reading the wrong series.
ANCHOR_EMISSIONS_LABEL = "Emissions"
ANCHOR_INTENSITY_LABEL = "Emissions Intensity (CDEII)"

#: Labels differ between books (Q1 "Emission Intensity", Q3 AEMO's typo
#: "Quaterly emissions"), so each carries its own.
VINTAGE_2020 = {
    1: (
        "aemo_qed_databook_2020_q1_2026-09-04.xlsx",
        "Figure 23",
        "A",
        "B",
        "C",
        8,
        17,
        "Emissions (MtCO2-e)",
        "Emission Intensity (tCO2-e/MWh)",
    ),
    2: (
        "aemo_qed_databook_2020_q2_2026-09-04.xlsx",
        "Figure 29",
        "A",
        "B",
        "C",
        8,
        17,
        "Emissions (MtCO2-e)",
        "Emissions Intensity (tCO2-e/MWh)",
    ),
    3: (
        "aemo_qed_databook_2020_q3_2026-09-04.xlsx",
        "Figure 24",
        "A",
        "B",
        "C",
        8,
        17,
        "Quaterly emissions (LHS axis, MtCO2-e)",
        "Emissions intensity (RHS axis, tCO2-e/MWh)",
    ),
    4: (
        "aemo_qed_databook_2020_q4_2026-09-04.xlsx",
        "Figure 28",
        "A",
        "B",
        "C",
        9,
        18,
        "Emissions (MtCO2-e)",
        "Emissions Intensity (tCO2-e/MWh)",
    ),
}

GATE_YEARS = (2021, 2022, 2023, 2024)

#: gCO₂e/kWh; only the published C1's rounding to four decimals is admissible.
REPRO_TOL = 1.0e-3

DECLARED_DIVERGENCE = {
    2025: (
        "AEMO settlement revision: the Q3 anchor is the QED Q3 2025 "
        "databook (published ~Oct 2025), which pre-dates the 2025 CDEII "
        "file's 2026-01-05 publication stamp. australia/carbon_intensity.py declares "
        "the same divergence by name for the same quarter."
    ),
}


def load_quarterly_series(rel, sheet, year_col, em_col, ci_col, first, last, em_label, ci_label):
    path = QED_DIR / rel
    cells = xlsx_reader.cells(path, xlsx_reader.sheets(path)[sheet])
    for col, expected in ((em_col, em_label), (ci_col, ci_label)):
        found = cells.get(f"{col}{first - 1}")
        if found != expected:
            raise ValueError(
                f"{rel} [{sheet}] {col}{first - 1}: expected {expected!r}, "
                f"found {found!r}. The workbook layout moved, so the anchor "
                f"is no longer reading the series it names"
            )
    out: dict[int, tuple[float, float]] = {}
    for row in range(first, last + 1):
        year = cells.get(f"{year_col}{row}")
        emissions = cells.get(f"{em_col}{row}")
        intensity = cells.get(f"{ci_col}{row}")
        if year is None or emissions is None or intensity is None:
            continue
        year = int(float(year))
        # Some editions repeat a year label (2026 Q1 labels its current quarter with the
        # previous year); the first row wins.
        out.setdefault(year, (float(emissions), float(intensity)))
    return out


def load_anchors(table, em_label=None):
    out = {}
    for quarter, spec in sorted(table.items()):
        if em_label is None:
            rel, sheet, yc, ec, cc, first, last, label_em, ci_label = spec
        else:
            rel, sheet, yc, ec, cc, first, last = spec
            label_em, ci_label = em_label, ANCHOR_INTENSITY_LABEL
        out[quarter] = load_quarterly_series(
            rel, sheet, yc, ec, cc, first, last, label_em, ci_label
        )
        print(
            f"  Q{quarter}: {rel} [{sheet}] cols {yc}/{ec}/{cc} "
            f"rows {first}-{last} -> {len(out[quarter])} years "
            f"({min(out[quarter])}-{max(out[quarter])})"
        )
    return out


def annual(quarters, year):
    emissions = energy = 0.0
    for quarter in (1, 2, 3, 4):
        pair = quarters.get(quarter, {}).get(year)
        if pair is None:
            return None
        mt, intensity = pair
        tonnes = mt * MT_TO_T
        emissions += tonnes
        energy += tonnes / intensity
    return (emissions / energy * T_PER_MWH_TO_G_PER_KWH, emissions, energy)


def cdeii_published() -> dict[int, float]:
    with open(CDEII_C1, newline="", encoding="utf-8") as f:
        return {
            int(r["year"]): float(r["value"])
            for r in csv.DictReader(f)
            if r["indicator_id"] == "C1"
        }


def main() -> int:
    print(f"anchors: {QED_DIR.relative_to(REPO_ROOT)}")
    quarters = load_anchors(ANCHORS, ANCHOR_EMISSIONS_LABEL)

    print(
        "\nreproduction gate: QED quarterly route vs the CDEII route "
        f"(tolerance {REPRO_TOL:g} gCO₂e/kWh)"
    )
    published = cdeii_published()
    ok = True
    for year in GATE_YEARS:
        got = annual(quarters, year)
        want = published.get(year)
        if got is None or want is None:
            print(
                f"  [FAIL] {year}: no value on one of the two routes "
                f"(QED {got is not None}, CDEII {want is not None})"
            )
            ok = False
            continue
        gap = abs(got[0] - want)
        good = gap <= REPRO_TOL
        ok &= good
        print(
            f"  [{'PASS' if good else 'FAIL'}] {year}: QED route "
            f"{got[0]:.4f} vs CDEII {want:.4f}  diff {gap:.2e}"
        )

    for year, (why,) in ((y, (w,)) for y, w in DECLARED_DIVERGENCE.items()):
        got, want = annual(quarters, year), published.get(year)
        if got and want:
            print(
                f"  [note] {year}: QED route {got[0]:.4f} vs CDEII "
                f"{want:.4f}  diff {abs(got[0] - want):.2e}  <- not gated: "
                f"{why}"
            )

    if not ok:
        print(
            "\nREFUSING TO WRITE: the QED quarterly route does not "
            "reproduce the CDEII route on the years where both exist. "
            "Establish which side moved before emitting 2020."
        )
        return 1

    print("\nvintage check: the 2020-vintage databooks against the anchors")
    vintage = load_anchors(VINTAGE_2020)
    moved = []
    for quarter in sorted(vintage):
        as_published = vintage[quarter].get(TARGET_YEAR)
        latest = quarters[quarter].get(TARGET_YEAR)
        if as_published is None or latest is None:
            continue
        d_em = latest[0] - as_published[0]
        d_ci = latest[1] - as_published[1]
        state = (
            "unchanged"
            if abs(d_ci) < 1e-12 and abs(d_em) < 1e-12
            else f"MOVED (emissions {d_em:+.6e} Mt, intensity {d_ci:+.6e})"
        )
        if "MOVED" in state:
            moved.append(
                f"Q{quarter} {as_published[0]:g} Mt / {as_published[1]:.7f} "
                f"as published -> {latest[0]:.8g} Mt / {latest[1]:.7f} latest"
            )
        print(
            f"  Q{quarter} {TARGET_YEAR}: as published "
            f"{as_published[0]:.6f} Mt / {as_published[1]:.7f} t/MWh; "
            f"latest {latest[0]:.6f} Mt / {latest[1]:.7f} t/MWh ({state})"
        )

    vintage_only = annual(vintage, TARGET_YEAR)
    if vintage_only:
        print(
            f"  {TARGET_YEAR} assembled from {TARGET_YEAR}-vintage cells "
            f"alone: {vintage_only[0]:.4f} gCO₂e/kWh"
        )

    result = annual(quarters, TARGET_YEAR)
    if result is None:
        print(
            f"\nREFUSING TO WRITE: the anchors do not carry all four " f"quarters of {TARGET_YEAR}."
        )
        return 1
    value, emissions, energy = result
    rounded = round(value, 4)

    print(f"\nC1: NEM-wide annual carbon intensity, calendar {TARGET_YEAR}")
    print(f"  {'quarter':>8} {'emissions tCO2e':>18} {'sent-out MWh':>18} " f"{'tCO2e/MWh':>11}")
    for quarter in (1, 2, 3, 4):
        mt, intensity = quarters[quarter][TARGET_YEAR]
        tonnes = mt * MT_TO_T
        print(
            f"  {'Q' + str(quarter):>8} {tonnes:>18.4f} "
            f"{tonnes / intensity:>18.4f} {intensity:>11.7f}"
        )
    print(
        f"  {'year':>8} {emissions:>18.4f} {energy:>18.4f} "
        f"{emissions / energy:>11.7f}   -> {rounded} gCO₂e/kWh"
    )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    anchor_cells = "; ".join(
        f"Q{q}: {ANCHORS[q][0]} [{ANCHORS[q][1]}] " f"{ANCHORS[q][3]}/{ANCHORS[q][4]}"
        for q in (1, 2, 3, 4)
    )
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "indicator_id",
                "zone",
                "year",
                "value",
                "unit",
                "formula",
                "inputs",
                "vintage_check",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "indicator_id": "C1",
                "zone": "NEM",
                "year": TARGET_YEAR,
                "value": rounded,
                "unit": "gCO₂e/kWh",
                "formula": (
                    "1000 x sum(quarterly TOTAL_EMISSIONS) / sum(quarterly "
                    "TOTAL_EMISSIONS / published CDEII intensity) over the four "
                    f"calendar quarters of {TARGET_YEAR}, NEM-wide; "
                    "tCO2e/MWh x 1000 -> gCO₂e/kWh. Ratio of annual totals, never "
                    "a mean of the four quarterly indices"
                ),
                "inputs": f"au_nem_aemo_qed ({anchor_cells})",
                "vintage_check": (
                    (
                        "; ".join(moved)
                        if moved
                        else "no movement between the 2020-vintage databooks and the " "anchors"
                    )
                    + (
                        f"; the same four quarters read from {TARGET_YEAR}-vintage "
                        f"cells alone give {vintage_only[0]:.4f} gCO₂e/kWh"
                        if vintage_only
                        else ""
                    )
                ),
            }
        )
    print(f"\nwrote {OUT.relative_to(REPO_ROOT)}: 1 row")
    return 0


if __name__ == "__main__":
    sys.exit(main())
