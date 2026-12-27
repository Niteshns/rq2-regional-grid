"""Ireland loader for the RQ2 indicator contract.

The loader combines selected Irish table rows with direct file reads.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from functools import partial
from pathlib import Path

import pandas as pd
from data_loaders.core import common
from data_loaders.core.common import (
    LoaderAbort,
    basis_family,
    convert_gwh_to_twh,
    estimate_scope2_emissions_mt,
    parse_contract,
    parse_numeric_value,
    validate_records,
)
from data_loaders.core.reporting import RunResult as RegionalResult
from data_loaders.core.reporting import write_region_outputs
from data_loaders.core.selection import RegionalTable
from data_loaders.core.sources import collect_source_ids, load_source_rows
from data_loaders.readers.aqueduct import (
    DEFAULT_AQUEDUCT_BASELINE_CSV,
    load_aqueduct,
)
from data_loaders.readers.ember import DEFAULT_EMBER_CSV, load_ember
from data_loaders.readers.pue import DEFAULT_PUE_REGISTRY_CSV, load_pue_central

REPO_ROOT = common.REPO_ROOT
DEFAULT_RAW_DIR = REPO_ROOT / "inputs/data/ireland/raw/cso"
DEFAULT_CONTRACT_PATH = common.DEFAULT_CONTRACT_PATH
DEFAULT_GATED_CSV = REPO_ROOT / "inputs/data/ireland/ie_gated_values.csv"
DEFAULT_SOURCES_DIR = REPO_ROOT / "docs/sources"
DEFAULT_SOURCES_CSV = DEFAULT_SOURCES_DIR / "ie.csv"
DEFAULT_OUT_DIR = REPO_ROOT / "outputs/ireland"

REGION = "IE"

EMBER_AREA = "Ireland"
AQUEDUCT_COUNTRY = "Ireland"
AQUEDUCT_PROVINCE = "Dublin"  # GADM level-1; B2 puts 97% of the estate here

make_record = partial(common.make_record, REGION)

CSO_ENCODING = "utf-8-sig"  # CSO PxStat CSVs carry a BOM


def load_cso_dc_consumption(csv_path: Path) -> pd.DataFrame:
    """Years without all four quarters are dropped (listed in attrs["incomplete_years"])."""

    df = pd.read_csv(csv_path, encoding=CSO_ENCODING)
    df = df[df["UNIT"] == "GWh"].copy()
    df["year"] = df["Quarter"].str.slice(0, 4).astype(int)
    df["VALUE"] = pd.to_numeric(df["VALUE"])

    cat_col = "Electricity Consumption"
    pivot = (
        df.groupby(["year", cat_col])
        .agg(gwh=("VALUE", "sum"), quarters=("Quarter", "nunique"))
        .reset_index()
    )
    complete = pivot[pivot["quarters"] == 4]
    incomplete_years = sorted(set(pivot["year"]) - set(complete["year"]))

    dc = complete[complete[cat_col] == "Data centres"].set_index("year")["gwh"]
    total = complete[complete[cat_col] == "All metered electricity consumption"].set_index("year")[
        "gwh"
    ]
    out = pd.DataFrame({"dc_gwh": dc, "total_gwh": total}).dropna()
    out.attrs["incomplete_years"] = incomplete_years
    return out


def build_sources() -> list[dict]:
    return load_source_rows(DEFAULT_SOURCES_CSV)


@dataclass
class RunResult(RegionalResult):
    ember_path: Path
    ember_vintage: int


def run_ireland(
    raw_dir: Path = DEFAULT_RAW_DIR,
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

    ter_by_year = {y: table.take("B1", y, "TWh", "annual") for y in range(2020, 2025)}
    peaks = {
        "winter_peak": ("recorded_winter_peak", "recorded 2024 winter peak demand", "winter peak"),
        "calendar_peak": (
            "calendar_peak",
            "recorded 2024 calendar-year peak demand",
            "calendar-year peak",
        ),
        "adjusted_peak": (
            "adjusted_peak",
            "weather-adjusted 2024 winter peak demand",
            "weather-adjusted winter peak",
        ),
    }
    peak_row = table.take("B1", 2024, "MW", tuple(peaks))
    contracted_row = table.take("B3", 2026, "GW", "contracted")
    queued_row = table.take("B3", 2026, "GW", "interest")
    b2_row = table.take("B2", 2025, "%")
    a3_2034 = table.take("A3", 2034, "TWh")
    a3_2025 = table.take("A3", 2025, "TWh")
    a3_share_2034 = table.take("A3", 2034, "%", "previous_share", optional=True)
    a3_mva_rows = [
        table.take("A3", 2035, "MVA", scenario, optional=True)
        for scenario in ("low", "median", "high")
    ]
    a2_mva_rows = [
        table.take("A2", 2025, "MVA", level, optional=True)
        for level in ("transmission", "distribution")
    ]
    table.check_used(other_roles=("grid_demand", "grid_peak"))

    cso = load_cso_dc_consumption(
        raw_dir / "cso_data_centre_metered_electricity_consumption_2015_2024_2026-07-14.csv"
    )
    if cso.attrs["incomplete_years"]:
        gaps.append(f"CSO years dropped (not 4 quarters): {cso.attrs['incomplete_years']}")
    cso_share_by_year: dict[int, float] = {}
    for year, row in cso.iterrows():
        records.append(
            make_record(
                "A1",
                round(convert_gwh_to_twh(row["dc_gwh"]), 3),
                "TWh/yr",
                int(year),
                "annual_energy:IE_cso_metered_facility_level Data-centre "
                "electricity use in Ireland, measured by grid meters (CSO).",
                1,
                "ie_cso_mec02",
                ["facility_level", "boundary_republic_only"],
                "Covers electricity taken from the grid only; on-site "
                "generation is not seen. Which sites count as data centres is "
                "the CSO's judgement. Metered use already includes cooling.",
            )
        )
        # The CSO's own share, quoted in B1's notes.
        cso_share_by_year[int(year)] = round(row["dc_gwh"] / row["total_gwh"] * 100.0, 3)

    airaa_context_note = (
        "No official figure for connected data-centre capacity exists. "
        "EirGrid's other figures (about 2,100 MVA at transmission and 300 MVA "
        "at distribution level) also include other new large technology "
        "users."
    )
    records.append(
        make_record(
            "A2",
            parse_numeric_value(contracted_row),
            "GW",
            int(contracted_row["year"]),
            "contracted_capacity:IE_data_centres Grid capacity "
            "contracted for data centres only (signed, not necessarily "
            "connected), Ireland.",
            2,
            "ie_eirgrid_dc_constrained_2026_05",
            ["capacity_not_consumption", "documentary", "boundary_republic_only"],
            f"{airaa_context_note} Same figure as B3.",
        )
    )
    for row in a2_mva_rows:
        if row:
            records.append(
                make_record(
                    "A2",
                    parse_numeric_value(row),
                    "MVA",
                    int(row["year"]),
                    f"context:IE_unit_as_printed {row['basis']}",
                    2,
                    "ie_eirgrid_airaa_2026_2035",
                    ["capacity_not_consumption", "documentary", "boundary_republic_only"],
                    "Context only. Shown in MVA as published (unit_as_printed), "
                    "never converted to MW or GW, and never added to other "
                    "records.",
                )
            )

    records.append(
        make_record(
            "A3",
            parse_numeric_value(a3_2025),
            "TWh",
            int(a3_2025["year"]),
            "projection_point:IE_airaa2026_median_dc_plus_ntl EirGrid "
            "median forecast of electricity use by data centres and other "
            "new large technology users combined, Ireland, 2025 (AIRAA "
            "2026-2035).",
            2,
            "ie_eirgrid_airaa_2026_2035_workbook",
            ["documentary", "boundary_republic_only"],
            "Start of the forecast range. No data-centre-only forecast is "
            "published. Replaces 9.41 TWh from the previous edition.",
        )
    )
    records.append(
        make_record(
            "A3",
            parse_numeric_value(a3_2034),
            "TWh",
            int(a3_2034["year"]),
            "projection_point:IE_airaa2026_median_dc_plus_ntl EirGrid "
            "median forecast of electricity use by data centres and other "
            "new large technology users combined, Ireland, 2034 (AIRAA "
            "2026-2035).",
            2,
            "ie_eirgrid_airaa_2026_2035_workbook",
            ["documentary", "boundary_republic_only"],
            "End of the forecast range. Replaces 14.56 TWh from the "
            "previous edition; EirGrid's 2035 figure is 16.17 TWh."
            + (
                f" The {a3_share_2034['value']}% share of total demand "
                "quoted for 2034 is from the previous edition and does "
                "not match these figures."
                if a3_share_2034
                else ""
            ),
        )
    )
    for row in a3_mva_rows:
        if row:
            records.append(
                make_record(
                    "A3",
                    parse_numeric_value(row),
                    "MVA",
                    int(row["year"]),
                    f"context:IE_unit_as_printed {row['basis']}",
                    2,
                    "ie_eirgrid_airaa_2026_2035_workbook",
                    ["capacity_not_consumption", "documentary", "boundary_republic_only"],
                    "Context only. Forecast demand shown in MVA as published "
                    "(unit_as_printed), not energy; data centres and other new "
                    "large technology users combined. Not the main A3 figure.",
                )
            )

    # B1: each year divides that year's published CSO numerator by that year's
    # published TER; nothing is backcast. Figure 4.6 and Table A2.1 overlap only at
    # 2024 and agree exactly there; 2024 still comes from A2.1.
    a1_by_year = {r["year"]: r for r in records if r["indicator_id"] == "A1"}
    for year in sorted(ter_by_year):
        a1_row = a1_by_year.get(year)
        if not a1_row:
            continue
        ter_twh = parse_numeric_value(ter_by_year[year])
        if ter_twh <= 0:
            raise LoaderAbort(f"B1 annual demand must be positive for {year}")
        share = a1_row["value"] / ter_twh * 100.0
        historic = year != 2024
        records.append(
            make_record(
                "B1",
                round(share, 3),
                "%",
                year,
                "annual_energy:IE_cso_dc_over_airaa_ter Data centres' metered "
                "electricity use (CSO) as a share of Ireland's total "
                "electricity requirement (EirGrid).",
                2,
                "ie_derived",
                ["facility_level", "boundary_republic_only", "documentary"],
                f"The total requirement of {ter_twh:g} TWh includes grid "
                "losses and on-site generation, so this share is lower than "
                "the CSO's share of metered use alone "
                f"({cso_share_by_year[year]:g}%); both are correct."
                + (" Both parts are actual published figures for this year." if historic else ""),
            )
        )
    peak_mw = parse_numeric_value(peak_row)
    if peak_mw <= 0:
        raise LoaderAbort("B1 peak demand must be positive")
    contracted = parse_numeric_value(contracted_row)
    suffix, description, peak_type = peaks[peak_row["role"]]
    records.append(
        make_record(
            "B1",
            round(contracted * 1000.0 / peak_mw * 100.0, 3),
            "%",
            2024,
            f"system_peak:IE_contracted_dc_over_{suffix} "
            f"2026 data-centre contracted capacity as a share of Ireland's {description} ({peak_mw:g} MW).",
            2,
            "ie_derived",
            ["capacity_not_consumption", "boundary_republic_only", "documentary"],
            f"Proxy only. The numerator is {contracted:g} GW contracted in 2026. "
            f"The denominator is the {peak_mw:,g} MW {peak_type} in 2024. "
            "Exclude from coincident demand comparisons.",
        )
    )

    records.append(
        make_record(
            "B2",
            parse_numeric_value(b2_row),
            "%",
            int(b2_row["year"]),
            "spatial_concentration:IE_dublin_facility_count Share of "
            "Ireland's data centres located in Dublin, by number of "
            "facilities.",
            2,
            "ie_cru_2025236",
            ["documentary", "boundary_republic_only"],
            "Counts facilities, not capacity or electricity use (CRU).",
        )
    )

    # B3: two records, never summed.
    records.append(
        make_record(
            "B3",
            parse_numeric_value(contracted_row),
            "GW",
            int(contracted_row["year"]),
            "queued_contracted_requested_capacity:IE_contracted_dc_only "
            "Grid capacity with signed connection agreements for data "
            "centres, Ireland, May 2026.",
            2,
            "ie_eirgrid_dc_constrained_2026_05",
            ["capacity_not_consumption", "documentary", "boundary_republic_only"],
            "Mostly in greater Dublin. Contracted is not built. Never add "
            f"to the {queued_row['value']} GW of expressed interest.",
        )
    )
    records.append(
        make_record(
            "B3",
            parse_numeric_value(queued_row),
            "GW",
            int(queued_row["year"]),
            "queued_contracted_requested_capacity:"
            "IE_queued_interest_not_contracted Further data-centre demand "
            "that developers have expressed interest in, Ireland, 2026.",
            2,
            "ie_eirgrid_dc_constrained_2026_05",
            ["capacity_not_consumption", "documentary", "boundary_republic_only"],
            "Interest only: not a formal queue, not contracted and not "
            "built, with no timeframe given. Never add to the contracted "
            "figure.",
        )
    )

    # Ember's Ireland is the Republic, not the all-island SEM (ISO IRL; no NI or SEM
    # area; Ember puts NI under the UK), so both families carry
    # boundary_republic_only.
    ember_path = DEFAULT_EMBER_CSV
    ember = load_ember(ember_path, EMBER_AREA)
    for year in sorted(y for y in ember["ci"] if y >= 2015):
        records.append(
            make_record(
                "C1",
                ember["ci"][year],
                "gCO₂e/kWh",
                year,
                "annual_carbon_intensity:IE_ember_production Average carbon intensity of "
                "electricity generated in Ireland (Ember production life-cycle CO₂e).",
                2,
                "ember_yearly_global",
                ["attributional", "annual_carbon_intensity", "boundary_republic_only"],
                "Republic of Ireland only, not Northern Ireland. Based on where "
                "electricity is generated; not calculated from the generation "
                "mix.",
            )
        )
    mix_year = max(ember["mix"])
    for fuel, share in sorted(ember["mix"][mix_year].items()):
        records.append(
            make_record(
                "D1",
                share,
                "%",
                mix_year,
                f"annual_generation_share:IE_ember_production fuel={fuel}; "
                "share of Ireland's electricity generation by source (Ember).",
                2,
                "ember_yearly_global",
                ["attributional", "boundary_republic_only"],
                "Share of electricity generated, not capacity; imports are "
                "excluded. Republic of Ireland only, not Northern Ireland.",
            )
        )

    # C2 = A1 x C1 (derived; worst-tier inheritance).
    for r in [r for r in records if r["indicator_id"] == "A1"]:
        year = r["year"]
        if year in ember["ci"]:
            records.append(
                make_record(
                    "C2",
                    round(estimate_scope2_emissions_mt(r["value"], ember["ci"][year]), 3),
                    "MtCO₂e/yr",
                    year,
                    "derived:IE_cso_x_ember Estimated emissions from "
                    "data-centre electricity use: metered use (CSO) multiplied "
                    "by same-year Ember production life-cycle intensity.",
                    2,
                    "ie_derived",
                    [
                        "derived_estimate",
                        "facility_level",
                        "attributional",
                        "annual_carbon_intensity",
                        "boundary_republic_only",
                    ],
                    "Metered use already includes cooling. The calculation uses the Ember production factor without a separate grid-loss adjustment.",
                )
            )

    pue = load_pue_central(DEFAULT_PUE_REGISTRY_CSV, REGION)
    if pue:
        central_note = (
            ""
            if pue["central_source_id"] == pue["source_id"]
            else f" The range comes from the cited study; the central {pue['value']} "
            "is not from it but from the RQ1 model baseline, and it falls "
            "inside the range."
        )
        records.append(
            make_record(
                "D2",
                pue["value"],
                "PUE band",
                int(pue["source_year"]),
                f"climate_zone_{pue['climate_zone']}:IE_pue_registry Typical "
                "energy efficiency (PUE) of a large modern data centre in "
                "Ireland's climate.",
                pue["tier"],
                pue["source_id"],
                [],
                f"Mild, damp climate (zone {pue['climate_zone']}). Range "
                f"{pue['band_low']} to {pue['band_high']}; any PUE used "
                f"elsewhere must stay inside it.{central_note}",
                unc_low=pue["band_low"],
                unc_high=pue["band_high"],
            )
        )
    else:
        records.append(
            make_record(
                "D2",
                "no_official_series",
                "PUE band",
                date.today().year,
                "climate_zone:IE_pue_registry",
                3,
                "ie_loader_coded_absence",
                [],
                "reason: the shared PUE registry has no central value for "
                f"{REGION}, and none is invented.",
            )
        )

    aq_path = DEFAULT_AQUEDUCT_BASELINE_CSV
    if aq_path.exists():
        aq = load_aqueduct(aq_path, AQUEDUCT_COUNTRY, AQUEDUCT_PROVINCE)
        if aq:
            records.append(
                make_record(
                    "D3a",
                    aq["bws_label"],
                    "Aqueduct stress class",
                    2023,
                    "aqueduct40_baseline_annual_bws:IE_dublin_province "
                    "Water-stress level for Dublin (WRI Aqueduct).",
                    3,
                    "wri_aqueduct40_baseline",
                    [],
                    "Shows how stressed local water sources are, not how much "
                    "water data centres use; that cannot be estimated without "
                    "facility water data.",
                )
            )
        else:
            gaps.append("D3a: no Dublin row in Aqueduct extract")
            records.append(
                make_record(
                    "D3a",
                    "no_official_series",
                    "Aqueduct stress class",
                    2023,
                    "aqueduct40_baseline_annual_bws:IE_dublin_province "
                    "Water-stress level for Dublin (WRI Aqueduct).",
                    3,
                    "ie_loader_coded_absence",
                    [],
                    "reason: the Aqueduct file has no Dublin row.",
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
                "aqueduct40_baseline_annual_bws:IE_dublin_province "
                "Water-stress level for Dublin (WRI Aqueduct).",
                3,
                "ie_loader_coded_absence",
                [],
                "reason: the shared Aqueduct file has not been downloaded yet.",
            )
        )

    sources = build_sources()
    validate_records(records, contract, collect_source_ids(sources_dir, sources))

    real_ids = {
        r["indicator_id"]
        for r in records
        if not (isinstance(r["value"], str) and r["value"] in contract.coded_absences)
        and basis_family(r["basis"]) != "context"
    }
    n_real = len(real_ids & set(contract.indicator_ids))
    gap_ids = sorted(set(contract.indicator_ids) - real_ids)
    banner = (
        f"{n_real}/{len(contract.indicator_ids)} indicators from real data; gaps: "
        + (", ".join(gap_ids) if gap_ids else "none")
        + (f" (details: {'; '.join(gaps)})" if gaps else "")
    )

    return RunResult(
        records=records,
        banner=banner,
        gaps=gaps,
        warnings=[],
        ember_path=ember_path,
        ember_vintage=ember["vintage_year"],
        sources=sources,
    )


def write_outputs(
    result: RunResult,
    out_dir: Path = DEFAULT_OUT_DIR,
    sources_csv: Path = DEFAULT_SOURCES_CSV,
) -> tuple[Path, Path]:
    notes = [
        "",
        "## Key inputs",
        "",
        f"- Ember file: `{result.ember_path.relative_to(REPO_ROOT) if result.ember_path.is_relative_to(REPO_ROOT) else result.ember_path}` (data through "
        f"{result.ember_vintage})",
    ]
    notes.extend(
        [
            "",
            "## Measurement bases",
            "",
            "Annual B1 uses EirGrid TER including self-consumption and losses. C1 is Ember production life-cycle CO₂e. C2 pairs same-year factors with CSO metered facility electricity. AIRAA Demand - IE!I251 also gives 16.16583696 TWh for combined loads in 2035, beyond the selected 2034 endpoint.",
        ]
    )
    return write_region_outputs(result, out_dir, sources_csv, REGION, "Ireland", notes)


def main() -> int:
    try:
        result = run_ireland()
    except LoaderAbort as exc:
        print(f"ABORT: {exc}")
        return 2
    records_path, summary_path = write_outputs(result)
    print(result.banner)
    for w in result.warnings:
        print(f"WARNING: {w}")
    print(f"records: {records_path}")
    print(f"summary: {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
