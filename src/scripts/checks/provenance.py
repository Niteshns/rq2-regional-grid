#!/usr/bin/env python3
"""Provenance requirements: every cited source has a URL and access date, or a dated declaration of why not.

Contract section 5.1. Declarations go in notes as `URL_NOT_RECOVERABLE (YYYY-MM-DD):` or
`NO_ACCESS_DATE (YYYY-MM-DD):` and are printed on every run. Exit 1 on any
undeclared gap.
"""

from __future__ import annotations

import csv
import glob
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]

#: Internal pseudo-sources (computations, coded absences): no URL applies.
INTERNAL_SUFFIXES = ("_derived", "_loader_coded_absence")
INTERNAL_EXACT = {
    # RQ1's frozen baseline: a sibling repo, not a published document.
    "rq1_frozen_baseline_pue",
}

URL_DECLARED = re.compile(r"URL_NOT_RECOVERABLE \(\d{4}-\d{2}-\d{2}\):")
ACCESS_DECLARED = re.compile(r"NO_ACCESS_DATE \(\d{4}-\d{2}-\d{2}\):")


def is_internal(source_id: str) -> bool:
    return source_id in INTERNAL_EXACT or source_id.endswith(INTERNAL_SUFFIXES)


def main() -> int:
    # Cited = direct source_id, plus the documents named in the derived-values
    # tables' `inputs` column.
    cited: set[str] = set()
    for path in glob.glob(str(REPO_ROOT / "outputs/*/??_records.csv")):
        with open(path, encoding="utf-8") as f:
            cited.update(r["source_id"] for r in csv.DictReader(f))

    known = {
        r["source_id"]
        for p in glob.glob(str(REPO_ROOT / "docs/sources/[a-z][a-z].csv"))
        for r in csv.DictReader(open(p, encoding="utf-8"))
    }
    # `inputs` is loose prose, so registered ids are matched inside it.
    for path in glob.glob(str(REPO_ROOT / "outputs/*/script_derivations/*.csv")):
        with open(path, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                blob = row.get("inputs") or ""
                cited.update(sid for sid in known if sid in blob)

    rows: list[dict] = []
    for path in sorted(glob.glob(str(REPO_ROOT / "docs/sources/[a-z][a-z].csv"))):
        with open(path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                r["_file"] = Path(path).name
                rows.append(r)

    problems: list[str] = []
    declared: list[str] = []
    complete = internal = context = 0

    for r in rows:
        sid = r["source_id"]
        if is_internal(sid):
            internal += 1
            continue

        notes = r.get("notes") or ""
        has_url = bool((r.get("url") or "").strip())
        has_access = bool((r.get("access_date") or "").strip())
        url_ok = has_url or bool(URL_DECLARED.search(notes))
        access_ok = has_access or bool(ACCESS_DECLARED.search(notes))
        is_cited = sid in cited

        if not is_cited:
            context += 1

        for ok, field, token in (
            (url_ok, "url", "URL_NOT_RECOVERABLE (YYYY-MM-DD):"),
            (access_ok, "access_date", "NO_ACCESS_DATE (YYYY-MM-DD):"),
        ):
            if ok:
                continue
            where = "CITED by an emitted record" if is_cited else "registered context only"
            line = (
                f"{r['_file']} {sid}: {field} is empty and undeclared "
                f"({where}). Fill it, or add '{token} <what was checked>' to "
                "notes. Provenance is a requirement on every record, not "
                "optional metadata: a value whose source cannot be re-found "
                "is a value that cannot be checked."
            )
            (problems if is_cited else declared).append(line if is_cited else "WARN  " + line)

        if has_url and has_access:
            complete += 1
        else:
            mark = "CITED " if is_cited else "context"
            missing = ", ".join(
                m for m, ok in (("url", has_url), ("access_date", has_access)) if not ok
            )
            declared.append(f"DEBT  [{mark}] {r['_file']} {sid}: declared absence of {missing}")

    print("Provenance requirements: completeness of every registered source")
    print(f"  external sources:      {len(rows) - internal}")
    print(f"  complete (url+date):   {complete}")
    print(f"  internal, exempt:      {internal}")
    print(f"  registered context:    {context} (cited by no emitted record)")
    if declared:
        print("\nDeclared absences, visible on purpose. Each one is an open debt:")
        for d in sorted(set(declared)):
            print(f"  {d}")
    if problems:
        print(f"\n{len(problems)} problem(s):")
        for p in problems:
            print(f"  {p}")
    print(
        "\nRESULT: "
        + (
            "every cited source is re-findable or says why not"
            if not problems
            else f"{len(problems)} cited source(s) undeclared"
        )
    )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
