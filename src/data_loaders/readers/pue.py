"""Central PUE registry: a region's D2 central value and band.

The band always comes from Lei & Masanet 2022 (S1); the central's provenance
is its own source_id (S3 for Ireland's cohort-vintage 1.18). Records cite the
band source and state the central's provenance in notes. value_role=anchor rows
(Uptime) are context only and never read.
"""

from __future__ import annotations

import csv
from pathlib import Path

from data_loaders.core.common import SHARED_INPUTS, LoaderAbort

DEFAULT_PUE_REGISTRY_CSV = SHARED_INPUTS / "pue_registry.csv"

#: Registry tokens -> docs/sources source_id; an unmapped token aborts.
SOURCE_IDS = {
    "S1": "lei_masanet_2022_dataset",
    "S2": "uptime_gdcs_2025_keynote",
    "S3": "rq1_frozen_baseline_pue",
}

#: Bands come from the thermodynamic model, never a survey anchor.
BAND_SOURCE_TOKEN = "S1"


def _float(row: dict, column: str, where: str) -> float:
    raw = (row.get(column) or "").strip()
    try:
        return float(raw)
    except ValueError:
        raise LoaderAbort(
            f"{where}: {column}={raw!r} is not a number. Contract D2 forbids "
            "inventing or interpolating a PUE, so an unparseable cell is a "
            "transcription to fix, not a value to approximate."
        ) from None


def load_pue_central(csv_path: Path, region: str) -> dict:
    """Returns {} when the region has no central row. source_id is the band's source; central_source_id goes in notes."""

    with open(csv_path, encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r.get("region") == region]

    centrals = [r for r in rows if (r.get("value_role") or "").strip() == "central"]
    if not centrals:
        return {}
    if len(centrals) > 1:
        zones = [r.get("climate_zone") for r in centrals]
        raise LoaderAbort(
            f"PUE registry has {len(centrals)} central rows for {region} "
            f"(climate zones {zones}); one region has one D2 central. "
            "Refusing to pick one silently."
        )

    row = centrals[0]
    where = f"PUE registry central row for {region} (zone {row.get('climate_zone')!r})"

    # Unverified centrals are not values (same gate as the gated tables).
    if (row.get("verified") or "").strip().upper() != "YES":
        raise LoaderAbort(
            f"{where}: verified={row.get('verified')!r}. A D2 central drives "
            "every MW and TWh downstream, so it is emitted only once a human "
            "has checked it."
        )

    value = _float(row, "pue_value", where)
    band_low = _float(row, "band_low", where)
    band_high = _float(row, "band_high", where)

    # Contract D2: a central outside its band means a bad extraction; never clamp.
    if not band_low <= value <= band_high:
        raise LoaderAbort(
            f"{where}: central {value} is outside its own band "
            f"[{band_low}, {band_high}]. Contract D2 band-consistency. "
            "Re-read the source; do not adjust the number."
        )

    central_token = (row.get("source_id") or "").strip()
    if central_token not in SOURCE_IDS:
        raise LoaderAbort(
            f"{where}: source_id {central_token!r} is not one of "
            f"{sorted(SOURCE_IDS)}. A record may not cite a key that "
            "resolves to no registered source."
        )

    return {
        "value": value,
        "band_low": band_low,
        "band_high": band_high,
        "climate_zone": (row.get("climate_zone") or "").strip(),
        "dc_case": (row.get("dc_case") or "").strip(),
        "tier": int((row.get("tier") or "3").strip()),
        "source_year": (row.get("source_year") or "").strip(),
        "source_id": _band_source_id(rows, row, band_low, band_high, where),
        "central_source_id": SOURCE_IDS[central_token],
        "central_source_citation": (row.get("source_citation") or "").strip(),
        "cooling_context": (row.get("cooling_context") or "").strip(),
        "methodology": (row.get("methodology") or "").strip(),
        "notes": (row.get("notes") or "").strip(),
    }


def _band_source_id(
    rows: list[dict], central: dict, band_low: float, band_high: float, where: str
) -> str:
    """Ireland: an S3 central inside an S1 band; the band source is the S1 row with the same endpoints, else abort."""

    if (central.get("source_id") or "").strip() == BAND_SOURCE_TOKEN:
        return SOURCE_IDS[BAND_SOURCE_TOKEN]

    for r in rows:
        if (r.get("value_role") or "").strip() != "band":
            continue
        if (r.get("source_id") or "").strip() != BAND_SOURCE_TOKEN:
            continue
        low = (r.get("band_low") or "").strip()
        high = (r.get("band_high") or "").strip()
        if low and high and float(low) == band_low and float(high) == band_high:
            return SOURCE_IDS[BAND_SOURCE_TOKEN]

    raise LoaderAbort(
        f"{where}: the central is not an {BAND_SOURCE_TOKEN} row and no "
        f"{BAND_SOURCE_TOKEN} band row for this region carries its band "
        f"[{band_low}, {band_high}]. The band's provenance is untraceable, "
        "and a D2 record may not cite a band it cannot source."
    )
