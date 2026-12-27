"""WRI Aqueduct 4.0 water-stress class of one province (D3a).

A province's catchment rows must agree on bws_label; disagreement aborts rather
than taking a majority (contract D3a).
"""

from __future__ import annotations

import csv
from pathlib import Path

from data_loaders.core.common import SHARED_INPUTS, LoaderAbort

DEFAULT_AQUEDUCT_BASELINE_CSV = (
    SHARED_INPUTS / "raw/wri/wri_aqueduct40_baseline_annual_release_2023_07_05_2026-07-15.csv"
)


def load_aqueduct(csv_path: Path, country: str, province: str) -> dict:
    """Returns {} (a gap, not an error) when the province has no rows."""

    rows = []
    with open(csv_path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r.get("name_0") == country and r.get("name_1") == province:
                rows.append(r)
    if not rows:
        return {}
    labels = sorted({r["bws_label"] for r in rows})
    if len(labels) != 1:
        raise LoaderAbort(
            f"Aqueduct {province} rows disagree on bws_label: {labels}; "
            "refusing to pick one silently"
        )
    return {"bws_label": labels[0], "n_rows": len(rows)}
