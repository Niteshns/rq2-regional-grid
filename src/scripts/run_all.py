#!/usr/bin/env python3
"""Rebuild every RQ2 output from the frozen inputs, in pipeline order, and check it.

    PYTHONPATH=src python3 -m scripts.run_all          # run everything
    PYTHONPATH=src python3 -m scripts.run_all --list   # show the steps only

Stages (the order matters; each stage reads what the one before wrote):

1. Check raw inputs: every preserved raw file must match its SHA-256 in ``inputs/data/shared/raw_input_manifest.csv``.
2. Script derivations: each ``src/scripts/<region>/<name>.py`` writes
   ``outputs/<region>/script_derivations/<name>.csv``.
3. Emit records: each regional loader reads its gated-values table and writes
   ``outputs/<region>/``.
4. Build all shared grid rows and the evaluation-only NEM Step Change pairs from evidence.
5. Checks on the emitted records.

The run stops at the first step that fails. After a clean run, ``git status``
shows only the run date in ``outputs/*/*_records.md``. The tests
(``python3 -m pytest``) and the RQ3 baseline comparison
(``python3 src/scripts/checks/baseline_sync.py``) are run separately.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

STAGES: list[tuple[str, list[str]]] = [
    (
        "1 check raw inputs",
        [
            "scripts.checks.raw_manifest",
        ],
    ),
    (
        "2 script derivations",
        [
            "scripts.shared.comparability_map",
            "scripts.shared.pue_zone_bands",
            "scripts.norway.derived_values",
            "scripts.singapore.derived_values",
            "scripts.australia.carbon_intensity",
            "scripts.australia.carbon_intensity_2020",
            "scripts.australia.data_centre_electricity_consumption",
            "scripts.australia.scope2_emissions",
            "scripts.australia.growth_projection",
            "scripts.australia.spatial_concentration",
            "scripts.australia.generation_mix",
            "scripts.australia.rated_capacity_floor",
        ],
    ),
    (
        "3 emit records",
        [
            "data_loaders.regions.ireland",
            "data_loaders.regions.norway",
            "data_loaders.regions.australia",
            "data_loaders.regions.singapore",
        ],
    ),
    (
        "4 companion tables",
        [
            "scripts.australia.published_grid_figures",
        ],
    ),
    (
        "5 check records",
        [
            "scripts.checks.boundary_flags",
            "scripts.checks.provenance",
            "scripts.checks.fuel_tokens",
            "scripts.checks.pue_registry",
            "scripts.checks.rejection_ledger",
        ],
    ),
]


def run_step(module: str) -> tuple[bool, float, str]:
    env = dict(os.environ, PYTHONPATH=str(REPO_ROOT / "src"))
    start = time.monotonic()
    proc = subprocess.run(
        [sys.executable, "-m", module],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    return proc.returncode == 0, time.monotonic() - start, proc.stdout + proc.stderr


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--list", action="store_true", help="print the steps and exit")
    args = parser.parse_args(argv)

    if args.list:
        for stage, modules in STAGES:
            print(stage)
            for module in modules:
                print(f"    python3 -m {module}")
        return 0

    total = sum(len(modules) for _, modules in STAGES)
    done = 0
    for stage, modules in STAGES:
        print(stage)
        for module in modules:
            done += 1
            ok, seconds, output = run_step(module)
            print(f"  [{done:2d}/{total}] {'ok  ' if ok else 'FAIL'} {seconds:5.1f}s  {module}")
            if not ok:
                print("\n" + output.rstrip())
                print(f"\nStopped: {module} failed. Later steps were not run.")
                return 1
    print(f"\nAll {total} steps passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
