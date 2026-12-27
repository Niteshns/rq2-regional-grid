"""Golden test: each loader's full output against an explicitly pinned snapshot.

A failure means an output changed: fix the loader, never the snapshot.
Regenerate only deliberately: python3 -m tests.test_loader_characterization --write
"""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from tests.conftest import REGION_IDS, REGIONS  # noqa: E402

SNAPSHOT_DIR = Path(__file__).resolve().parent / "snapshots"


def capture(result) -> dict:
    """sources is captured as source_ids only; the register itself is a tracked file."""

    snapshot = {
        "records": [dict(r) for r in result.records],
        "banner": result.banner,
        "gaps": list(result.gaps),
        "warnings": list(result.warnings),
        "source_ids": sorted({s["source_id"] for s in result.sources}),
    }
    if hasattr(result, "ember_vintage"):
        snapshot["ember_vintage"] = result.ember_vintage
    return snapshot


def snapshot_path(region: str) -> Path:
    return SNAPSHOT_DIR / f"{region.lower()}_loader_snapshot.json"


@pytest.fixture(scope="module", params=REGIONS, ids=REGION_IDS)
def region_output(request):
    case = request.param
    region, run = case.code, case.run
    path = snapshot_path(region)
    if not path.exists():
        pytest.fail(
            f"[{region}] no characterization snapshot at {path}. It is the "
            "ground truth for the selection refactor and must be committed "
            "before any loader change."
        )
    return {
        "region": region,
        "actual": capture(run()),
        "expected": json.loads(path.read_text(encoding="utf-8")),
    }


def _key(record: dict) -> str:
    return f"{record.get('indicator_id')} year={record.get('year')} " f"unit={record.get('unit')}"


def test_loader_output_equals_the_snapshot(region_output):
    """Records (in order), summary banner, gaps, warnings, sources and data vintage are unchanged."""

    actual, expected = region_output["actual"], region_output["expected"]
    region = region_output["region"]
    problems = []
    if len(actual["records"]) != len(expected["records"]):
        problems.append(
            f"record count moved {len(expected['records'])} -> {len(actual['records'])}: "
            f"added {sorted({_key(r) for r in actual['records']} - {_key(r) for r in expected['records']})}, "
            f"dropped {sorted({_key(r) for r in expected['records']} - {_key(r) for r in actual['records']})}"
        )
    for i, (got, want) in enumerate(zip(actual["records"], expected["records"])):
        for field in sorted(set(want) | set(got)):
            if got.get(field) != want.get(field):
                problems.append(
                    f"record #{i} ({_key(want)}) field {field!r}: "
                    f"expected {want.get(field)!r}, got {got.get(field)!r}"
                )
    for field in sorted((set(actual) | set(expected)) - {"records"}):
        if actual.get(field) != expected.get(field):
            problems.append(
                f"result.{field} changed: expected {expected.get(field)!r}, got {actual.get(field)!r}"
            )
    assert not problems, (
        f"[{region}] loader output changed. This is a regression check: fix "
        "the loader, do not regenerate the snapshot:\n  - "
        + "\n  - ".join(problems[:40])
        + (f"\n  ... and {len(problems) - 40} more" if len(problems) > 40 else "")
    )


def _write_snapshots() -> None:
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    for case in REGIONS:
        path = snapshot_path(case.code)
        snapshot = capture(case.run())
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(snapshot, f, ensure_ascii=False, indent=1, sort_keys=True)
            f.write("\n")
        print(f"{case.code}: {len(snapshot['records'])} records -> {path}")


if __name__ == "__main__":
    if "--write" not in sys.argv[1:]:
        raise SystemExit(
            "refusing to touch the snapshots without --write; they are the "
            "ground truth for the selection refactor"
        )
    _write_snapshots()
