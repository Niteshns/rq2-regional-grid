#!/usr/bin/env python3
"""Every emitted fuel= token must appear verbatim in the published fuel vocabulary of the source the record cites.

No normalisation or substring matching; an unregistered source fails.
Eligible Ember series must contain the complete common fuel set.
"""

from __future__ import annotations

import csv
import glob
import re
import sys
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path
from typing import Callable

REPO_ROOT = Path(__file__).resolve().parents[3]

FUEL = re.compile(r"fuel=([^;]+)")

#: Ember flags roll-ups (Renewables, Fossil, ...) in the fuel column; emitting
#: one beside its members double-counts.
EMBER_CSV = (
    REPO_ROOT
    / "inputs/data/shared/raw/ember/ember_yearly_global_electricity_generation_2026-08-27.csv"
)
EMBER_AREA = {"IE": "Ireland", "NO": "Norway"}


@dataclass(frozen=True)
class Vocabulary:
    """read returns (labels, aggregates); an empty aggregates set means the source makes no such claim."""

    describe: str
    read: Callable[[str, str], tuple[set[str], set[str]]]


@lru_cache(maxsize=None)
def _ember(region: str, year: str) -> tuple[set[str], set[str]]:
    area = EMBER_AREA.get(region)
    if area is None:
        raise KeyError(
            f"region {region} cites an Ember source but has no area mapping; "
            f"add it to EMBER_AREA rather than letting the region skip."
        )
    labels: set[str] = set()
    aggregates: set[str] = set()
    with open(EMBER_CSV, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["Area"] != area or row["Year"] != year:
                continue
            label = row["Electricity source"].strip()
            labels.add(label)
            if row["Is aggregated source"].strip().lower() in {"true", "1", "yes"}:
                aggregates.add(label)
    return labels, aggregates


@lru_cache(maxsize=None)
def _ses_t22(region: str, year: str) -> tuple[set[str], set[str]]:
    from openpyxl import load_workbook

    path = (
        REPO_ROOT
        / "inputs/data/singapore/raw/ema/ema_singapore_energy_statistics_tidy_2025_2026-08-25.xlsx"
    )
    wb = load_workbook(path, read_only=True, data_only=True)
    rows = wb["T2.2"].iter_rows(values_only=True)
    header = [str(h).strip() if h is not None else "" for h in next(rows)]
    yi, fi = header.index("year"), header.index("energy_products")
    labels = {str(r[fi]).strip() for r in rows if r[fi] is not None and str(r[yi]).strip() == year}
    wb.close()
    return labels, set()


@lru_cache(maxsize=None)
def _isp_figure2(region: str, year: str) -> tuple[set[str], set[str]]:
    """Fuels are a header row located by its Year cell, since AEMO reflows these sheets."""

    from openpyxl import load_workbook

    path = REPO_ROOT / "inputs/data/australia/raw/aemo/aemo_isp_chart_data_2026_2026-08-22.xlsx"
    wb = load_workbook(path, read_only=True, data_only=True)
    labels: set[str] = set()
    for row in wb["Figure 2"].iter_rows(values_only=True):
        cells = [str(c).strip() if c is not None else "" for c in row]
        if "Year" in cells:
            i = cells.index("Year")
            labels = {c for c in cells[i + 1 :] if c}
            break
    wb.close()
    if not labels:
        raise LookupError(
            "aemo_isp_chart_data_2026_2026-08-22.xlsx 'Figure 2': no header row containing "
            "'Year' was found. The sheet layout changed; re-read it before "
            "trusting any label check against it."
        )
    return labels, set()


VOCABULARIES: dict[str, Vocabulary] = {
    "ember_yearly_global": Vocabulary(
        "Ember global release, column 'Electricity source', "
        "filtered to the record's Area and Year",
        _ember,
    ),
    "sg_ema_ses_2025": Vocabulary(
        "EMA SES 2025 SES_tidy.xlsx sheet T2.2, column 'energy_products', "
        "filtered to the record's year",
        _ses_t22,
    ),
    "au_nem_aemo_isp_2026_chart_data": Vocabulary(
        "AEMO aemo_isp_chart_data_2026_2026-08-22.xlsx sheet 'Figure 2', the header row "
        "opened by the 'Year' cell",
        _isp_figure2,
    ),
}


COMMON = {
    "Bioenergy",
    "Coal",
    "Gas",
    "Hydro",
    "Nuclear",
    "Other fossil",
    "Other renewables",
    "Solar",
    "Wind",
}


def check_mix(shares):
    if len(shares) != len(COMMON) or {k for k, _ in shares} != COMMON:
        raise ValueError("Missing, duplicate or unallocated common fuel")
    try:
        values = [Decimal(v) for _, v in shares]
    except InvalidOperation as error:
        raise ValueError("Invalid share") from error
    if not all(v.is_finite() and 0 <= v <= 100 for v in values):
        raise ValueError("Invalid share")
    # Ember generation shares are reported to three decimal places.
    tolerance = sum(Decimal(1).scaleb(min(-3, v.as_tuple().exponent)) / 2 for v in values)
    if abs(sum(values) - 100) > tolerance:
        raise ValueError("Fuel total outside rounding tolerance")


def main() -> int:
    mixes = {}
    problems: list[str] = []
    checked = 0
    per_source: dict[tuple[str, str, str], set[str]] = {}

    files = sorted(glob.glob(str(REPO_ROOT / "outputs/*/??_records.csv")))
    if not files:
        print("FAIL: no records files found")
        return 1

    for path in files:
        region = Path(path).stem.split("_")[0].upper()
        with open(path, encoding="utf-8") as f:
            for i, row in enumerate(csv.DictReader(f)):
                m = FUEL.search(row["basis"] or "")
                if region in EMBER_AREA and row["indicator_id"] == "D1":
                    key = (region, row["source_id"], row["year"])
                    mixes.setdefault(key, []).append(
                        (m.group(1).strip() if m else "", row["value"])
                    )
                if not m:
                    continue
                checked += 1
                token = m.group(1).strip()
                sid, year = row["source_id"], row["year"]
                per_source.setdefault((region, sid, year), set()).add(token)

                vocab = VOCABULARIES.get(sid)
                if vocab is None:
                    problems.append(
                        f"{region} row {i} ({row['indicator_id']}): cites "
                        f"'{sid}', which emits fuel= but has no VOCABULARIES "
                        f"entry. Add one naming where that source prints its "
                        f"own fuel labels. An unrecognised source is not a "
                        f"pass: it is the case this script exists for."
                    )
                    continue
                try:
                    labels, aggregates = vocab.read(region, year)
                except Exception as exc:  # noqa: BLE001 - reported
                    problems.append(
                        f"{region} row {i}: could not read the fuel "
                        f"vocabulary of '{sid}' ({exc.__class__.__name__}: "
                        f"{exc})"
                    )
                    continue
                if token not in labels:
                    problems.append(
                        f"{region} row {i} ({row['indicator_id']}, {year}): "
                        f"emits fuel={token!r}, which '{sid}' does not "
                        f"publish. That source's labels are "
                        f"{sorted(labels)}. The row is not re-readable from "
                        f"the source it cites, because the published fuel vocabulary differs."
                    )
                elif token in aggregates:
                    problems.append(
                        f"{region} row {i} ({row['indicator_id']}, {year}): "
                        f"emits fuel={token!r}, which '{sid}' flags as an "
                        f"AGGREGATED source, a roll-up of other rows in the "
                        f"same column. A D1 share that includes both a "
                        f"roll-up and its members double-counts."
                    )

    if set(mixes) != {(c, "ember_yearly_global", "2025") for c in EMBER_AREA}:
        problems.append("Missing or unexpected eligible Ember source, region or year")
    for key, shares in mixes.items():
        try:
            check_mix(shares)
        except ValueError as exc:
            problems.append(f"{key}: {exc}")
    print("Fuel tokens: every emitted fuel= must exist in the cited source\n")
    print(
        f"  {'region':8}{'source_id':34}{'year':>6}{'emitted':>9}"
        f"{'in source':>11}{'unemitted':>11}"
    )
    print("  " + "-" * 79)
    for (region, sid, year), emitted in sorted(per_source.items()):
        vocab = VOCABULARIES.get(sid)
        if vocab is None:
            print(
                f"  {region:8}{sid[:33]:34}{year:>6}{len(emitted):>9}" f"{'UNKNOWN':>11}{'-':>11}"
            )
            continue
        try:
            labels, _ = vocab.read(region, year)
        except Exception:  # noqa: BLE001 - reported above
            continue
        print(
            f"  {region:8}{sid[:33]:34}{year:>6}{len(emitted):>9}"
            f"{len(labels):>11}{len(labels - emitted):>11}"
        )

    print(
        "\nLabels the source publishes and no record emits. Reported, never "
        "failed on:\n  (Ireland's 'Net imports' is the canonical example: "
        "published by Ember, correctly not a generation share.)"
    )
    for (region, sid, year), emitted in sorted(per_source.items()):
        vocab = VOCABULARIES.get(sid)
        if vocab is None:
            continue
        try:
            labels, aggregates = vocab.read(region, year)
        except Exception:  # noqa: BLE001
            continue
        rest = sorted(labels - emitted)
        if rest:
            marked = [f"{r} (aggregate)" if r in aggregates else r for r in rest]
            print(f"  {region} {sid} {year}: {', '.join(marked)}")

    for sid, vocab in sorted(VOCABULARIES.items()):
        print(f"\n  {sid}\n    vocabulary: {vocab.describe}")

    if problems:
        print(f"\n{len(problems)} problem(s):")
        for p in problems:
            print(f"  {p}")
        return 1

    print(f"\nRESULT: all {checked} emitted fuel= tokens exist in the source " f"the record cites.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
