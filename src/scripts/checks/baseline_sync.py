"""Read-only comparison of all eight upstream files and their pinned destinations."""

import argparse
import hashlib
import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
REGIONS = {"IE": "ireland", "NO": "norway", "AU": "australia", "SG": "singapore"}
PAIRS = {
    **{
        f"outputs/{folder}/{code.lower()}_records.csv": f"inputs/baselines/{code}_records.csv"
        for code, folder in REGIONS.items()
    },
    "outputs/shared/published_grid_figures.csv": "inputs/published_grid_figures.csv",
    "outputs/shared/comparability_map.csv": "inputs/contract/comparability_map.csv",
    "docs/COMPARABILITY_EXCEPTIONS.md": "inputs/contract/comparability_exceptions.md",
    "docs/INDICATOR_CONTRACT.md": "contract/indicator_contract_v0.17_PINNED.md",
}


def compare(root, destination):
    ok = True
    for src, dst in PAIRS.items():
        a, b = root / src, destination / dst
        try:
            left, right = a.read_bytes(), b.read_bytes()
        except OSError as err:
            print(f"FAIL {a} -> {b}: {err}")
            ok = False
            continue
        first, second = hashlib.sha256(left).hexdigest(), hashlib.sha256(right).hexdigest()
        match = left == right and first == second
        print(f"{'OK' if match else 'FAIL'} {a} {first} -> {b} {second}")
        ok &= match
    for path in (root / "outputs").glob("*/*_records.csv"):
        if str(path.relative_to(root)) not in PAIRS:
            print(f"FAIL unaccounted region {path}")
            ok = False
    return ok


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rq3-root",
        type=Path,
        default=Path(os.environ.get("RQ3_ROOT", REPO_ROOT.parent / "rq3-sim")),
    )
    return int(not compare(REPO_ROOT, parser.parse_args(argv).rq3_root.expanduser()))


if __name__ == "__main__":
    raise SystemExit(main())
