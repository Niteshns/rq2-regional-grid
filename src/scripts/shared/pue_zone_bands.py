#!/usr/bin/env python3
"""Extract per-climate-zone PUE bands from the Lei & Masanet 2022 dataset.

Source: inputs/data/shared/raw/lei_masanet/lei_masanet_climate_and_technology_pue_dataset_2022_2026-08-13.xlsx, the paper's supplementary dataset
(github.com/nuoaleon/Data-Center-Water-footprint), sha256
adc2a6ca4ad96fb735361177483c27b829070031956ce6b63317b68bb86d0e96. It is the
numeric backing for Fig. 5: read the cells, not estimated chart values
(methodology rule 2: explain each value).
Cases 1-2 (hyperscale) only. The midpoint is the one derived value, licensed by
reproducing the paper's printed "1.12-1.25" span (p.7).
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from scripts.shared.workbook import Workbook, sha256_of  # noqa: E402

DEFAULT_WORKBOOK = (
    REPO_ROOT
    / "inputs/data/shared/raw/lei_masanet/lei_masanet_climate_and_technology_pue_dataset_2022_2026-08-13.xlsx"
)
DEFAULT_OUT = REPO_ROOT / "outputs/shared/script_derivations/pue_zone_bands.csv"

SHEET = "Sheet1"
HEADER = ["PUE", "WUE", "Climate Zone", "Case", "Quantile"]

#: Table 2 p.4: case 1 = airside economizer + adiabatic (+ chiller);
#: case 2 = waterside economizer (+ chiller).
HYPERSCALE_CASES = (1, 2)

CASE_LABEL = {
    1: "airside economizer + adiabatic cooling + (water-cooled chiller)",
    2: "waterside economizer + (water-cooled chiller)",
}

PAPER_SENTENCE_SPAN = (1.12, 1.25)
EXPECTED_MIDPOINT_SPAN = {1: (1.126, 1.255), 2: (1.128, 1.199)}
TOLERANCE = 0.001

#: Ireland's 1.18 must fall inside the 4A case-1 band to count as corroborated.
IE_ZONE, IE_CENTRAL = "4A", 1.18

HOT_HUMID_SURVEY_PUE_ANCHOR = 1.42

FIELDNAMES = [
    "climate_zone",
    "dc_case",
    "cooling_configuration",
    "pue_5th",
    "pue_95th",
    "pue_midpoint",
]


class DatasetLayoutError(RuntimeError):
    """Always fatal: a partial extract would look transcribed without being so."""


def load_workbook_rows(wb: Workbook) -> dict[tuple[str, int, str], float]:
    cells = wb.sheet(SHEET)
    by_row: dict[int, dict[str, str]] = {}
    for ref, (_ctype, text) in cells.items():
        m = re.match(r"([A-Z]+)(\d+)$", ref)
        if m:
            by_row.setdefault(int(m.group(2)), {})[m.group(1)] = text

    header = [by_row.get(1, {}).get(col, "") for col in "ABCDE"]
    if header != HEADER:
        raise DatasetLayoutError(
            f"header row is {header!r}, expected {HEADER!r}. The dataset's " "columns have moved"
        )

    out: dict[tuple[str, int, str], float] = {}
    for r in sorted(by_row):
        if r == 1:
            continue
        row = by_row[r]
        missing = [c for c in "ACDE" if c not in row]
        if missing:
            raise DatasetLayoutError(f"row {r} is missing column(s) {missing}")
        key = (row["C"], int(row["D"]), row["E"])
        if key in out:
            raise DatasetLayoutError(f"duplicate zone/case/quantile at row {r}: {key}")
        out[key] = float(row["A"])

    if len(out) != 300:
        raise DatasetLayoutError(
            f"read {len(out)} data rows, expected 300 " "(10 cases x 15 zones x 2 quantiles)"
        )
    return out


def zones_of(data: dict) -> list[str]:
    zones = sorted({z for z, _c, _q in data})
    if len(zones) != 15:
        raise DatasetLayoutError(f"{len(zones)} climate zones, expected 15")
    return zones


def band(data: dict, zone: str, case: int) -> tuple[float, float]:
    try:
        lo, hi = data[(zone, case, "5th")], data[(zone, case, "95th")]
    except KeyError as exc:
        raise DatasetLayoutError(f"no PUE for zone/case/quantile {exc.args[0]}")
    if lo > hi:
        raise DatasetLayoutError(f"{zone} case {case}: 5th {lo} > 95th {hi}")
    return lo, hi


def midpoint(data: dict, zone: str, case: int) -> float:
    lo, hi = band(data, zone, case)
    return (lo + hi) / 2


def verify(data: dict) -> list[str]:
    problems: list[str] = []
    zones = zones_of(data)

    # 1. Midpoint spans reproduce the paper's printed sentence.
    for case, (want_lo, want_hi) in EXPECTED_MIDPOINT_SPAN.items():
        mids = {z: midpoint(data, z, case) for z in zones}
        got_lo, got_hi = min(mids.values()), max(mids.values())
        if abs(got_lo - want_lo) > TOLERANCE or abs(got_hi - want_hi) > TOLERANCE:
            problems.append(
                f"case {case} midpoint span is {got_lo:.4f}-{got_hi:.4f}, "
                f"expected ~{want_lo}-{want_hi}"
            )
    both = [midpoint(data, z, c) for z in zones for c in HYPERSCALE_CASES]
    lo, hi = min(both), max(both)
    # Truncation, not rounding: only truncation reproduces both printed endpoints
    # (1.1256 -> 1.12, 1.2552 -> 1.25).
    trunc = (int(lo * 100) / 100, int(hi * 100) / 100)
    if trunc != PAPER_SENTENCE_SPAN:
        problems.append(
            f"cases 1+2 midpoints span {lo:.4f}-{hi:.4f}, truncating to "
            f"{trunc[0]}-{trunc[1]}, which is not the paper's printed "
            f"{PAPER_SENTENCE_SPAN[0]}-{PAPER_SENTENCE_SPAN[1]} (p.7). The "
            "midpoint convention is not licensed by the paper and must not "
            "be used"
        )

    # 2. Ireland's central sits inside its zone's hyperscale band.
    ie_lo, ie_hi = band(data, IE_ZONE, 1)
    if not ie_lo <= IE_CENTRAL <= ie_hi:
        problems.append(
            f"IE {IE_ZONE} case 1 band [{ie_lo:.4f}, {ie_hi:.4f}] does not "
            f"contain the frozen D2 central {IE_CENTRAL}"
        )

    # 3. No hyperscale configuration reaches the hot-humid survey anchor.
    worst = max(band(data, z, c)[1] for z in zones for c in HYPERSCALE_CASES)
    if worst >= HOT_HUMID_SURVEY_PUE_ANCHOR:
        problems.append(
            f"a case-1/case-2 95th value reaches {worst:.4f} >= " f"{HOT_HUMID_SURVEY_PUE_ANCHOR}"
        )
    return problems


def extract(data: dict) -> list[dict]:
    rows = []
    for zone in zones_of(data):
        for case in HYPERSCALE_CASES:
            lo, hi = band(data, zone, case)
            rows.append(
                {
                    "climate_zone": zone,
                    "dc_case": case,
                    "cooling_configuration": CASE_LABEL[case],
                    "pue_5th": f"{lo:.6f}",
                    "pue_95th": f"{hi:.6f}",
                    "pue_midpoint": f"{(lo + hi) / 2:.6f}",
                }
            )
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--workbook", type=Path, default=DEFAULT_WORKBOOK)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument(
        "--check-only", action="store_true", help="run the assertions and write nothing"
    )
    args = ap.parse_args(argv)

    try:
        wb = Workbook(args.workbook)
        data = load_workbook_rows(wb)
        problems = verify(data)
    except DatasetLayoutError as exc:
        print(f"ABORT: {exc}", file=sys.stderr)
        return 2

    print(f"source:  {args.workbook.relative_to(REPO_ROOT)}")
    print(f"sha256:  {sha256_of(args.workbook)}")
    print(f"rows:    {len(data)} (10 cases x 15 zones x 2 quantiles)")

    zones = zones_of(data)
    for case in HYPERSCALE_CASES:
        mids = {z: midpoint(data, z, case) for z in zones}
        print(
            f"  case {case} midpoint span: {min(mids.values()):.4f} "
            f"({min(mids, key=mids.get)}) to {max(mids.values()):.4f} "
            f"({max(mids, key=mids.get)})"
        )
    ie_lo, ie_hi = band(data, IE_ZONE, 1)
    print(
        f"  IE {IE_ZONE} case 1 band: [{ie_lo:.4f}, {ie_hi:.4f}] "
        f"contains {IE_CENTRAL}: {ie_lo <= IE_CENTRAL <= ie_hi}"
    )
    worst = max(band(data, z, c)[1] for z in zones for c in HYPERSCALE_CASES)
    print(
        f"  highest case-1/2 95th anywhere: {worst:.4f} "
        f"(< {HOT_HUMID_SURVEY_PUE_ANCHOR}: {worst < HOT_HUMID_SURVEY_PUE_ANCHOR})"
    )

    if problems:
        for p in problems:
            print(f"  FAILED: {p}", file=sys.stderr)
        print("ABORT: verification failed; nothing written.", file=sys.stderr)
        return 2
    print("  all three assertions: PASS")

    if args.check_only:
        return 0

    rows = extract(data)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDNAMES)
        w.writeheader()
        w.writerows(rows)
    print(f"\nwrote {len(rows)} rows -> {args.out.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
