"""Singapore loader for the RQ2 indicator contract.

EMA's SES 2025 covers the system side; data-centre figures come from MCI/MDDI
statements, ACE projections and EDB/IMDA DC-CFA documents. SES T3.2 "Information and
Communications" is refused as a data-centre proxy (a whole ISIC sub-sector). B2 is
not_applicable: one control area. Values arrive only via sg_gated_values.csv;
nothing parses a workbook or PDF at run time.
"""

from __future__ import annotations

import csv
import math
from functools import partial
from pathlib import Path

from data_loaders.core import common
from data_loaders.core.common import (
    IndicatorEvidenceSpec,
    LoaderAbort,
    estimate_scope2_emissions_mt,
    parse_contract,
    parse_numeric_value,
    validate_records,
)
from data_loaders.core.reporting import RunResult, write_region_outputs
from data_loaders.core.selection import RegionalTable
from data_loaders.core.sources import collect_source_ids, load_source_rows
from data_loaders.readers.aqueduct import DEFAULT_AQUEDUCT_BASELINE_CSV
from data_loaders.readers.pue import DEFAULT_PUE_REGISTRY_CSV, load_pue_central

REPO_ROOT = common.REPO_ROOT
DEFAULT_EVIDENCE_DIR = REPO_ROOT / "inputs/data/singapore"
DEFAULT_CONTRACT_PATH = common.DEFAULT_CONTRACT_PATH
DEFAULT_GATED_CSV = REPO_ROOT / "inputs/data/singapore/sg_gated_values.csv"
DEFAULT_SOURCES_DIR = REPO_ROOT / "docs/sources"
DEFAULT_SOURCES_CSV = DEFAULT_SOURCES_DIR / "sg.csv"
DEFAULT_OUT_DIR = REPO_ROOT / "outputs/singapore"

REGION = "SG"
#: Year stamped on absences that describe the present, not a data year.
EVIDENCE_YEAR = 2026

SRC_ABSENCE = "sg_loader_coded_absence"
SRC_SES = "sg_ema_ses_2025"
SRC_MDDI_DC_ELECTRICITY = "sg_mddi_dc_electricity_2021"
SRC_DERIVED = "sg_derived"
SRC_DC_CFA2 = "sg_edb_imda_dc_cfa2_2026"
SRC_AQUEDUCT = "wri_aqueduct40_baseline"

make_record = partial(common.make_record, REGION)

#: Five GADM planning-area names, but one catchment intersected five ways (asserted below).
SG_AQUEDUCT_COUNTRY = "Singapore"
SG_AQUEDUCT_NODATA_LABEL = "No Data"


SRC_MDDI_2026 = "sg_mddi_digital_infrastructure_2026"
SRC_ACE = "sg_ace_data_centres_2026"
A1_SOURCES = {2020: SRC_MDDI_DC_ELECTRICITY, 2024: SRC_MDDI_2026}

PEAK_GAP = IndicatorEvidenceSpec(
    "B1",
    "no_official_series",
    "%",
    EVIDENCE_YEAR,
    "system_peak:SG_data_centres Data centres' share of Singapore's peak " "electricity demand.",
    ("facility_level",),
    "Singapore's system peak is known (8,045 MW in 2024), but no figure "
    "exists for data centres' demand at that moment, and estimating one "
    "would mean inventing a load factor.",
)
SPATIAL_GAP = IndicatorEvidenceSpec(
    "B2",
    "not_applicable",
    "%",
    EVIDENCE_YEAR,
    "spatial_concentration:SG_single_control_area_indicator_undefined",
    (),
    "Singapore is a single grid zone with one wholesale price, so the "
    "share in the top zone would be 100% by definition. The question does "
    "not apply here; this is a limit of the indicator, not missing data.",
)


def build_sources() -> list[dict]:
    return load_source_rows(DEFAULT_SOURCES_CSV)


def _emit_a1(row: dict) -> dict:
    return make_record(
        "A1",
        parse_numeric_value(row),
        "TWh/yr",
        int(row["year"]),
        row["basis"],
        2,
        A1_SOURCES[int(row["year"])],
        ["facility_level", "documentary"],
        "Official annual estimate. Facility-level use, "
        "so cooling is already included and no PUE is applied.",
    )


def _emit_a2(row: dict) -> dict:
    return make_record(
        "A2",
        parse_numeric_value(row),
        "GW",
        int(row["year"]),
        row["basis"],
        2,
        SRC_MDDI_2026,
        ["capacity_not_consumption", "documentary"],
        "Maximum IT load. Includes the 200 MW in B3, so it cannot establish in-service capacity.",
    )


def _emit_a3(table: RegionalTable) -> list[dict]:
    common = table.take("A3", 2030, "TWh", "all")
    low, ref, high = [table.take("A3", 2035, "TWh", case) for case in ("low", "reference", "high")]
    if not 0 < parse_numeric_value(low) <= parse_numeric_value(ref) <= parse_numeric_value(high):
        raise LoaderAbort("Invalid ACE Singapore projection range")
    return [
        make_record(
            "A3",
            parse_numeric_value(row),
            "TWh",
            int(row["year"]),
            row["basis"],
            3,
            SRC_ACE,
            ["documentary", "facility_level"],
            "ACE assumes full delivery through 2030. The 2035 low and high cases are scenarios, not confidence limits.",
            unc_low=parse_numeric_value(low) if row is ref else None,
            unc_high=parse_numeric_value(high) if row is ref else None,
        )
        for row in (common, ref)
    ]


def _emit_b1_annual(row: dict) -> dict:
    return make_record(
        "B1",
        parse_numeric_value(row),
        "%",
        int(row["year"]),
        row["basis"],
        2,
        SRC_MDDI_DC_ELECTRICITY,
        ["facility_level", "documentary"],
        "Based on 3.40 TWh in 2020. The peak-demand share is recorded "
        "separately as unavailable.",
    )


def emissions_parents(rows, year=2020):
    """Select one verified annual facility quantity and one aligned SES factor."""
    parents = []
    for indicator, unit, source, family in (
        ("A1", "TWh/yr", A1_SOURCES[year], "annual_energy"),
        ("C1", "gCO₂/kWh", SRC_SES, "annual_carbon_intensity"),
    ):
        hits = [r for r in rows if r["indicator_id"] == indicator and r["year"] == year]
        if len(hits) != 1:
            raise LoaderAbort(f"Expected one {year} {indicator} parent")
        r = hits[0]
        if (
            r["region"] != "SG"
            or r["period"] != f"CY{year}"
            or r["verified"] != "YES"
            or r["source_id"] != source
            or r["unit"] != unit
            or not r["basis"].startswith(family + ":SG_")
            or type(r["value"]) not in (int, float)
            or not math.isfinite(r["value"])
            or r["value"] < 0
            or (indicator == "A1" and "facility_level" not in r["convention_flags"])
        ):
            raise LoaderAbort(f"Invalid annual {indicator} parent")
        parents.append(r)
    return parents


def _emit_c2(row, parents):
    a1, c1 = emissions_parents(parents, int(row["year"]))
    computed = round(estimate_scope2_emissions_mt(a1["value"], c1["value"]), 4)
    if parse_numeric_value(row) != computed or str(row["year"]) != str(a1["year"]):
        raise LoaderAbort(f"Stale C2 expectation {row['value']}, computed {computed}")
    return make_record(
        "C2",
        computed,
        "MtCO₂/yr",
        a1["year"],
        f"derived:SG_MDDI_A1_x_EMA_GEF {a1['source_id']} × {c1['source_id']}, {a1['period']} net-generation CO₂.",
        max(a1["tier"], c1["tier"]),
        SRC_DERIVED,
        ["derived_estimate", "facility_level", "attributional", "annual_carbon_intensity"],
        f"{a1['value']:g} TWh × {c1['value']:g} gCO₂/kWh / 1000. Annual facility use includes cooling. SES 2025 average factor, approximate attribution.",
    )


def _emit_b3(row: dict) -> dict:
    """An exact figure (200 MW to four operators), not a bound, so it has no unc_low."""
    return make_record(
        "B3",
        parse_numeric_value(row),
        "GW",
        int(row["year"]),
        row["basis"],
        2,
        SRC_DC_CFA2,
        ["capacity_not_consumption", "documentary"],
        "An allocation result, not a connection queue: Singapore does not run "
        "one. Provisional and not built. The earlier 'at least 200 MW' offer "
        "is the same capacity, so never add the two, and never add this to "
        "current capacity (A2). EDB/IMDA, 21 August 2026, four operators.",
    )


def _emit_c1(table: RegionalTable, parents: list[dict]) -> list[dict]:
    """Tier 2: the GEF is the regulator's computed factor, not a meter reading."""

    records = []
    for year in range(2020, 2025):
        row = table.take("C1", year, "gCO₂/kWh")
        records.append(
            make_record(
                "C1",
                parse_numeric_value(row),
                "gCO₂/kWh",
                int(row["year"]),
                row["basis"],
                2,
                SRC_SES,
                ["attributional", "annual_carbon_intensity"],
                "SES 2025 annual CO₂ per net kWh generated by grid-connected units. Separate methane series excluded.",
            )
        )
        if year in A1_SOURCES:
            if {2020: "T2.4!Q6", 2024: "T2.4!U6"}[year] not in row["page_or_cell"] or row[
                "source_file"
            ] != "scripts/singapore/derived_values.py":
                raise LoaderAbort("Wrong SES parent locator")
            parents.append(dict(records[-1], verified=row["verified"], period="CY" + row["year"]))
    return records


def _emit_d1(table: RegionalTable) -> list[dict]:
    records = []
    for fuel in ("Petroleum Products", "Natural Gas", "Coal", "Solar PV", "Others"):
        row = table.take("D1", 2024, "%", fuel)
        records.append(
            make_record(
                "D1",
                parse_numeric_value(row),
                "%",
                int(row["year"]),
                row["basis"],
                2,
                SRC_SES,
                ["attributional"],
                f"EMA figure for {fuel}, 2024. The five shares sum to 100%. "
                "'Others' includes imports, so it cannot be added to solar to "
                "get a low-carbon share. Its 2.7% cannot be allocated across the common fuels.",
            )
        )
    return records


def _aqueduct_singapore_rows(csv_path: Path) -> list[dict]:
    with open(csv_path, encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r.get("name_0") == SG_AQUEDUCT_COUNTRY]


def _reduce_aqueduct(rows: list[dict]) -> dict:
    """One catchment: the scored rows are one Pfafstetter basin repeated per planning area; -9999 rows are dropped.

    Asserted, so a second catchment or disagreeing rows abort.
    """

    scored = [r for r in rows if r["bws_label"] != SG_AQUEDUCT_NODATA_LABEL]
    if not scored:
        raise LoaderAbort("D3a: no scored Aqueduct catchments for Singapore")
    catchments = sorted({r["pfaf_id"] for r in scored})
    labels = sorted({r["bws_label"] for r in scored})
    raws = sorted({r["bws_raw"] for r in scored})
    if len(catchments) != 1 or len(labels) != 1 or len(raws) != 1:
        raise LoaderAbort(
            "D3a: Singapore's scored Aqueduct rows no longer reduce to one "
            f"catchment: pfaf_id {catchments}, bws_label {labels}, bws_raw "
            f"{raws}. The single-catchment rule was derived from data where "
            "all three were singletons; re-derive an aggregation rule by "
            "hand rather than picking one here."
        )
    return {
        "label": labels[0],
        "pfaf_id": catchments[0],
        "bws_raw": float(raws[0]),
        "n_rows": len(rows),
        "n_scored": len(scored),
        "n_nodata": len(rows) - len(scored),
    }


def run_singapore(
    contract_path: Path = DEFAULT_CONTRACT_PATH,
    gated_csv: Path = DEFAULT_GATED_CSV,
    sources_dir: Path = DEFAULT_SOURCES_DIR,
) -> RunResult:
    contract = parse_contract(contract_path)
    if REGION not in contract.region_enum:
        raise LoaderAbort(f"region {REGION} not in contract enum")

    table = RegionalTable(gated_csv)
    records: list[dict] = []
    gaps: list[str] = []
    parents = []
    for year, locator in [(2020, "answer paragraph 3"), (2024, "paragraph 29")]:
        a1 = table.take("A1", year, "TWh/yr")
        if "mddi.gov.sg" not in a1["source_file"] or locator not in a1["page_or_cell"]:
            raise LoaderAbort("Wrong MDDI parent locator")
        records.append(_emit_a1(a1))
        parents.append(dict(records[-1], verified=a1["verified"], period="CY" + a1["year"]))
    records.append(_emit_a2(table.take("A2", 2026, "GW")))
    records.extend(_emit_a3(table))
    records.append(_emit_b1_annual(table.take("B1", 2020, "%")))
    records.append(PEAK_GAP.coded_absence(REGION, SRC_ABSENCE))
    gaps.append(table.gap("B2", 2026, "%", "SG spatial concentration within one system"))
    records.append(SPATIAL_GAP.coded_absence(REGION, SRC_ABSENCE))
    records.append(_emit_b3(table.take("B3", 2026, "GW")))
    records.extend(_emit_c1(table, parents))
    for year in A1_SOURCES:
        records.append(_emit_c2(table.take("C2", year, "MtCO₂/yr"), parents))
    records.extend(_emit_d1(table))
    table.check_used()

    # D2: zone 1A (tropical rainforest), effectively no free-cooling headroom.
    pue = load_pue_central(DEFAULT_PUE_REGISTRY_CSV, REGION)
    if pue:
        records.append(
            make_record(
                "D2",
                pue["value"],
                "PUE band",
                int(pue["source_year"]),
                f"climate_zone_{pue['climate_zone']}:SG_national Typical "
                "energy efficiency (PUE) of a large modern data centre in "
                "Singapore's tropical climate.",
                pue["tier"],
                pue["source_id"],
                [],
                "Hot and humid all year, so there is almost no free cooling and "
                "efficiency is the weakest in the panel. Range "
                f"{pue['band_low']} to {pue['band_high']}; any PUE used "
                "elsewhere must stay inside it. The old 1.42 figure is retired.",
                unc_low=pue["band_low"],
                unc_high=pue["band_high"],
            )
        )
    else:
        gaps.append("D2: the central PUE registry carries no central row for SG")
        records.append(
            make_record(
                "D2",
                "no_official_series",
                "PUE band",
                EVIDENCE_YEAR,
                "climate_zone:SG_pue_registry",
                3,
                SRC_ABSENCE,
                [],
                "reason: the shared PUE registry has no central value for "
                "Singapore, and none is invented.",
            )
        )

    aq_path = DEFAULT_AQUEDUCT_BASELINE_CSV
    if aq_path.exists():
        aq = _reduce_aqueduct(_aqueduct_singapore_rows(aq_path))
        records.append(
            make_record(
                "D3a",
                aq["label"],
                "Aqueduct stress class",
                2023,
                "aqueduct40_baseline_annual_bws:SG_single_catchment "
                "Water-stress level for Singapore's single river catchment "
                f"(WRI Aqueduct, catchment {aq['pfaf_id']}).",
                3,
                SRC_AQUEDUCT,
                [],
                f"Local water use is {aq['bws_raw'] * 100:.1f}% of local "
                "supply. Singapore relies mostly on imported, desalinated and "
                "recycled water, which this score does not capture, so low "
                "stress does not mean cooling water is plentiful. Singapore's "
                "cooling burden shows up in electricity use (D2) instead.",
            )
        )
    else:
        gaps.append("D3a: pending shared Aqueduct download")
        records.append(
            make_record(
                "D3a",
                "no_official_series",
                "Aqueduct stress class",
                2023,
                "aqueduct40_baseline_annual_bws:SG_pending_download",
                3,
                SRC_ABSENCE,
                [],
                "reason: the shared Aqueduct file has not been downloaded yet.",
            )
        )

    # A stable sort into contract order keeps within-indicator order (C1 years,
    # D1 fuels, B1 bases).
    records.sort(key=lambda r: contract.indicator_ids.index(r["indicator_id"]))

    sources = build_sources()
    validate_records(
        records,
        contract,
        collect_source_ids(sources_dir, sources),
    )

    real_ids = {
        r["indicator_id"]
        for r in records
        if not (isinstance(r["value"], str) and r["value"] in contract.coded_absences)
    }
    n_real = len(real_ids & set(contract.indicator_ids))
    gap_ids = sorted(set(contract.indicator_ids) - real_ids)
    banner = (
        f"{n_real}/{len(contract.indicator_ids)} indicators from real data; gaps: "
        + (", ".join(gap_ids) if gap_ids else "none")
        + (f" - details: {'; '.join(gaps)}" if gaps else "")
    )

    return RunResult(
        records=records,
        banner=banner,
        gaps=gaps,
        warnings=[],
        sources=sources,
    )


def write_outputs(
    result: RunResult,
    out_dir: Path = DEFAULT_OUT_DIR,
    sources_csv: Path = DEFAULT_SOURCES_CSV,
) -> tuple[Path, Path]:
    notes = [
        "",
        "## Current notes",
        "",
        "- A1 and C2 cover 2020 and 2024. C2 pairs each year with its own EMA factor.",
        "- A2 includes the provisional allocation in B3. Do not add it again.",
        "- A3 uses ACE’s common 2030 level and 2035 reference with low and high cases.",
        "- B1 retains the numerical 2020 share. MDDI describes 2024 only as slightly above 10%.",
        "- Coincident peak share is unavailable. B2 does not apply to a single zone.",
    ]
    return write_region_outputs(result, out_dir, sources_csv, REGION, "Singapore", notes)


def main() -> int:
    try:
        result = run_singapore()
    except LoaderAbort as exc:
        print(f"ABORT: {exc}")
        return 2
    records_path, summary_path = write_outputs(result)
    print(result.banner)
    for warning in result.warnings:
        print(f"WARNING: {warning}")
    print(f"records: {records_path}")
    print(f"summary: {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
