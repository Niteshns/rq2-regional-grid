"""Band-consistency check for the central PUE registry (contract D2).

An S1 central outside its own band aborts; nothing is clamped. A central
without a band is reported as uncheckable, not passed. S2 survey anchors are
exempt. Centrals are also cross-checked, as an advisory, against the Lei &
Masanet 2022 size-class bands (p.7).
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_REGISTRY = REPO_ROOT / "inputs/data/shared/pue_registry.csv"


def _num(row: dict, field: str) -> float | None:
    raw = (row.get(field) or "").strip()
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        raise SystemExit(
            f"ABORT: {row.get('region')}/{row.get('source_id')}: "
            f"{field}={raw!r} is neither empty nor a number."
        )


def check(registry_path: Path = DEFAULT_REGISTRY) -> int:
    if not registry_path.exists():
        raise SystemExit(f"ABORT: registry not found: {registry_path}")

    with open(registry_path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    # IE's central comes from RQ1 (S3) and is exactly the row worth checking.
    s2 = [r for r in rows if (r.get("source_id") or "").strip() == "S2"]
    s1 = [r for r in rows if r.get("value_role") == "central"]
    bands = [r for r in rows if r.get("value_role") == "band" and r.get("region") == "ALL"]

    violations: list[str] = []
    uncheckable: list[str] = []
    checked = 0

    for r in s1:
        region = r.get("region", "?")
        zone = r.get("climate_zone", "?")
        central = _num(r, "pue_value")
        low = _num(r, "band_low")
        high = _num(r, "band_high")

        if central is None:
            uncheckable.append(f"{region} ({zone}): no central value (coded gap)")
            continue
        if low is None or high is None:
            uncheckable.append(
                f"{region} ({zone}): central {central} but NO BAND in registry, "
                "so band consistency cannot be evaluated"
            )
            continue
        if low > high:
            violations.append(f"{region} ({zone}): band_low {low} > band_high {high}")
            continue
        checked += 1
        if not (low <= central <= high):
            violations.append(
                f"{region} ({zone}): central {central} outside its own " f"band [{low}, {high}]"
            )

    print(f"PUE registry: {registry_path.relative_to(REPO_ROOT)}")
    print(
        f"  rows: {len(rows)} total, central {len(s1)}, size-class band "
        f"{len(bands)}, S2 {len(s2)} "
        "(S2 anchors exempt from the band rule by contract)"
    )
    print(f"  central rows with a checkable own-zone band: " f"{checked}/{len(s1)}")

    if uncheckable:
        print(f"  UNCHECKABLE ({len(uncheckable)}), not a pass:")
        for line in uncheckable:
            print(f"    - {line}")

    if bands:
        print(
            "  CROSS-CHECK against the DC-size-class bands (advisory, "
            "these are not per-zone bands):"
        )
        for r in s1:
            central = _num(r, "pue_value")
            if central is None:
                continue
            # The paper truncates band edges to 2 dp (1.2552 -> 1.25), so the central is
            # truncated too; otherwise SG's central, the value behind that edge, is ejected.
            trunc = int(central * 100) / 100
            hits = [
                b["cooling_context"].split(":")[0]
                for b in bands
                if _num(b, "band_low") <= trunc <= _num(b, "band_high")
            ]
            verdict = ", ".join(hits) if hits else "NO size-class band"
            flag = "" if hits[:1] == ["large-scale DCs"] else "   <-- NOT large-scale"
            print(f"    - {r['region']} central {central}: in family with " f"{verdict}{flag}")

    if violations:
        print(f"  VIOLATIONS ({len(violations)}):")
        for line in violations:
            print(f"    - {line}")
        print(
            "ABORT: band consistency failed. Values are NOT modified. "
            "Re-read the source and correct the extraction."
        )
        return 1

    print("  violations: 0")
    return 0


if __name__ == "__main__":
    sys.exit(check())
