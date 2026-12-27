"""Australia NEM loader.

AU is the National Electricity Market (NSW incl. ACT, VIC, QLD, SA, TAS), not
the country: WA's SWIS and the NT are excluded (docs/INDICATOR_CONTRACT.md,
section 4).
NEM maximum demand is the coincident NEM-wide figure, never the sum of the
regional maxima. A2 is a derived NSW+VIC rating estimate
(src/scripts/australia/rated_capacity_floor.py).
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
    basis_label,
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
DEFAULT_EVIDENCE_DIR = REPO_ROOT / "inputs/data/australia"
DEFAULT_CONTRACT_PATH = common.DEFAULT_CONTRACT_PATH
DEFAULT_GATED_CSV = REPO_ROOT / "inputs/data/australia/au_nem_gated_values.csv"
DEFAULT_SOURCES_DIR = REPO_ROOT / "docs/sources"
DEFAULT_SOURCES_CSV = DEFAULT_SOURCES_DIR / "au.csv"
DEFAULT_OUT_DIR = REPO_ROOT / "outputs/australia"

REGION = "AU"
REGION_LABEL = "Australia NEM"
EVIDENCE_YEAR = 2026
SRC_ABSENCE = "au_nem_loader_coded_absence"
SRC_CDEII = "au_nem_aemo_cdeii"
SRC_A3_CHART = "au_nem_aemo_isp_2026_chart_data"
SRC_A3_ASSUMPTIONS = "au_nem_aemo_isp_2026_iasr_workbook"
SRC_OXFORD = "au_nem_oxford_economics_dc_energy"
SRC_QED_Q2 = "au_nem_aemo_qed_q2_2026_report"
#: The DATABOOK series (26 workbooks, 2020 Q1-2026 Q2), distinct from the QED report rows.
SRC_QED_DATABOOKS = "au_nem_aemo_qed"
#: Registered in docs/sources/ie.csv; the one Aqueduct file serves every region.
SRC_AQUEDUCT = "wri_aqueduct40_baseline"

B1_YEARS = (2025, 2019)
B2_ZONES = ("NSW", "QLD", "SA", "TAS", "VIC")

C1_YEARS = ("2021", "2022", "2023", "2024", "2025")
A3_HORIZONS = ("2030", "2035", "2040", "2050")
A3_SCENARIO_GROUPS = (
    ("slower_growth", SRC_A3_ASSUMPTIONS, ("documentary", "derived_estimate")),
    ("step_change", SRC_A3_CHART, ("documentary",)),
    ("accelerated_transition", SRC_A3_ASSUMPTIONS, ("documentary", "derived_estimate")),
)

make_record = partial(common.make_record, REGION)


PEAK_GAP = IndicatorEvidenceSpec(
    "B1",
    "no_official_series",
    "%",
    EVIDENCE_YEAR,
    "system_peak:AU_NEM_data_centres Data centres' share of peak "
    "electricity demand on Australia's eastern grid (NEM). The peak is "
    "the whole grid's highest demand at one moment, not the sum of each "
    "region's own peak.",
    # This flag is right only while the numerator is a capacity, as in Ireland.
    # A measured DC peak-power series would make it wrong.
    ("capacity_not_consumption",),
    "no one publishes data centres' demand at the moment of the eastern "
    "grid's (NEM) peak, so this share cannot be calculated. Capacity "
    "figures are not used as a silent substitute.",
)


def build_sources() -> list[dict]:
    return load_source_rows(DEFAULT_SOURCES_CSV)


def _c2_record(row: dict) -> dict:
    return make_record(
        "C2",
        parse_numeric_value(row),
        "MtCO₂e/yr",
        int(row["year"]),
        row["basis"],
        2,
        SRC_OXFORD,
        ["derived_estimate", "facility_level", "attributional", "annual_carbon_intensity"],
        "Uses AEMO CDEII sent-out combustion plus fugitive CO₂e for the same July-June months as the "
        "electricity use. Rounded to 2 significant figures. Metered use "
        "already includes cooling.",
    )


def _c1_record(row: dict) -> dict:
    year = int(row["year"])
    return make_record(
        "C1",
        parse_numeric_value(row),
        "gCO₂e/kWh",
        year,
        row["basis"],
        2,
        SRC_CDEII,
        ["attributional", "annual_carbon_intensity"],
        "Combustion plus fugitive emissions divided by sent-out electricity from AEMO's official "
        "index, checked against AEMO's quarterly reports.",
    )


def _c1_2020_record(row: dict) -> dict:
    """Calendar 2020 comes from the QED databooks: AEMO's contract year starts 2020-12-27, so CDEII files hold only five days of 2020."""
    return make_record(
        "C1",
        parse_numeric_value(row),
        "gCO₂e/kWh",
        int(row["year"]),
        row["basis"],
        2,
        SRC_QED_DATABOOKS,
        ["attributional", "annual_carbon_intensity", "derived_estimate"],
        "Sent-out combustion plus fugitive CO₂e from AEMO's quarterly reports because no annual file "
        "covers 2020; the same method reproduces 2021-2024 almost exactly. "
        "Same series as the other years, not an estimate from neighbouring "
        "years.",
    )


def _a3_record(row: dict, source_id: str, flags: tuple[str, ...]) -> dict:
    year = int(row["year"])
    if basis_label(row["basis"]) == "AU_NEM_isp2026_step_change":
        note = "One point on AEMO's central scenario, not an average of " "scenarios."
        if year == 2050:
            note += " Rounds to the 34 TWh stated in the 2026 ISP report."
    else:
        note = (
            "One point on one AEMO scenario, not an average of scenarios. The "
            "five-region sum was checked against AEMO's published eastern-grid "
            "total."
        )
    return make_record(
        "A3",
        parse_numeric_value(row),
        "TWh",
        year,
        row["basis"],
        2,
        source_id,
        list(flags),
        note,
    )


def _a1_record(row: dict) -> dict:
    return make_record(
        "A1",
        parse_numeric_value(row),
        "TWh/yr",
        int(row["year"]),
        row["basis"],
        2,
        SRC_OXFORD,
        ["facility_level", "derived_estimate"],
        "Conditional on rounding to 0.1 TWh and one percentage point, the input product spans 3.75375–3.89075 TWh. B1 is reported by the same study. No denominator is inferred.",
    )


def _a2_record(row: dict) -> dict:
    value = parse_numeric_value(row)
    try:
        low, high = float(row["unc_low"]), float(row["unc_high"])
    except (KeyError, TypeError, ValueError) as exc:
        raise LoaderAbort("A2 requires numeric unc_low and unc_high in GW") from exc
    if not (0 < low <= value <= high and math.isfinite(high)):
        raise LoaderAbort("A2 capacity must lie within its positive, finite GW bounds")
    return make_record(
        "A2",
        value,
        "GW",
        int(row["year"]),
        row["basis"],
        3,
        SRC_QED_Q2,
        ["derived_estimate", "capacity_not_consumption"],
        "The 1.37 GW midpoint comes from three paired load factors and mature realisations. It establishes neither measured contracts nor a NEM minimum.",
        unc_low=low,
        unc_high=high,
    )


def _b3_record(row: dict) -> dict:
    """Transcribed from QED report prose: the databook's Figure 67 is a raster with no numeric cells."""
    return make_record(
        "B3",
        parse_numeric_value(row),
        "GW",
        int(row["year"]),
        row["basis"],
        2,
        SRC_QED_Q2,
        ["capacity_not_consumption", "documentary"],
        "AEMO's own total: 7.6 GW applying to connect plus 1.4 GW being "
        "implemented. Not built, so never add it to operating capacity (A2). "
        "52% New South Wales, 31% Victoria, 17% South Australia. AEMO only "
        "started reporting this in 2026 (5.4 GW in Q1), so it is not yet a "
        "trend.",
    )


def _b1_energy_record(row: dict) -> dict:
    return make_record(
        "B1",
        parse_numeric_value(row),
        "%",
        int(row["year"]),
        row["basis"],
        2,
        SRC_OXFORD,
        ["facility_level"],
        "A share of annual energy, not of peak demand; the peak share is "
        "recorded separately as unavailable.",
    )


def _b2_record(row: dict) -> dict:
    return make_record(
        "B2",
        parse_numeric_value(row),
        "%",
        int(row["year"]),
        row["basis"],
        2,
        SRC_A3_ASSUMPTIONS,
        ["derived_estimate"],
        "From AEMO's forecast for 2025-26, not measured data; no measured "
        "regional split exists. Shares are of electricity use, not capacity "
        "or number of sites. Queensland's figure only reflects known projects.",
    )


def _d1_record(row: dict) -> dict:
    return make_record(
        "D1",
        parse_numeric_value(row),
        "%",
        int(row["year"]),
        row["basis"],
        2,
        SRC_A3_CHART,
        ["attributional"],
        "Actual 2024-25 generation from AEMO's 2026 ISP chart data. Share of "
        "electricity generated, not capacity; battery and pumped-hydro output "
        "are excluded.",
    )


#: NEM dispatch zone -> GADM level-1 province used by Aqueduct; they coincide
#: geographically for the five NEM regions.
B2_ZONE_TO_PROVINCE = {
    "NSW": "New South Wales",
    "QLD": "Queensland",
    "SA": "South Australia",
    "TAS": "Tasmania",
    "VIC": "Victoria",
}

#: Default is total withdrawal; the check re-runs on area and electric-power
#: weights and emits only if all three agree on the band.
AQUEDUCT_WEIGHT_COLUMNS = (
    "w_awr_def_tot_weight_fraction",
    "w_awr_elp_tot_weight_fraction",
    "area_km2",
)

#: bws_score band edges, from the file's own score-to-label mapping.
AQUEDUCT_BANDS = (
    (0.0, 1.0, "Low (<10%)"),
    (1.0, 2.0, "Low - Medium (10-20%)"),
    (2.0, 3.0, "Medium - High (20-40%)"),
    (3.0, 4.0, "High (40-80%)"),
    (4.0, 5.001, "Extremely High (>80%)"),
)

#: "Arid and Low Water Use" scores 5.0 like "Extremely High" but means the
#: opposite, so it is excluded from the mean (including it moves the NEM from
#: Low-Medium to Medium-High).
AQUEDUCT_ARID_CAT = "-1.0"
AQUEDUCT_NODATA_CAT = "-9999.0"


def _aqueduct_band(score: float) -> str:
    for low, high, label in AQUEDUCT_BANDS:
        if low <= score < high:
            return label
    raise LoaderAbort(f"D3a: bws_score {score} falls outside every Aqueduct band")


def _aqueduct_province_score(
    rows: list[dict], province: str, weight_column: str
) -> tuple[float, float, int]:
    """Arid and No Data catchments count in the arid share, never in the mean."""
    scored_num = scored_den = arid = 0.0
    n = 0
    for row in rows:
        if row.get("name_1") != province:
            continue
        try:
            weight = float(row[weight_column])
        except (KeyError, ValueError):
            continue
        if weight <= 0:
            continue
        cat = row.get("bws_cat")
        if cat == AQUEDUCT_NODATA_CAT:
            continue
        if cat == AQUEDUCT_ARID_CAT:
            arid += weight
            continue
        scored_num += weight * float(row["bws_score"])
        scored_den += weight
        n += 1
    if not scored_den:
        raise LoaderAbort(f"D3a: no scored Aqueduct catchments for {province}")
    return scored_num / scored_den, arid / (scored_den + arid) * 100.0, n


def _d3a_load_weighted(csv_path: Path, b2_records: list[tuple[str, dict]]) -> dict:
    """Contract D3a reduction: withdrawal-weighted mean bws_score per province, combined by B2's emitted consumption shares.

    Province level only: the extract has no city codes, so Sydney and Melbourne
    catchments cannot be isolated.
    """
    shares = {}
    for zone, record in b2_records:
        if zone not in B2_ZONE_TO_PROVINCE:
            continue
        shares[B2_ZONE_TO_PROVINCE[zone]] = float(record["value"])
    if len(shares) != len(B2_ZONES):
        raise LoaderAbort(
            "D3a: could not read all five B2 zone shares from the emitted B2 "
            f"records; got {sorted(shares)}. D3a weights by B2 rather than by "
            "a hardcoded split, so a B2 change must not silently pass through."
        )

    with open(csv_path, encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r.get("name_0") == "Australia"]

    variants: dict[str, float] = {}
    detail: dict[str, tuple[float, float, int]] = {}
    for weight_column in AQUEDUCT_WEIGHT_COLUMNS:
        parse_numeric_value = den = 0.0
        for province, share in shares.items():
            mean, arid, n = _aqueduct_province_score(rows, province, weight_column)
            if weight_column == AQUEDUCT_WEIGHT_COLUMNS[0]:
                detail[province] = (mean, arid, n)
            parse_numeric_value += mean * share
            den += share
        variants[weight_column] = parse_numeric_value / den

    bands = {_aqueduct_band(v) for v in variants.values()}
    if len(bands) != 1:
        raise LoaderAbort(
            "D3a: the weighted mean lands in different Aqueduct bands "
            f"depending on the catchment weighting used: {variants}. The "
            "class is then an artefact of the weighting choice and must not "
            "be emitted as a single value."
        )
    primary = variants[AQUEDUCT_WEIGHT_COLUMNS[0]]
    return {
        "label": _aqueduct_band(primary),
        "score": primary,
        "variants": variants,
        "shares": shares,
        "detail": detail,
    }


def run_australia(
    evidence_dir: Path = DEFAULT_EVIDENCE_DIR,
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
    gaps.append(
        table.gap("B1", 2026, "%", "AU-NEM data-centre share of NEM coincident maximum demand")
    )
    records.append(_a1_record(table.take("A1", 2025, "TWh/yr")))
    records.append(_a2_record(table.take("A2", 2026, "GW")))
    for scenario, source_id, flags in A3_SCENARIO_GROUPS:
        for year in A3_HORIZONS:
            row = table.take("A3", year, "TWh", scenario)
            if basis_label(row["basis"]) != f"AU_NEM_isp2026_{scenario}":
                raise LoaderAbort(f"A3: inconsistent scenario for {scenario} {year}")
            records.append(_a3_record(row, source_id, flags))
    for year in B1_YEARS:
        records.append(_b1_energy_record(table.take("B1", year, "%")))
    records.append(PEAK_GAP.coded_absence(REGION, SRC_ABSENCE))
    # D3a weights the catchments by these same emitted shares.
    b2_emitted = [(zone, _b2_record(table.take("B2", 2026, "%", zone))) for zone in B2_ZONES]
    records.extend(record for _, record in b2_emitted)
    records.append(_b3_record(table.take("B3", 2026, "GW")))
    records.append(_c1_2020_record(table.take("C1", 2020, "gCO₂e/kWh")))
    records.extend(_c1_record(table.take("C1", year, "gCO₂e/kWh")) for year in C1_YEARS)
    records.append(_c2_record(table.take("C2", 2025, "MtCO₂e/yr")))
    for fuel in (
        "Black coal",
        "Brown coal",
        "Mid-merit gas",
        "Flexible gas",
        "Hydro",
        "Onshore wind",
        "Utility solar",
        "Rooftop solar and other small-scale solar",
        "Biomass",
        "Offshore wind",
    ):
        records.append(_d1_record(table.take("D1", 2025, "%", fuel)))
    table.take("A1", 2025, "TWh/yr", "national")  # Parent of the derived NEM value.
    table.check_used()

    pue = load_pue_central(DEFAULT_PUE_REGISTRY_CSV, REGION)
    if pue:
        records.append(
            make_record(
                "D2",
                pue["value"],
                "PUE band",
                int(pue["source_year"]),
                f"climate_zone_{pue['climate_zone']}:AU_NEM_Sydney_Melbourne "
                "Typical energy efficiency (PUE) of a large modern data centre "
                "in Sydney's and Melbourne's climates.",
                pue["tier"],
                pue["source_id"],
                [],
                "Sydney is warm and humid; Melbourne is milder with more free "
                "cooling. The central value weights the two cities by their "
                "share of data-centre electricity use (about 74% Sydney, 26% "
                f"Melbourne). Range {pue['band_low']} to {pue['band_high']}; "
                "any PUE used elsewhere must stay inside it.",
                unc_low=pue["band_low"],
                unc_high=pue["band_high"],
            )
        )
    else:
        gaps.append("D2: the central PUE registry carries no central row for AU")
        records.append(
            make_record(
                "D2",
                "no_official_series",
                "PUE band",
                EVIDENCE_YEAR,
                "climate_zone:AU_NEM_pue_registry",
                3,
                SRC_ABSENCE,
                [],
                "reason: the shared PUE registry has no central value for "
                "Australia, and none is invented.",
            )
        )

    aq_path = DEFAULT_AQUEDUCT_BASELINE_CSV
    if aq_path.exists():
        d3a = _d3a_load_weighted(aq_path, b2_emitted)
        records.append(
            make_record(
                "D3a",
                d3a["label"],
                "Aqueduct stress class",
                2023,
                "aqueduct40_baseline_annual_bws:AU_NEM_province_load_weighted "
                "Water-stress level across the eastern grid's states, weighted "
                "by where data centres use electricity (WRI Aqueduct).",
                3,
                SRC_AQUEDUCT,
                [],
                "Shows how stressed local water sources are, not how much water "
                "data centres use. State level only: Sydney's and Melbourne's "
                "own catchments cannot be isolated, and about a sixth of the "
                "weighted area is highly stressed. Arid areas are left out. "
                f"Weighted score {d3a['score']:.2f}; three different "
                "weightings give the same class.",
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
                "aqueduct40_baseline_annual_bws:AU_NEM_NSW_VIC_unresolved",
                3,
                SRC_ABSENCE,
                [],
                "reason: the shared Aqueduct file has not been downloaded yet.",
            )
        )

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
        + (f" - placeholder details: {'; '.join(gaps)}" if gaps else "")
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
        "- A1, A2, B1 (annual-energy), B2, A3, C1, C2 and D1 are "
        "populated from verified rows; D2 comes from the shared central PUE "
        "registry. B1 (peak) remains an unfilled placeholder.",
        "- A2 is a two-state midpoint for NSW and Victoria. The paired assumptions give 1.284–1.462 GW. The 9 GW connection pipeline is a separate stage.",
        "- A1 takes 98% of 3.9 TWh nationally, giving 3.822 TWh before rounding to 3.8. The rounding interval is conditional on the precision of the published inputs.",
        "- C2 = A1 × C1 / 1000 is emitted on the FINANCIAL-YEAR basis: A1 is a "
        "financial year and the emitted C1 series is "
        "calendar years, so the intensity is recomputed over A1's own window "
        "(1 July 2024 - 30 June 2025) rather than pairing two different "
        "twelve-month periods. The two adjacent calendar years are 5.8 per "
        "cent apart, so the choice is material. C2 is reported to two "
        "significant figures because A1 is.",
    ]
    notes.extend(
        [
            "",
            "## Measurement bases",
            "",
            "Annual B1 uses the reported NEM operational sent-out share. C1 is calendar-year sent-out combustion plus fugitive CO₂e. FY2025 C2 uses 591.0689 gCO₂e/kWh for July 2024–June 2025. FY2025 D1 and FY2026 projected B2 use June year ends.",
        ]
    )
    return write_region_outputs(
        result,
        out_dir,
        sources_csv,
        REGION,
        REGION_LABEL,
        notes,
        boundary=(
            f"Region `{REGION}` is the Australian **National Electricity Market** "
            "(NSW/ACT, VIC, QLD, SA, TAS), not the whole country. Western "
            "Australia (SWIS) and the Northern Territory are separate grids and "
            "are outside this boundary."
        ),
    )


def main() -> int:
    try:
        result = run_australia()
    except LoaderAbort as exc:
        print(f"ABORT: {exc}")
        return 2
    records_path, summary_path = write_outputs(result)
    print(result.banner)
    for warning in result.warnings:
        print(f"WARNING: {warning}")
    print(f"records: {records_path}")
    print(f"summary: {summary_path}")
    print(
        f"{REGION_LABEL} emits every contract indicator from real data. ONE coded "
        "absence remains - B1 on the PEAK basis, which contract section 3 B1 "
        "licenses as a legitimate absence because AEMO publishes no NEM "
        "coincident data-centre peak. AU was CROSSED into rq3-sim on "
        "2026-09-01 with that absence carried across as a reported finding; "
        "the crossing protocol is still a manual copy and this loader still "
        "states the position rather than granting permission, so re-running "
        "it does not re-cross anything. If this file's output has changed, "
        "the copy in rq3-sim/inputs/baselines/ is now stale until someone "
        "copies it again - scripts/checks/baseline_sync.py is what notices."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
