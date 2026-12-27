"""Source registers. Each region's docs/sources/<region_code>.csv is authored by hand
and read as data. A source_id must resolve against every region's register,
because shared sources (Ember, Aqueduct) live in one region's file.
"""

from __future__ import annotations

import csv
from pathlib import Path

from data_loaders.core.common import LoaderAbort


def load_source_ids(sources_dir: Path) -> set[str]:
    ids: set[str] = set()
    for path in sorted(Path(sources_dir).glob("*.csv")):
        with open(path, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row.get("source_id"):
                    ids.add(row["source_id"])
    return ids


def collect_source_ids(sources_dir: Path, rows=()) -> set[str]:
    """Includes rows about to be written, since loaders validate before write_sources_csv."""

    ids = load_source_ids(sources_dir)
    return ids | {r["source_id"] for r in rows if r.get("source_id")}


def load_source_rows(path: Path) -> list[dict]:
    if not Path(path).exists():
        raise LoaderAbort(
            f"{path} not found. This region's source register is authored, "
            "not generated: create it before running this loader."
        )
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))
