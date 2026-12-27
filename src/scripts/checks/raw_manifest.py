#!/usr/bin/env python3
"""Check every preserved raw input file against its SHA-256 in raw_input_manifest.csv.

Fails when a listed file is missing or changed, or when a raw file is not listed.
A file with public_copy = no is left out of the public copy.
When such a file is absent, the check names its source_url and does not fail.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--manifest", type=Path, default=REPO_ROOT / "inputs/data/shared/raw_input_manifest.csv"
    )
    args = parser.parse_args()
    problems: list[str] = []
    sharing = {}
    files: dict[str, str] = {}
    left_out: dict[str, str] = {}
    try:
        with args.manifest.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                name = row["local_path"]
                flag = row["public_copy"]
                if flag not in {"yes", "no"} or sharing.setdefault(name, flag) != flag:
                    problems.append(f"{name}: invalid or conflicting sharing flags")
                expected = row["sha256"]
                if files.setdefault(name, expected) != expected:
                    problems.append(f"{name}: conflicting manifest sha256")
                if row["public_copy"] == "no":
                    left_out[name] = row["source_url"] or "no link recorded"
    except (OSError, KeyError, ValueError, csv.Error) as exc:
        problems.append(f"{args.manifest}: {exc}")
    absent = [name for name in left_out if not (REPO_ROOT / name).exists()]
    for name in absent:
        print(f"not in this copy: {name} | get it from: {left_out[name]}")
    for name, digest in files.items():
        path = REPO_ROOT / name
        if name in absent:
            continue
        try:
            with path.open("rb") as f:
                actual = hashlib.file_digest(f, "sha256").hexdigest()
            if actual != digest:
                problems.append(f"{name}: sha256 differs from manifest")
        except OSError as exc:
            problems.append(f"{name}: {exc}")
    for path in sorted((REPO_ROOT / "inputs/data").rglob("*")):
        name = path.relative_to(REPO_ROOT)
        if path.is_file() and "raw" in name.parts[:-1] and name.as_posix() not in files:
            problems.append(f"{name}: raw file is not listed in manifest")
    for problem in problems:
        print(problem)
    if not problems:
        present = len(files) - len(absent)
        print(f"raw_manifest: {present} files match inputs/data/shared/raw_input_manifest.csv")
        if absent:
            print(f"raw_manifest: {len(absent)} files marked public_copy=no are absent")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
