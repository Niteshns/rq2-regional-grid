"""Norway loader for the RQ2 indicator contract.

The regional table distinguishes two A1 series, NVE's official
estimate and Elhub's metered series (they differ, see NVE footnote 17); both
are emitted, never averaged.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial
from pathlib import Path

from data_loaders.core import common
from data_loaders.core.common import (
    Contract,
    LoaderAbort,
    parse_contract,
    parse_numeric_value,
    validate_records,
)
from data_loaders.core.reporting import RunResult as RegionalResult
from data_loaders.core.reporting import write_region_outputs
from data_loaders.core.selection import RegionalTable
from data_loaders.core.sources import collect_source_ids, load_source_rows
from data_loaders.readers.pue import DEFAULT_PUE_REGISTRY_CSV, load_pue_central

REPO_ROOT = common.REPO_ROOT
DEFAULT_EVIDENCE_DIR = REPO_ROOT / "inputs/data/norway"
DEFAULT_CONTRACT_PATH = common.DEFAULT_CONTRACT_PATH
DEFAULT_SOURCES_DIR = REPO_ROOT / "docs/sources"
DEFAULT_SOURCES_CSV = DEFAULT_SOURCES_DIR / "no.csv"
DEFAULT_OUT_DIR = REPO_ROOT / "outputs/norway"

REGION = "NO"
GATED_NAME = "no_gated_values.csv"

make_record = partial(common.make_record, REGION)

# Coverage required for each series.
PINNED_YEARS = {
    "elhub_series": ["2022", "2023", "2024", "2025"],  # complete Elhub years
    "nve_series": ["2022", "2023", "2024"],  # NVE Tabell 3-1 full years
    "ember_series": ["2022", "2023", "2024", "2025"],  # Ember NO coverage
    "a3_horizons": ["2023", "2030", "2035", "2040", "2050"],  # LA25 columns
    "b3": "2024",  # Statnett status per 31.12.2024
    "d1": "2025",  # latest Ember year
    "d3a": "2023",  # Aqueduct 4.0 baseline release
}
ZONES = ["NO1", "NO2", "NO3", "NO4", "NO5"]

SRC_ELHUB = "no_elhub_dc_price_area"
SRC_NVE = "no_nve_energibruk_2025"
SRC_LA25 = "no_nve_la25"
SRC_STATNETT_TARIFF = "no_statnett_tariff_horing_2025"
SRC_EMBER = "ember_yearly_global"
SRC_AQUEDUCT = "wri_aqueduct40_baseline"
SRC_DERIVED = "no_derived"
SRC_ABSENCE = "no_loader_coded_absence"


@dataclass
class RunResult(RegionalResult):
    pinned_years: dict


def run_norway(
    evidence_dir: Path = DEFAULT_EVIDENCE_DIR,
    contract_path: Path = DEFAULT_CONTRACT_PATH,
    gated_csv: Path | None = None,
    sources_dir: Path = DEFAULT_SOURCES_DIR,
) -> RunResult:
    contract: Contract = parse_contract(contract_path)
    if REGION not in contract.region_enum:
        raise LoaderAbort(f"region {REGION} not in contract enum")

    evidence_dir = Path(evidence_dir)
    gated_csv = Path(gated_csv) if gated_csv is not None else evidence_dir / GATED_NAME
    table = RegionalTable(gated_csv)
    records: list[dict] = []
    gaps: list[str] = []
    Y = PINNED_YEARS

    # A1: two series, both emitted, neither preferred. Elhub metered (tier 1).
    for year in Y["elhub_series"]:
        row = table.take("A1", year, "TWh/yr", "metered")
        records.append(
            make_record(
                "A1",
                parse_numeric_value(row),
                "TWh/yr",
                int(year),
                "annual_energy:NO_mainland_metered Data-centre electricity use "
                "in Norway, measured by grid meters (Elhub), all five price "
                "areas.",
                1,
                SRC_ELHUB,
                ["facility_level"],
                "Measured, not estimated. NVE publishes a separate official "
                "estimate that differs because it covers a different set of "
                "sites; the two are kept apart and never averaged.",
            )
        )
    # NVE official estimate (tier 2).
    for year in Y["nve_series"]:
        row = table.take("A1", year, "TWh/yr", "estimate")
        records.append(
            make_record(
                "A1",
                parse_numeric_value(row),
                "TWh/yr",
                int(year),
                "annual_energy:NO_official_estimate NVE's official estimate of "
                "data-centre electricity use in Norway, full year.",
                2,
                SRC_NVE,
                ["facility_level"],
                "Built from the same meter data as the Elhub series but over a "
                "different set of sites, so it is not separate evidence and is "
                "never averaged with it.",
            )
        )

    a2_row = table.take("A2", 2024, "GW", optional=True)
    if a2_row:
        records.append(
            make_record(
                "A2",
                parse_numeric_value(a2_row),
                "GW",
                2024,
                "industry_member_capacity:NO_ndi_members Installed electrical "
                "capacity of data centres reported by members of Norway's "
                "data-centre industry association (NDI).",
                3,
                "no_soa_r33_2024",
                ["capacity_not_consumption", "derived_estimate"],
                "A minimum, not a total: only association members are counted, "
                "and Microsoft Azure and AWS do not disclose their capacity. "
                "Capacity, not electricity use.",
            )
        )
    else:
        gaps.append(
            "A2: the only figure is R33's 'rundt 500 MW'. This is hedged, so it "
            "cannot be a point value in GW; no official register publishes "
            "Norwegian installed DC capacity (Nkom collects subscribed "
            "effekt but does not publish it)"
        )
        records.append(
            make_record(
                "A2",
                "no_official_series",
                "GW",
                2024,
                "capacity_not_consumption:NO_no_register",
                3,
                SRC_ABSENCE,
                ["capacity_not_consumption"],
                "reason: no official register publishes Norway's installed "
                "data-centre capacity. An approximate industry figure (about "
                "500 MW) exists but is not exact enough to use, and queued grid "
                "capacity (B3) is not a substitute.",
            )
        )

    for year in Y["a3_horizons"]:
        is_base = year == Y["a3_horizons"][0]
        row = table.take("A3", year, "TWh")
        records.append(
            make_record(
                "A3",
                parse_numeric_value(row),
                "TWh",
                int(year),
                (
                    "projection_base:NO_la25_basis NVE long-term forecast (LA25) "
                    "of Norway's data-centre electricity use, starting year."
                    if is_base
                    else "projection_point:NO_la25_basis NVE long-term forecast "
                    "(LA25, base case) of Norway's data-centre electricity use."
                ),
                2,
                SRC_LA25,
                ["derived_estimate"],
                "One point on NVE's forecast path, not a range. A higher "
                "estimate implied by the grid connection queue is not used, "
                "because its inputs are approximate.",
            )
        )

    for year in Y["elhub_series"]:
        row = table.take("B1", year, "%")
        records.append(
            make_record(
                "B1",
                parse_numeric_value(row),
                "%",
                int(year),
                "annual_energy:NO_mainland_metered Data centres' share of "
                "Norway's national net electricity consumption.",
                1,
                SRC_DERIVED,
                ["facility_level", "derived_estimate"],
                "A share of annual electricity use, not of peak demand, so do "
                "not compare it with another region's peak-demand share.",
            )
        )
    gaps.append(
        "B1 system_peak: not computable. The denominator exists but is "
        "approximate ('ca. 25 000 MW', Statnett); the NUMERATOR does not "
        "exist at all. Elhub publishes hourly ENERGY by price area, not a "
        "DC coincident-peak POWER series"
    )
    records.append(
        make_record(
            "B1",
            "not_separately_measurable",
            "%",
            int(Y["b3"]),
            "system_peak:NO_statnett_system",
            2,
            SRC_ABSENCE,
            ["capacity_not_consumption"],
            "reason: no source publishes data centres' electricity demand at "
            "the moment of Norway's system peak, and deriving it from hourly "
            "energy data would be an assumption. Use the annual-energy share "
            "instead.",
        )
    )

    for year in Y["elhub_series"]:
        zone_rows: list[tuple[str, float]] = []
        for zone in ZONES:
            row = table.take("B2", year, "% in top zone", zone)
            zone_rows.append((zone, parse_numeric_value(row)))
        top_zone, top_share = max(zone_rows, key=lambda kv: kv[1])
        records.append(
            make_record(
                "B2",
                top_share,
                "%",
                int(year),
                f"spatial_share:NO_price_area Share of Norway's metered "
                f"data-centre electricity use in the price area with the "
                f"most, {top_zone}.",
                1,
                SRC_DERIVED,
                ["facility_level", "derived_estimate"],
                "Shares of the five price areas this year: "
                + ", ".join(f"{z} {v:.2f}%" for z, v in zone_rows)
                + ". Price areas are grid zones, not administrative regions.",
            )
        )

    b3_row = table.take("B3", Y["b3"], "GW")
    records.append(
        make_record(
            "B3",
            parse_numeric_value(b3_row),
            "GW",
            int(Y["b3"]),
            "reserved_capacity:NO_statnett_transmission Capacity reserved for "
            "new users on Norway's transmission grid, end of 2024.",
            2,
            SRC_STATNETT_TARIFF,
            ["capacity_not_consumption", "documentary"],
            "Reserved is not built. Covers all new large users, not only data "
            "centres. Approximate data-centre-only and queue figures exist but "
            "are not used.",
        )
    )

    for year in Y["ember_series"]:
        row = table.take("C1", year, "gCO₂e/kWh")
        records.append(
            make_record(
                "C1",
                parse_numeric_value(row),
                "gCO₂e/kWh",
                int(year),
                "annual_carbon_intensity:NO_ember_production Average carbon intensity of "
                "electricity generated in Norway (Ember production life-cycle CO₂e).",
                2,
                SRC_EMBER,
                ["attributional", "annual_carbon_intensity"],
                "Based on where electricity is generated; imports and exports "
                "are not traced. Not calculated from the generation mix.",
            )
        )

    for year in Y["elhub_series"]:
        row = table.take("C2", year, "MtCO₂e/yr")
        records.append(
            make_record(
                "C2",
                parse_numeric_value(row),
                "MtCO₂e/yr",
                int(year),
                "derived:NO_elhub_x_ember Estimated emissions from data-centre "
                "electricity use: metered use (Elhub) multiplied by grid carbon "
                "intensity (Ember production life-cycle CO₂e), same year.",
                2,
                SRC_DERIVED,
                [
                    "facility_level",
                    "attributional",
                    "annual_carbon_intensity",
                    "derived_estimate",
                ],
                "Uses the metered Elhub series, not the NVE estimate. Metered "
                "use already includes cooling. The calculation uses the Ember production factor without a separate grid-loss adjustment.",
            )
        )

    for fuel in (
        "Bioenergy",
        "Coal",
        "Gas",
        "Hydro",
        "Nuclear",
        "Other fossil",
        "Other renewables",
        "Solar",
        "Wind",
    ):
        row = table.take("D1", Y["d1"], "% shares", fuel)
        records.append(
            make_record(
                "D1",
                parse_numeric_value(row),
                "%",
                int(Y["d1"]),
                f"annual_generation_share:NO_ember_production fuel={row['fuel']}; "
                "share of Norway's electricity generation by source (Ember).",
                2,
                SRC_EMBER,
                ["attributional"],
                "Share of electricity generated, not of power-plant capacity.",
            )
        )

    pue = load_pue_central(DEFAULT_PUE_REGISTRY_CSV, REGION)
    if pue:
        records.append(
            make_record(
                "D2",
                pue["value"],
                "PUE band",
                int(pue["source_year"]),
                f"climate_zone_{pue['climate_zone']}:NO_load_weighted Typical "
                "energy efficiency (PUE) of a large modern data centre in "
                "Norway's climate.",
                pue["tier"],
                pue["source_id"],
                [],
                "Cold climate allows free cooling almost all year, so efficiency "
                "is among the best in the panel. Climate zones follow where data "
                "centres use power (mostly NO3 and NO4), not the capital. Range "
                f"{pue['band_low']} to {pue['band_high']}; any PUE used elsewhere "
                "must stay inside it.",
                unc_low=pue["band_low"],
                unc_high=pue["band_high"],
            )
        )
    else:
        gaps.append("D2: the central PUE registry carries no central row for NO")
        records.append(
            make_record(
                "D2",
                "no_official_series",
                "PUE band",
                int(Y["d3a"]),
                "climate_zone_cold:NO_load_weighted",
                3,
                SRC_ABSENCE,
                [],
                "reason: the shared PUE registry has no central value for Norway, "
                "and none is invented.",
            )
        )

    d3a_row = table.take("D3a", Y["d3a"], "Aqueduct stress class")
    records.append(
        make_record(
            "D3a",
            d3a_row["value"],
            "Aqueduct stress class",
            int(Y["d3a"]),
            "aqueduct40_baseline_annual_bws:NO_province Most common "
            "water-stress level across Norway's provinces (WRI Aqueduct).",
            3,
            SRC_AQUEDUCT,
            [],
            "Shows how stressed local water sources are, not how much water "
            "data centres use; no data-centre water use is estimated.",
        )
    )

    table.check_used(other_roles=("grid_demand",))
    sources = load_source_rows(DEFAULT_SOURCES_CSV)
    validate_records(records, contract, collect_source_ids(sources_dir, sources))

    real_ids = {
        r["indicator_id"]
        for r in records
        if not (isinstance(r["value"], str) and r["value"] in contract.coded_absences)
    }
    n_real = len(real_ids & set(contract.indicator_ids))
    gap_ids = sorted(set(contract.indicator_ids) - real_ids)
    banner = f"{n_real}/{len(contract.indicator_ids)} indicators from real data; gaps: " + (
        ", ".join(gap_ids) if gap_ids else "none"
    )

    return RunResult(
        records=records,
        banner=banner,
        gaps=gaps,
        warnings=[],
        sources=sources,
        pinned_years=PINNED_YEARS,
    )


def write_outputs(
    result: RunResult,
    out_dir: Path = DEFAULT_OUT_DIR,
    sources_csv: Path = DEFAULT_SOURCES_CSV,
) -> tuple[Path, Path]:
    notes = [
        "",
        "## Measurement bases",
        "",
        "Annual B1 uses mainland Elhub demand over SSB net consumption. C1 is Ember production life-cycle CO₂e. C2 uses the same calendar year and mainland Elhub.",
    ]
    return write_region_outputs(
        result, out_dir, sources_csv, REGION, "Norway", notes, pinned_years=result.pinned_years
    )


def main() -> int:
    try:
        result = run_norway()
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
