#!/usr/bin/env python3
# A2 / AU: estimated NSW+VIC rating midpoint (GW).
# Writes outputs/australia/script_derivations/rated_capacity_floor.json and rated_capacity_sensitivity.csv.
# AEMO load factor (avg/peak demand; Oxford Economics Australia 2025, Fig. 43)
# is NOT the contract's CF (server/capacity utilisation, used only in the
# A2->TWh bridge). Both can be 0.70, so the guard below checks provenance, not
# values. The output is a capacity, never TWh.
import csv
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
CONTRACT = os.path.join(REPO, "docs", "INDICATOR_CONTRACT.md")
OUT = os.path.join(REPO, "outputs", "australia", "script_derivations")

# Every parameter carries value, unit and a non-empty source. No defaults.
SRC_OXFORD = (
    "Oxford Economics Australia, Data Centre Energy Demand - Final Report, "
    "July 2025, prepared for AEMO"
)
SRC_QED = "AEMO, Quarterly Energy Dynamics Q2 2026, July 2026, section 2.1"

PARAMETERS = {
    # Read from inputs/data/australia/raw/aemo/aemo_qed_report_2026_q2_2026-08-25.pdf, sec 2.1 p.9.
    # QLD, SA and TAS publish no DC demand, so NSW+VIC is the full published population.
    "nsw_average_demand_mw": dict(
        value=451.0,
        unit="MW",
        kind="MEASURED",
        source=f"{SRC_QED}, printed p.9 - New South Wales data centre demand, quarterly "
        "average Q2 2026",
        verified=True,
    ),
    "vic_average_demand_mw": dict(
        value=204.0,
        unit="MW",
        kind="MEASURED",
        source=f"{SRC_QED}, printed p.9 - Victoria data centre demand, quarterly average "
        "Q2 2026",
        verified=True,
    ),
    # AEMO load factors, via Oxford Fig. 43.
    "load_factor_hyperscaler": dict(
        value=0.75,
        unit="ratio (avg demand / peak demand)",
        kind="SOURCED-PARAM",
        source=f"{SRC_OXFORD}, Fig. 43 'Load factor by data centre type, FY22 to FY25', Source: AEMO",
        verified=True,
    ),
    "load_factor_colocator": dict(
        value=0.85,
        unit="ratio (avg demand / peak demand)",
        kind="SOURCED-PARAM",
        source=f"{SRC_OXFORD}, Fig. 43, Source: AEMO",
        verified=True,
    ),
    "load_factor_edge": dict(
        value=0.70,
        unit="ratio (avg demand / peak demand)",
        kind="SOURCED-PARAM",
        source=f"{SRC_OXFORD}, Fig. 43, Source: AEMO",
        verified=True,
    ),
    "load_factor_telecom": dict(
        value=0.85,
        unit="ratio (avg demand / peak demand)",
        kind="SOURCED-PARAM",
        source=f"{SRC_OXFORD}, Fig. 43, Source: AEMO",
        verified=True,
    ),
    "load_factor_edge_telco_combined": dict(
        value=0.80,
        unit="ratio (avg demand / peak demand)",
        kind="SOURCED-PARAM",
        source=f"{SRC_OXFORD}, Fig. 30, column 'Load factor (AEMO definition)', "
        "row 'Edge/Telco/Enterprise/Other'; Source: Oxford Economics Australia based on AEMO data",
        verified=True,
    ),
    # Oxford mature load realisation factors, Fig. 30.
    "mature_load_realisation_hyperscaler": dict(
        value=0.68,
        unit="ratio (peak demand / rated capacity at mature load)",
        kind="SOURCED-PARAM",
        source=f"{SRC_OXFORD}, Fig. 30 'Mature load realisation assumptions', row Hyperscaler; "
        "Source: Oxford Economics Australia based on AEMO data",
        verified=True,
    ),
    "mature_load_realisation_colocator": dict(
        value=0.55,
        unit="ratio (peak demand / rated capacity at mature load)",
        kind="SOURCED-PARAM",
        source=f"{SRC_OXFORD}, Fig. 30, row Co-locator",
        verified=True,
    ),
    "mature_load_realisation_edge_telco": dict(
        value=0.56,
        unit="ratio (peak demand / rated capacity at mature load)",
        kind="SOURCED-PARAM",
        source=f"{SRC_OXFORD}, Fig. 30, row Edge/Telco/Enterprise/Other",
        verified=True,
    ),
    "sydney_added_mw": dict(
        value=1820.0,
        unit="MW rated capacity added over 10 years",
        kind="SOURCED-PARAM",
        source=f"{SRC_OXFORD}, ch.2 printed p.8",
        verified=True,
    ),
    "melbourne_added_mw": dict(
        value=930.0,
        unit="MW rated capacity added over 10 years",
        kind="SOURCED-PARAM",
        source=f"{SRC_OXFORD}, ch.2 printed p.8",
        verified=True,
    ),
}

for parameter_name, parameter in PARAMETERS.items():
    assert (
        parameter.get("source") and parameter["source"].strip()
    ), f"parameter {parameter_name} has no source string"
    assert parameter.get("unit"), f"parameter {parameter_name} has no unit"

CF_CLAUSE_MARKERS = (
    "indicator_contract",
    "contract cf",
    "server/capacity utilisation",
    "server utilisation",
    "capacity utilisation",
    "derived_consumption_twh",
    "0.50-0.80",
    "0.50–0.80",
)
for parameter_name, parameter in PARAMETERS.items():
    low = parameter["source"].lower()
    for marker in CF_CLAUSE_MARKERS:
        assert marker not in low, (
            f"CF CONTAMINATION: parameter {parameter_name} cites the contract CF clause ({marker!r}). "
            "AEMO load factor and contract CF are different quantities; mixing them makes "
            "the result meaningless and breaches capacity-versus-consumption guard."
        )

contract_capacity_factor = None
if os.path.exists(CONTRACT):
    txt = open(CONTRACT, encoding="utf-8").read()
    m = re.search(r"contract default is\s*\*\*(\d\.\d+)\s*\(", txt)
    if m:
        contract_capacity_factor = float(m.group(1))
assert contract_capacity_factor == 0.70, "expected contract CF default 0.70 in the contract text"
assert (
    PARAMETERS["load_factor_edge"]["value"] == contract_capacity_factor
), "expected the 0.70 numeric collision to exist"
assert PARAMETERS["load_factor_edge"]["unit"] != "ratio (server/capacity utilisation)"
CAPACITY_FACTOR_EXCLUDED = True

OUTPUT_UNIT = "GW"
assert OUTPUT_UNIT in ("MW", "GW"), "A2 is a capacity"
assert OUTPUT_UNIT != "TWh", "capacity_not_consumption guard"

MW_PER_GW = 1000.0


def convert_mw_to_gw(power_mw):
    return power_mw / MW_PER_GW


total_average_demand_mw = (
    PARAMETERS["nsw_average_demand_mw"]["value"] + PARAMETERS["vic_average_demand_mw"]["value"]
)

# Oxford's three published (LF, MLR) pairs; Fig. 30 pairs them row-wise, not as
# independent axes.
OXFORD_PAIRS = [
    (
        "Hyperscaler",
        PARAMETERS["load_factor_hyperscaler"]["value"],
        PARAMETERS["mature_load_realisation_hyperscaler"]["value"],
    ),
    (
        "Co-locator",
        PARAMETERS["load_factor_colocator"]["value"],
        PARAMETERS["mature_load_realisation_colocator"]["value"],
    ),
    (
        "Edge/Telco/Enterprise/Other",
        PARAMETERS["load_factor_edge_telco_combined"]["value"],
        PARAMETERS["mature_load_realisation_edge_telco"]["value"],
    ),
]


def estimate_peak_demand_mw(average_demand_mw, load_factor):  # Oxford's method, Final Report p.48
    return average_demand_mw / load_factor


def estimate_rated_capacity_mw(peak_demand_mw, mature_load_realisation):
    return peak_demand_mw / mature_load_realisation


results = []
for name, load_factor, mature_load_realisation in OXFORD_PAIRS:
    peak_demand_mw = estimate_peak_demand_mw(total_average_demand_mw, load_factor)
    rated_capacity_mw = estimate_rated_capacity_mw(peak_demand_mw, mature_load_realisation)
    results.append(
        dict(
            data_centre_type=name,
            load_factor=load_factor,
            mature_load_realisation=mature_load_realisation,
            peak_demand_mw=peak_demand_mw,
            rated_capacity_mw=rated_capacity_mw,
            peak_demand_gw=convert_mw_to_gw(peak_demand_mw),
            rated_capacity_gw=convert_mw_to_gw(rated_capacity_mw),
        )
    )

rated_capacity_values_mw = [result["rated_capacity_mw"] for result in results]
rated_capacity_low_mw, rated_capacity_high_mw = (
    min(rated_capacity_values_mw),
    max(rated_capacity_values_mw),
)
rated_capacity_midpoint_mw = (rated_capacity_low_mw + rated_capacity_high_mw) / 2.0
peak_demand_values_mw = [result["peak_demand_mw"] for result in results]
peak_demand_low_mw, peak_demand_high_mw = min(peak_demand_values_mw), max(peak_demand_values_mw)
peak_demand_midpoint_mw = (peak_demand_low_mw + peak_demand_high_mw) / 2.0

# MLR central = midpoint of Oxford's published span (0.615).
mature_load_realisation_low, mature_load_realisation_high = (
    min(published_pair[2] for published_pair in OXFORD_PAIRS),
    max(published_pair[2] for published_pair in OXFORD_PAIRS),
)
mature_load_realisation_central = (mature_load_realisation_low + mature_load_realisation_high) / 2.0
assert abs(mature_load_realisation_central - 0.615) < 1e-12

# Unpaired band: reported, not emitted.
REQUESTED_LOAD_FACTORS = [0.70, 0.80, 0.85]
REQUESTED_MATURE_LOAD_REALISATIONS = [0.55, mature_load_realisation_central, 0.68]
requested_combinations = []
for load_factor in REQUESTED_LOAD_FACTORS:
    for mature_load_realisation in REQUESTED_MATURE_LOAD_REALISATIONS:
        peak_demand_mw = estimate_peak_demand_mw(total_average_demand_mw, load_factor)
        rated_capacity_mw = estimate_rated_capacity_mw(peak_demand_mw, mature_load_realisation)
        requested_combinations.append(
            (load_factor, mature_load_realisation, peak_demand_mw, rated_capacity_mw)
        )
requested_rated_capacities_mw = [result[3] for result in requested_combinations]
requested_capacity_low_mw, requested_capacity_high_mw = (
    min(requested_rated_capacities_mw),
    max(requested_rated_capacities_mw),
)
requested_capacity_central_mw = estimate_rated_capacity_mw(
    estimate_peak_demand_mw(total_average_demand_mw, 0.80), mature_load_realisation_central
)

LOAD_FACTOR_VALUES = [0.70, 0.75, 0.80, 0.85]
MATURE_LOAD_REALISATION_VALUES = [0.55, 0.56, mature_load_realisation_central, 0.68]
published = {
    (load_factor, mature_load_realisation)
    for _, load_factor, mature_load_realisation in OXFORD_PAIRS
}
grid_rows = []
for load_factor in LOAD_FACTOR_VALUES:
    for mature_load_realisation in MATURE_LOAD_REALISATION_VALUES:
        peak_demand_mw = estimate_peak_demand_mw(total_average_demand_mw, load_factor)
        rated_capacity_mw = estimate_rated_capacity_mw(peak_demand_mw, mature_load_realisation)
        grid_rows.append(
            dict(
                load_factor=load_factor,
                mature_load_realisation=mature_load_realisation,
                peak_demand_mw=round(peak_demand_mw, 2),
                peak_demand_gw=round(convert_mw_to_gw(peak_demand_mw), 5),
                rated_capacity_mw=round(rated_capacity_mw, 2),
                rated_capacity_gw=round(convert_mw_to_gw(rated_capacity_mw), 5),
                oxford_published_pair="YES"
                if (load_factor, mature_load_realisation) in published
                else "NO -- synthetic combination",
                in_operator_requested_band="YES"
                if (
                    load_factor in REQUESTED_LOAD_FACTORS
                    and mature_load_realisation in REQUESTED_MATURE_LOAD_REALISATIONS
                )
                else "NO",
            )
        )

published_capacity_addition_mw = (
    PARAMETERS["sydney_added_mw"]["value"] + PARAMETERS["melbourne_added_mw"]["value"]
)
published_capacity_mature_peak_demand_mw = (
    published_capacity_addition_mw * mature_load_realisation_central
)
implied_ramp_ratio = peak_demand_midpoint_mw / published_capacity_mature_peak_demand_mw

# Corroboration only, not an input. Oxford p.4: by FY40 co-locators 50%, hyperscalers 47%.
DATA_CENTRE_MIX_FY2040 = {
    "Co-locator": 0.50,
    "Hyperscaler": 0.47,
    "Edge/Telco/Enterprise/Other": 0.03,
}
mix_weighted_rated_capacity_mw = sum(
    (total_average_demand_mw * DATA_CENTRE_MIX_FY2040[data_centre_type])
    / load_factor
    / mature_load_realisation
    for data_centre_type, load_factor, mature_load_realisation in OXFORD_PAIRS
)

out = dict(
    total_average_demand_mw=total_average_demand_mw,
    total_average_demand_gw=convert_mw_to_gw(total_average_demand_mw),
    results=results,
    peak_demand_low_mw=peak_demand_low_mw,
    peak_demand_high_mw=peak_demand_high_mw,
    peak_demand_midpoint_mw=peak_demand_midpoint_mw,
    rated_capacity_low_mw=rated_capacity_low_mw,
    rated_capacity_high_mw=rated_capacity_high_mw,
    rated_capacity_midpoint_mw=rated_capacity_midpoint_mw,
    rated_capacity_low_gw=convert_mw_to_gw(rated_capacity_low_mw),
    rated_capacity_high_gw=convert_mw_to_gw(rated_capacity_high_mw),
    rated_capacity_midpoint_gw=convert_mw_to_gw(rated_capacity_midpoint_mw),
    mature_load_realisation_central=mature_load_realisation_central,
    requested_capacity_low_mw=requested_capacity_low_mw,
    requested_capacity_high_mw=requested_capacity_high_mw,
    requested_capacity_central_mw=requested_capacity_central_mw,
    published_capacity_addition_mw=published_capacity_addition_mw,
    published_capacity_mature_peak_demand_mw=published_capacity_mature_peak_demand_mw,
    implied_ramp_ratio=implied_ramp_ratio,
    mix_weighted_rated_capacity_mw=mix_weighted_rated_capacity_mw,
    contract_capacity_factor=contract_capacity_factor,
    grid_rows=grid_rows,
    capacity_factor_excluded=CAPACITY_FACTOR_EXCLUDED,
)

os.makedirs(OUT, exist_ok=True)
with open(
    os.path.join(OUT, "rated_capacity_sensitivity.csv"), "w", newline="", encoding="utf-8"
) as stream:
    writer = csv.DictWriter(stream, fieldnames=list(grid_rows[0].keys()))
    writer.writeheader()
    writer.writerows(grid_rows)

json.dump(out, open(os.path.join(OUT, "rated_capacity_floor.json"), "w"), indent=1)

if __name__ == "__main__":
    print(
        f"total measured average demand = {total_average_demand_mw:,.1f} MW = {convert_mw_to_gw(total_average_demand_mw):.3f} GW"
    )
    print(
        f"contract CF default read only for collision proof: {contract_capacity_factor} (NEVER used)\n"
    )
    print("Oxford-paired results:")
    for result in results:
        print(
            f"  {result['data_centre_type']:<30} LF={result['load_factor']:.2f}  MLR={result['mature_load_realisation']:.2f}  "
            f"peak={result['peak_demand_mw']:8,.2f} MW  rated={result['rated_capacity_mw']:9,.2f} MW = {result['rated_capacity_gw']:.4f} GW"
        )
    print(
        f"\npeak band  : {peak_demand_low_mw:,.2f} - {peak_demand_high_mw:,.2f} MW (mid {peak_demand_midpoint_mw:,.2f} MW)"
    )
    print(
        f"rated band : {rated_capacity_low_mw:,.2f} - {rated_capacity_high_mw:,.2f} MW (mid {rated_capacity_midpoint_mw:,.2f} MW)"
    )
    print(
        f"rated band : {convert_mw_to_gw(rated_capacity_low_mw):.4f} - {convert_mw_to_gw(rated_capacity_high_mw):.4f} GW "
        f"(mid {convert_mw_to_gw(rated_capacity_midpoint_mw):.4f} GW)"
    )
    print(
        f"\noperator-requested unpaired band: {requested_capacity_low_mw:,.2f} - {requested_capacity_high_mw:,.2f} MW "
        f"(central {requested_capacity_central_mw:,.2f} MW)"
    )
    print(f"FY40-mix cross-check rated      : {mix_weighted_rated_capacity_mw:,.2f} MW")
    print(
        f"\nanchor {published_capacity_addition_mw:,.0f} MW rated -> mature peak {published_capacity_mature_peak_demand_mw:,.2f} MW"
    )
    print(
        f"implied_ramp_ratio = {peak_demand_midpoint_mw:,.2f} / {published_capacity_mature_peak_demand_mw:,.2f} = {implied_ramp_ratio:.4f}"
    )
    print(f"\ngrid rows written: {len(grid_rows)}")
