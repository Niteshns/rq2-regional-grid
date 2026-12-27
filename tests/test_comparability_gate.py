"""Contract §2a gate, run on each region's real loader output (fixtures are empty for NO, AU and SG)."""

from __future__ import annotations

import csv
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from data_loaders.core.common import basis_family, parse_contract  # noqa: E402

MAP_CSV = ROOT / "outputs/shared/comparability_map.csv"
EXCEPTIONS_MD = ROOT / "docs/COMPARABILITY_EXCEPTIONS.md"

CODED_ABSENCES = set(parse_contract().coded_absences)


def load_map() -> dict[str, dict]:
    if not MAP_CSV.is_file():
        pytest.fail(
            f"{MAP_CSV.relative_to(ROOT)} is missing. It is generated from "
            "contract §2a. Run `python3 -m scripts.shared.comparability_map`. "
            "It is never hand-written."
        )
    with open(MAP_CSV, encoding="utf-8") as f:
        return {r["indicator_id"]: r for r in csv.DictReader(f)}


def load_exceptions() -> set[tuple[str, str]]:
    if not EXCEPTIONS_MD.is_file():
        return set()
    text = EXCEPTIONS_MD.read_text(encoding="utf-8")
    # Read pairwise in document order so a half-written entry cannot pair with the next one.
    fields = re.findall(r"^\|\s*(region|indicator)\s*\|\s*`([^`]+)`\s*\|", text, re.M)
    out, pending = set(), {}
    for name, value in fields:
        pending[name] = value
        if "region" in pending and "indicator" in pending:
            out.add((pending.pop("region"), pending.pop("indicator")))
    return out


def load_companions() -> dict[str, set[str]]:
    """Read from the contract, so a companion cannot be granted by editing the test."""

    text = (ROOT / "docs/INDICATOR_CONTRACT.md").read_text(encoding="utf-8")
    start = text.index("### 2a.6 Licensed companion families")
    end = text.index("## 3. Indicator specifications", start)
    out: dict[str, set[str]] = {}
    for line in text[start:end].splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 3 or cells[0] == "ID" or set(cells[0]) <= {"-"}:
            continue
        family = cells[1].replace("`", "").strip()
        for iid in (t.strip() for t in cells[0].replace("`", "").split(",")):
            if re.fullmatch(r"[A-E]\d?\w*", iid):
                out.setdefault(iid, set()).add(family)
    if not out:
        pytest.fail(
            "contract §2a.6 parsed no licensed companion families. "
            "The section moved or its table changed shape"
        )
    return out


def matches(basis: str, mandated: str) -> bool:
    """Exact family match, except §2a.3's climate_zone* stem rule."""

    family = basis_family(basis)
    if mandated.endswith("*"):
        return family.startswith(mandated[:-1])
    return family == mandated


def _records(region_result) -> list[dict]:
    return list(region_result.records)


def _is_absence(record: dict) -> bool:
    value = record.get("value")
    return isinstance(value, str) and value in CODED_ABSENCES


def test_map_is_regenerable_from_the_contract():
    before = MAP_CSV.read_bytes() if MAP_CSV.is_file() else b""
    proc = subprocess.run(
        [sys.executable, "-m", "scripts.shared.comparability_map"],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, (
        "the comparability map could not be generated from contract §2a:\n"
        + proc.stdout
        + proc.stderr
    )
    assert MAP_CSV.read_bytes() == before, (
        f"{MAP_CSV.relative_to(ROOT)} is STALE: regenerating it from contract "
        "§2a produced a different file. The map is generated, never edited. "
        "Run `python3 -m scripts.shared.comparability_map` and commit the "
        "result, or fix §2a if the contract is what is wrong."
    )


def test_every_emitting_indicator_is_classified():
    contract = parse_contract()
    emitting = list(contract.indicator_ids)
    classified = set(load_map())
    missing = sorted(set(emitting) - classified)
    assert not missing, (
        f"contract §2a classifies no comparability class for {missing}. Every "
        "emitting indicator gets exactly one of universal / conditional / "
        "regional. An unclassified indicator cannot be compared or excluded, "
        "only forgotten."
    )


def test_universal_indicators_emit_on_the_mandated_basis(region_case, region_result):
    region = region_case.code
    cmap, declared = load_map(), load_exceptions()
    records = _records(region_result)
    problems = []

    for iid, row in cmap.items():
        if row["comparability_class"] != "universal":
            continue
        mandated = row["comparison_basis"]
        hits = [r for r in records if r["indicator_id"] == iid and matches(r["basis"], mandated)]
        valued = [r for r in hits if not _is_absence(r)]
        if valued:
            continue
        if (region, iid) in declared:
            # A declared exception must still be a coded absence on the mandated family.
            assert hits, (
                f"[{region}] {iid}: declared as a comparability exception in "
                f"docs/COMPARABILITY_EXCEPTIONS.md, but no record is emitted "
                f"on the mandated basis {mandated!r}. A declared exception is "
                f"a coded absence ON the mandated family (§2a.5), not a "
                f"missing row. Families emitted for {iid}: "
                f"{sorted({basis_family(r['basis']) for r in records if r['indicator_id'] == iid})}"
            )
            continue
        families = sorted({basis_family(r["basis"]) for r in records if r["indicator_id"] == iid})
        if hits:
            what = (
                f"emits only a coded absence "
                f"({', '.join(sorted({str(h['value']) for h in hits}))}) "
                f"on the mandated family {mandated!r}, and that absence "
                f"is UNDECLARED"
            )
        else:
            what = (
                f"emits no record on the mandated family {mandated!r} "
                f"(families present: {families or ['(no records at all)']})"
            )
        problems.append(
            f"{region} / {iid}: {what}. Either emit {iid} on {mandated!r} "
            f"with a value, or declare the absence in "
            f"docs/COMPARABILITY_EXCEPTIONS.md with region={region}, "
            f"indicator={iid}, a reason, and status permanent|pending "
            f"(contract §2a.5)."
        )

    assert not problems, f"[{region}] universal indicators not comparable:\n  - " + "\n  - ".join(
        problems
    )


def test_conditional_indicators_emit_or_explain(region_case, region_result):
    region = region_case.code
    cmap = load_map()
    records = _records(region_result)
    problems = []

    for iid, row in cmap.items():
        if row["comparability_class"] != "conditional":
            continue
        mandated = row["comparison_basis"]
        mine = [r for r in records if r["indicator_id"] == iid]
        if any(matches(r["basis"], mandated) and not _is_absence(r) for r in mine):
            continue
        if not mine:
            problems.append(
                f"{region} / {iid}: conditional, and no record at all. A "
                f"conditional indicator either emits on {mandated!r} or emits "
                f"a coded absence whose reason references its precondition "
                f"({row['precondition'][:90]}...)."
            )
            continue
        # Missing the precondition is allowed, but the row must say why.
        explained = any(
            (_is_absence(r) and (r.get("notes") or "").strip()) or (r.get("basis") or "").strip()
            for r in mine
        )
        if not explained:
            problems.append(
                f"{region} / {iid}: does not emit on {mandated!r} and gives "
                f"no reason. Emit a coded absence with its reason, or state "
                f"on the record's basis which different quantity it carries."
            )

    assert not problems, (
        f"[{region}] conditional indicators neither emitted nor explained:\n"
        "  - " + "\n  - ".join(problems)
    )


def test_declared_exceptions_name_a_real_region_and_indicator():
    contract = parse_contract()
    cmap = load_map()
    problems = []
    for region, iid in sorted(load_exceptions()):
        if region not in contract.region_enum:
            problems.append(f"region {region!r} is not in the contract enum")
        if iid not in cmap:
            problems.append(f"indicator {iid!r} is not in the map")
        elif cmap[iid]["comparability_class"] != "universal":
            problems.append(
                f"{region}/{iid}: exceptions are for UNIVERSAL indicators; "
                f"{iid} is {cmap[iid]['comparability_class']}, which needs no "
                "exception: a conditional indicator states a precondition "
                "and a regional one is never compared"
            )
    assert not problems, "docs/COMPARABILITY_EXCEPTIONS.md:\n  - " + "\n  - ".join(problems)


REGION_CODES = {"IE", "NO", "AU", "SG"}
UNIVERSAL = {"A1", "A3", "B1", "C1", "C2", "D2", "D3a"}


def assert_coverage(records):
    rules = load_map()
    assert {k for k, v in rules.items() if v["comparability_class"] == "universal"} == UNIVERSAL
    required = {(c, i) for c in REGION_CODES for i in UNIVERSAL}
    populated = {
        (r["region"], r["indicator_id"])
        for r in records
        if r["indicator_id"] in UNIVERSAL
        and matches(r["basis"], rules[r["indicator_id"]]["comparison_basis"])
        and not _is_absence(r)
        and str(r["value"]).strip()
    }
    assert len(populated) == 28
    assert required - populated == load_exceptions() == set()


def test_coverage_from_records():
    records = []
    for path in (ROOT / "outputs").glob("*/*_records.csv"):
        with path.open() as f:
            records.extend(csv.DictReader(f))
    assert_coverage(records)
    incomplete = [r for r in records if (r["region"], r["indicator_id"]) != ("SG", "A3")]
    with pytest.raises(AssertionError):
        assert_coverage(incomplete)


def test_exported_permissions():
    rules = load_map()
    allowed = {"A2": set(), "B3": {"IE", "AU", "SG"}, "D1": {"IE", "NO"}}
    assert len(rules) == 11
    for iid, row in rules.items():
        assert row["contract_version"] == "v0.17"
        for region in REGION_CODES:
            rule = row["rule_" + region]
            if iid not in allowed:
                assert not rule
            elif region in allowed[iid]:
                assert rule == "allow"
            else:
                assert rule.startswith("exclude: ") and rule[9:].strip()


@pytest.mark.parametrize(
    "old,new",
    [
        ("IE | NO | AU | SG", "IE | NO | SG"),
        ("exclude: signed capacity", "exclude: "),
        ("allow | allow | exclude", "maybe | allow | exclude"),
        ("| D1 | allow", "| A2 | allow"),
    ],
)
def test_bad_permissions(old, new):
    from scripts.shared.comparability_map import CONTRACT, parse_subsets

    with pytest.raises(SystemExit):
        parse_subsets(CONTRACT.read_text().replace(old, new))


def test_contract_structure(tmp_path, monkeypatch):
    from scripts.shared import comparability_map as cm

    text = cm.CONTRACT.read_text()
    path = tmp_path / "contract.md"
    original = cm.build()
    monkeypatch.setattr(cm, "CONTRACT", path)
    path.write_text(text.replace("**operational**", "operational"))
    assert [r["rule_IE"] for r in cm.build()] == [r["rule_IE"] for r in original]
    for old, new in [
        ("| A1 | `universal`", "| A3 | `universal`"),
        ("| A1 | `universal`", "| A1 | unknown"),
        ("| B3 | allow |", "removed |"),
    ]:
        path.write_text(text.replace(old, new))
        with pytest.raises(SystemExit):
            cm.build()


def test_fuel_sets():
    from scripts.checks.fuel_tokens import COMMON, check_mix

    rows = [(k, "0.000") for k in sorted(COMMON)]
    rows[0] = (rows[0][0], "100.000")
    check_mix(rows)
    for bad in [
        rows[:-1],
        rows[:-1] + [rows[-2]],
        rows + [("Other", "0")],
        rows[:-1] + [("Residual", "0.1")],
        [(rows[0][0], "99.994")] + rows[1:],
    ]:
        with pytest.raises(ValueError):
            check_mix(bad)
