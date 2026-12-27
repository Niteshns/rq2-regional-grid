import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from data_loaders.core.common import (  # noqa: E402
    LoaderAbort,
    convert_gwh_to_twh,
    estimate_scope2_emissions_mt,
    parse_contract,
    validate_records,
)
from data_loaders.core.sources import collect_source_ids  # noqa: E402

SOURCES_DIR = ROOT / "docs/sources"


def test_every_record_carries_its_provenance(region_case, region_result):
    contract = parse_contract()
    problems = []
    for i, r in enumerate(region_result.records):
        where = f"record #{i} ({r['indicator_id']}, year={r['year']})"
        if r["region"] != region_case.code:
            problems.append(f"{where}: region is {r['region']!r}")
        if r["tier"] not in (1, 2, 3):
            problems.append(f"{where}: tier {r['tier']!r}")
        if not r["source_id"]:
            problems.append(f"{where}: no source_id")
        if not r["basis"]:
            problems.append(f"{where}: no basis")
        bad = set(r["convention_flags"]) - set(contract.convention_flags)
        if bad:
            problems.append(f"{where}: flags outside the frozen enum {sorted(bad)}")
    assert not problems, f"[{region_case.code}]:\n  - " + "\n  - ".join(problems)


def test_non_numeric_values_are_coded_absences_or_enums(region_case, region_result):
    contract = parse_contract()
    problems = []
    for r in region_result.records:
        value = r["value"]
        if not isinstance(value, str) or any(c.isdigit() for c in value):
            continue
        if r["indicator_id"] == "D3a":
            continue  # Aqueduct class strings are the source's own vocabulary
        else:
            allowed = set(contract.coded_absences)
        if value not in allowed:
            problems.append(
                f"{r['indicator_id']} year={r['year']}: {value!r} not in " f"{sorted(allowed)}"
            )
    assert not problems, f"[{region_case.code}]:\n  - " + "\n  - ".join(problems)


def test_coded_absences_state_a_reason(region_case, region_result):
    contract = parse_contract()
    missing = [
        f"{r['indicator_id']} year={r['year']}"
        for r in region_result.records
        if isinstance(r["value"], str)
        and r["value"] in contract.coded_absences
        and "reason" not in r["notes"].lower()
    ]
    assert not missing, (
        f"[{region_case.code}] a coded absence records why the value is "
        f"absent, never just that it is: {missing}"
    )


def test_units_are_contract_units(region_case, region_result):
    contract = parse_contract()
    problems = []
    for r in region_result.records:
        if r["unit"] in contract.allowed_units(r["indicator_id"]):
            continue
        printed_context = (
            r["unit"] == "MVA"
            and "unit_as_printed" in r["notes"]
            and "capacity_not_consumption" in r["convention_flags"]
        )
        if not printed_context:
            problems.append(f"{r['indicator_id']} year={r['year']}: unit {r['unit']!r}")
    assert not problems, f"[{region_case.code}]:\n  - " + "\n  - ".join(problems)


def test_unit_arithmetic():
    assert convert_gwh_to_twh(6969.0) == pytest.approx(6.969, abs=0.0005)
    # 1 TWh = 1e9 kWh; 300 g/kWh -> 0.3 Mt per TWh.
    assert estimate_scope2_emissions_mt(1.0, 300.0) == pytest.approx(0.3, abs=1e-9)
    assert estimate_scope2_emissions_mt(6.969, 255.9) == pytest.approx(
        6.969 * 255.9 / 1000, abs=1e-9
    )


def test_gaps_are_stated_not_implied(region_case, region_result):
    contract = parse_contract()
    emitted = {r["indicator_id"] for r in region_result.records}
    unaccounted = set(contract.indicator_ids) - emitted
    assert not unaccounted, (
        f"[{region_case.code}] indicator(s) {sorted(unaccounted)} produce no "
        "record at all, not even a coded absence. A missing indicator must "
        "be visible in the output, not inferable from its absence."
    )


def test_validate_mutations(region_case, region_result):
    contract = parse_contract()
    sources = collect_source_ids(SOURCES_DIR, region_result.sources)
    a1 = next(r for r in region_result.records if r["indicator_id"] == "A1")
    validate_records([a1], contract, sources)
    for change in (
        dict(unit="MW"),
        dict(tier=0),
        dict(source_id="unknown"),
        dict(value="no_official_series", notes=""),
    ):
        with pytest.raises(LoaderAbort):
            validate_records([dict(a1, **change)], contract, sources)
    for iid in ("C1", "C2"):
        carbon = next(r for r in region_result.records if r["indicator_id"] == iid)
        unit = (
            carbon["unit"].replace("CO₂", "CO₂e")
            if region_case.code == "SG"
            else carbon["unit"].replace("CO₂e", "CO₂")
        )
        with pytest.raises(LoaderAbort):
            validate_records([dict(carbon, unit=unit)], contract, sources)
