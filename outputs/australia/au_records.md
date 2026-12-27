# Australia NEM loader run summary

Run date: 2026-12-26T16:16:57

Region `AU` is the Australian **National Electricity Market** (NSW/ACT, VIC, QLD, SA, TAS), not the whole country. Western Australia (SWIS) and the Northern Territory are separate grids and are outside this boundary.

**11/11 indicators from real data; gaps: none - placeholder details: B1 placeholder: AU-NEM data-centre share of NEM coincident maximum demand: no row in au_nem_gated_values.csv**

| indicator | records | tiers |
|---|---|---|
| A1 | 1 | [2] |
| A2 | 1 | [3] |
| A3 | 12 | [2] |
| B1 | 3 | [2, 3] |
| B2 | 5 | [2] |
| B3 | 1 | [2] |
| C1 | 6 | [2] |
| C2 | 1 | [2] |
| D1 | 10 | [2] |
| D2 | 1 | [3] |
| D3a | 1 | [3] |

## Gaps

- B1 placeholder: AU-NEM data-centre share of NEM coincident maximum demand: no row in au_nem_gated_values.csv

## Current notes

- A1, A2, B1 (annual-energy), B2, A3, C1, C2 and D1 are populated from verified rows; D2 comes from the shared central PUE registry. B1 (peak) remains an unfilled placeholder.
- A2 is a two-state midpoint for NSW and Victoria. The paired assumptions give 1.284–1.462 GW. The 9 GW connection pipeline is a separate stage.
- A1 takes 98% of 3.9 TWh nationally, giving 3.822 TWh before rounding to 3.8. The rounding interval is conditional on the precision of the published inputs.
- C2 = A1 × C1 / 1000 is emitted on the FINANCIAL-YEAR basis: A1 is a financial year and the emitted C1 series is calendar years, so the intensity is recomputed over A1's own window (1 July 2024 - 30 June 2025) rather than pairing two different twelve-month periods. The two adjacent calendar years are 5.8 per cent apart, so the choice is material. C2 is reported to two significant figures because A1 is.

## Measurement bases

Annual B1 uses the reported NEM operational sent-out share. C1 is calendar-year sent-out combustion plus fugitive CO₂e. FY2025 C2 uses 591.0689 gCO₂e/kWh for July 2024–June 2025. FY2025 D1 and FY2026 projected B2 use June year ends.
