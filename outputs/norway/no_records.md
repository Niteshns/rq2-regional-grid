# Norway loader run summary

Run date: 2026-12-26T16:33:44

**11/11 indicators from real data; gaps: none**

| indicator | records | tiers |
|---|---|---|
| A1 | 7 | [1, 2] |
| A2 | 1 | [3] |
| A3 | 5 | [2] |
| B1 | 5 | [1, 2] |
| B2 | 4 | [1] |
| B3 | 1 | [2] |
| C1 | 4 | [2] |
| C2 | 4 | [2] |
| D1 | 9 | [2] |
| D2 | 1 | [3] |
| D3a | 1 | [3] |

## Pinned vintages

The loader checks the selected rows for these years.

| key | pinned |
|---|---|
| `elhub_series` | ['2022', '2023', '2024', '2025'] |
| `nve_series` | ['2022', '2023', '2024'] |
| `ember_series` | ['2022', '2023', '2024', '2025'] |
| `a3_horizons` | ['2023', '2030', '2035', '2040', '2050'] |
| `b3` | 2024 |
| `d1` | 2025 |
| `d3a` | 2023 |

## Gaps

- B1 system_peak: not computable. The denominator exists but is approximate ('ca. 25 000 MW', Statnett); the NUMERATOR does not exist at all. Elhub publishes hourly ENERGY by price area, not a DC coincident-peak POWER series

## Measurement bases

Annual B1 uses mainland Elhub demand over SSB net consumption. C1 is Ember production life-cycle CO₂e. C2 uses the same calendar year and mainland Elhub.
