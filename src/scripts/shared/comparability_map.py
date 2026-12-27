"""Generate outputs/shared/comparability_map.csv from contract §2a (RQ3 reads it).

Generated, never hand-written. Parsing is strict: anything unreadable is a
SystemExit, since a half-parsed map would pass the gate for dropped indicators.
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
CONTRACT = REPO_ROOT / "docs/INDICATOR_CONTRACT.md"
OUT = REPO_ROOT / "outputs/shared/comparability_map.csv"

REGIONS = ("IE", "NO", "AU", "SG")
FIELDS = [
    "indicator_id",
    "comparability_class",
    "comparison_basis",
    "companion_bases",
    "precondition",
    "notes",
    "contract_version",
    *(f"rule_{c}" for c in REGIONS),
]
CLASSES = {"universal", "conditional", "regional"}


def _section(text: str, start: str, end: str) -> str:
    a = text.index(start)
    b = text.index(end, a)
    return text[a:b]


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _unwrap(cell: str) -> str:
    cell = cell.replace("`", "").strip()
    return "" if cell in {"—", "-", "n/a"} else cell


def parse_classification(text: str) -> list[dict]:
    block = _section(text, "### 2a.2 The classification", "### 2a.3 D2's stem rule")
    rows = []
    for line in block.splitlines():
        if not line.startswith("|"):
            continue
        cells = _cells(line)
        if len(cells) != 4 or cells[0] in ("ID",) or set(cells[0]) <= {"-"}:
            continue
        iid = _unwrap(cells[0])
        if not re.fullmatch(r"[A-E]\d?\w*", iid):
            continue
        cls = _unwrap(cells[1])
        if not cls:  # "n/a": no comparison row
            continue
        if cls not in CLASSES:
            raise SystemExit(
                f"§2a.2: indicator {iid} has class {cls!r}, which is not one "
                f"of {sorted(CLASSES)}"
            )
        basis = _unwrap(cells[2])
        # Keep the star in D2's `climate_zone*`: the gate matches on it.
        rows.append(
            {
                "indicator_id": iid,
                "comparability_class": cls,
                "comparison_basis": basis,
                "precondition": _unwrap(cells[3]),
            }
        )
    if not rows:
        raise SystemExit("§2a.2: parsed no indicator rows. The table moved")
    return rows


def parse_subsets(text: str) -> dict[str, dict[str, str]]:
    block = _section(text, "**Conditional subsets, named wherever", "### 2a.3 D2's stem rule")
    lines = [_cells(line) for line in block.splitlines() if line.startswith("|")]
    if len(lines) < 3 or lines[0] != ["ID", *REGIONS] or lines[1] != ["---"] * 5:
        raise SystemExit("Expected ID and all four regions in conditional rules")
    out = {}
    for iid, *flags in lines[2:]:
        if (
            iid in out
            or len(flags) != 4
            or any(flag != "allow" and not re.fullmatch(r"exclude: \S.*", flag) for flag in flags)
        ):
            raise SystemExit(f"Duplicate or invalid rule for {iid}")
        out[iid] = dict(zip(REGIONS, flags, strict=True))
    if set(out) != {"A2", "B3", "D1"}:
        raise SystemExit("Missing or unexpected conditional rule")
    return out


def parse_companions(text: str) -> dict[str, set[str]]:
    """An ID cell may name several indicators (`A2, A3`)."""

    block = _section(text, "### 2a.6 Licensed companion families", "## 3. Indicator specifications")
    out: dict[str, set[str]] = {}
    for line in block.splitlines():
        if not line.startswith("|"):
            continue
        cells = _cells(line)
        if len(cells) != 3 or cells[0] == "ID" or set(cells[0]) <= {"-"}:
            continue
        family = _unwrap(cells[1])
        for iid in (t.strip() for t in _unwrap(cells[0]).split(",")):
            if re.fullmatch(r"[A-E]\d?\w*", iid):
                out.setdefault(iid, set()).add(family)
    if not out:
        raise SystemExit(
            "§2a.6: parsed no licensed companion families. The "
            "section moved or its table changed shape"
        )
    return out


def build() -> list[dict]:
    text = CONTRACT.read_text(encoding="utf-8")
    version = re.search(r"^# RQ2 indicator contract — (v[\d.]+)", text, re.M)
    if not version:
        raise SystemExit("could not read the contract version from the title")
    rows = parse_classification(text)
    subsets = parse_subsets(text)
    companions = parse_companions(text)

    known = {r["indicator_id"] for r in rows}
    if (
        len(rows) != len(known)
        or known != set("A1 A2 A3 B1 B2 B3 C1 C2 D1 D2 D3a".split())
        or version.group(1) != "v0.17"
    ):
        raise SystemExit("Expected v0.17 and eleven unique indicator IDs")
    if set(subsets) != {
        r["indicator_id"] for r in rows if r["comparability_class"] == "conditional"
    }:
        raise SystemExit("Conditional classes and permission table differ")
    stray = sorted(set(companions) - known)
    if stray:
        raise SystemExit(
            f"§2a.6 licenses companion families for {stray}, which §2a.2 does "
            "not classify. A companion belongs to an indicator that exists."
        )

    for row in rows:
        iid, cls = row["indicator_id"], row["comparability_class"]
        notes = [f"contract {version.group(1)} §2a"]
        row["companion_bases"] = ";".join(sorted(companions.get(iid, ())))
        if row["companion_bases"]:
            notes.append(
                "companion families (§2a.6) are annex-only and never " "form a comparison row"
            )
        row["contract_version"] = version.group(1)
        for code in REGIONS:
            flag = subsets.get(iid, {}).get(code, "")
            row["rule_" + code] = flag
            if flag:
                notes.append(f"{code} {flag}")
        if cls == "universal" and not row["comparison_basis"]:
            raise SystemExit(f"§2a.2: {iid} is universal with no " "comparison_basis")
        if cls == "regional":
            notes.append("per-region annex only; never a cross-region row")
        if row["comparison_basis"].endswith("*"):
            notes.append(
                "STEM match: a record qualifies if its basis family "
                "begins with this token (§2a.3)"
            )
        row["notes"] = " | ".join(notes)
    return rows


def main() -> int:
    rows = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    by_class: dict[str, list[str]] = {}
    for r in rows:
        by_class.setdefault(r["comparability_class"], []).append(r["indicator_id"])
    for cls in ("universal", "conditional", "regional"):
        print(f"  {cls:12} {len(by_class.get(cls, [])):2}  " f"{', '.join(by_class.get(cls, []))}")
    print(f"{len(rows)} rows -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
