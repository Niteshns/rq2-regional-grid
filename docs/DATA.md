# Data

## 1. Sources and licences

The source registers contain one row per source. Sources that serve several
regions, such as Ember and WRI Aqueduct, are in the Irish register. Calculated
and missing values also have an entry.

| Register | Rows |
|---|---:|
| `docs/sources/ie.csv` | 17 |
| `docs/sources/no.csv` | 12 |
| `docs/sources/au.csv` | 15 |
| `docs/sources/sg.csv` | 18 |

The registers contain 62 entries, of which 54 are external sources. We also
registered sources that we used only as context or refused. An entry therefore
does not mean that a record uses the source or that we may redistribute it.

Each register has these columns:

- `source_id`: identifier used by records and evidence notes.
- `region`: contract region code, or shared source scope.
- `indicator_ids`: indicators served by the source.
- `publisher`: institution or authors responsible for it.
- `url`: source location or publisher landing page.
- `access_date`: date on which we downloaded or read the source. If we did not
  record it, we use the timestamp of the file and say so in the notes.
- `reference_period`: period described by the data.
- `tier`: evidence tier, defined in section 2.
- `granularity`: spatial, temporal or documentary scope.
- `license`: recorded source licence or availability restriction.
- `notes`: what we use the source for, what to keep in mind and why we refused
  it, where that applies.

A licence entry of 'not stated in file' means that no licence statement was found in the file. 'Publicly available' means that the file can be downloaded without payment; it is not a licence to redistribute.

**Public copy.** We include the 77 files for which we identified redistribution permission. The [manifest](../inputs/data/shared/raw_input_manifest.csv) marks the other 34 files with `public_copy=no`. Its 117 entries refer to 111 distinct paths. Repeated paths have the same checksum and sharing status. Three omitted files lack URLs and three lack access dates.

**Licences that the files do not state.** The files of four publishers do not mention a licence. We looked up the terms on 13 November 2026.

| Publisher | Terms | How we read them |
|---|---|---|
| AEMO | "AEMO confirms its general permission for anyone to use AEMO Material for any purpose, but only with accurate and appropriate attribution of the relevant AEMO Material and AEMO as its author." Confidential documents and reports commissioned by another body are excluded. | The [permissions page](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions) blocks automated requests. We took the text from a quotation of 23 March 2025 and from search-engine extracts. |
| Energy Market Authority (EMA) | The datasets on its website fall under the [Singapore Open Data Licence version 1.0](https://data.gov.sg/open-data-licence). | We read the licence itself. We took EMA's [terms of use](https://www.ema.gov.sg/terms-of-use) from search-engine extracts. |
| Statistics Norway | [CC BY 4.0](https://www.ssb.no/en/diverse/lisens) | We read the page. |
| Lei and Masanet | The [GitHub repository](https://github.com/nuoaleon/Data-Center-Water-footprint) states no licence, so the dataset is not in the public copy. | We read the repository. |

**Attribution.** The redistributed files are the work of their publishers, named per file in the registers:

- The Australian Energy Market Operator (AEMO) authored the reports, workbooks and data files listed in the [Australian register](sources/au.csv). We include them under [AEMO's copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions).
- Contains information from [Singapore Energy Statistics 2025](https://www.ema.gov.sg/resources/singapore-energy-statistics) and the [grid emission factor dataset](https://data.gov.sg/datasets/d_3de362b580b2dd2fd50cc1006d4edd4f/view), accessed on 25 August 2026 from the Energy Market Authority and data.gov.sg, made available under the [Singapore Open Data Licence version 1.0](https://data.gov.sg/open-data-licence).
- The [Central Statistics Office of Ireland](https://www.cso.ie/en/aboutus/whoweare/copyrightpolicy/) (MEC02), [Statistics Norway](https://www.ssb.no/en/diverse/lisens) (08307), [Elhub](https://elhub.no/data-og-innsikt/datakatalog) and [Ember](https://ember-energy.org/creative-commons/) supply data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We use table extracts for Ireland and Norway, calculate price-area shares from Elhub consumption and select the Irish and Norwegian series from Ember's global release.
- Source: [WRI Aqueduct](https://www.wri.org/data/aqueduct-global-maps-40-data), accessed on 15 July 2026 (date based on the file timestamp), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We preserved three extracts from Aqueduct 4.0. The water-stress calculation uses the filtered baseline annual table. The other extracts cover monthly baseline and annual future conditions. The [source register](sources/ie.csv) records the geographic selection.

### Sources that are not open

These source_ids have `license` set to `proprietary survey report` in `docs/sources/ie.csv`:

- `uptime_gdcs_2025`
- `uptime_gdcs_2025_keynote`
- `uptime_gdcs_2025_regional_view`

They are D2 context anchors; no emitted D2 value cites them.

`inputs/data/shared/raw_input_manifest.csv` describes the preserved raw files.
It has these columns:

- `local_path`: current repository-relative path.
- `original_path`: path before local renaming.
- `original_filename`: original publisher or acquired filename.
- `source_id`: identifier linking the file to the source registers.
- `access_date`: date of the stored file. It can differ from the date in the
  register, for example when we read a page first and saved it later.
- `access_date_basis`: evidence or qualification supporting that date.
- `sha256`: SHA-256 digest of the exact retained contents.
- `public_copy`: `yes` for files included under the permissions above and `no` for files omitted from the public copy.
- `source_url`: the `url` of the source in the register. Some are landing pages; three files have none.

`src/scripts/checks/raw_manifest.py` checks every raw file against the manifest's
SHA-256 checksum and rejects missing, changed or unlisted raw files. It is the
first step of `src/scripts/run_all.py`. A file with `public_copy = no` may be
absent: the check then prints its `source_url` and does not fail. When such a
file is present, it is checked like every other file.

### Reproducing the calculations

| Source files available | What we verified | Test cases |
|---|---|---|
| 77 in the public copy | With the supplied calculation tables, the four loaders reproduce all 166 records. | 129 pass, two AIRAA checks skip |
| 79 including both workbooks below | All 23 steps run from an empty output folder. | 131 pass |
| 111 in the research archive | All 111 checksums match and the pipeline gives the same results. | 131 pass |

The [reproduction instructions](../README.md#reproducing-the-thesis-results) give the exact paths for the two workbooks. Step 3 reads Lei and Masanet's `UE.xlsx` to calculate the PUE ranges. Step 18 reads EirGrid and SONI's AIRAA workbook to extract Irish grid figures. Without AIRAA the workbook test still checks four Australian cells before it reports a skip.

With 79 and 111 files, all 18 output CSVs and the JSON file match byte for byte. Only the run dates in the four Markdown summaries change. The remaining 32 source files support review of original publications, transcriptions and rejected sources. A successful rebuild does not verify each manual transcription.

The registers state where a URL is missing or an access date comes from the file
timestamp. We did not guess either of them.

## 2. Evidence tiers and codes for missing evidence

The tiers follow the indicator contract, section 5.1:

- **Tier 1:** metered or measured by an official body.
- **Tier 2:** official estimate or register.
- **Tier 3:** derived, modelled or third-party evidence.

Derived shares can inherit measured parents. Norwegian Elhub and SSB inputs
support tier 1 annual shares, while the Ember factor and mix are tier 2.
A tier does not check arithmetic. A cross-regional claim inherits the weakest tier among its inputs.
A coded absence records missing evidence with a reason rather than leaving a blank:

- `no_official_series`: no official series is published for the quantity.
- `not_separately_measurable`: the quantity is bundled inside another and cannot be separated.
- `not_applicable`: the question does not arise for the region's boundary.

## 3. Evidence per indicator and region

### Markers

`[S:id]` names the row of the region's source register
(`docs/sources/<region_code>.csv`) that grounds a cell.

**EMITTED** in a cell means the value is live in `outputs/<region>/*_records.csv`
today. A cell can be grounded without being emitted (the source is registered but
the value was refused) and emitted as a coded absence (the *absence* is the value).

### Regions

**The active region set is four** (contract §4).

| Col | Region | Use |
|---|---|---|
| **IE** | Ireland | complete |
| **NO** | Norway | complete |
| **SG** | Singapore | documented gaps |
| **AU** | Australia: the **National Electricity Market** (NSW/ACT, VIC, QLD, SA, TAS), *not* the whole country. WA's SWIS and the NT are separate grids and outside the boundary | complete |

### Matrix

Tier and vintage as emitted.

| ID | IE | NO | AU (NEM) | SG |
|---|---|---|---|---|
| **A1** DC consumption | EMITTED 1.238 TWh (2015–24, 10 recs) T1 `[S:ie_cso_mec02]`: CSO MEC02, metered | EMITTED 0.829 TWh (2022–25, 7 recs) T1/2 `[S:no_elhub_dc_price_area]` | EMITTED **3.8 TWh** FY25 T2 `[S:au_nem_oxford_economics_dc_energy]`: calculated onto the NEM boundary, **2 s.f.**, conditional rounding interval [3.75375, 3.89075] | EMITTED 3.4 TWh (2020) and 6.5 TWh (2024) T2 `[S:sg_mddi_dc_electricity_2021]` `[S:sg_mddi_digital_infrastructure_2026]` |
| **A2** Capacity context | EMITTED 2.0 GW T2 `[S:ie_eirgrid_dc_constrained_2026_05]` | EMITTED 0.5 GW T3 `[S:no_soa_r33_2024]` | EMITTED **1.37 GW** T3 `[S:au_nem_aemo_qed_q2_2026_report]`: **NSW and Victoria midpoint estimate**, rated-capacity basis; never read as a NEM total, never summed with B3 | EMITTED 1.6 GW maximum IT load including provisional awards T2 `[S:sg_mddi_digital_infrastructure_2026]` |
| **A3** Growth projection | EMITTED 8.91 TWh (5 recs) T2 `[S:ie_eirgrid_airaa_2026_2035_workbook]` | EMITTED 2.0 TWh (5 recs) T2 `[S:no_nve_la25]` | EMITTED 12 recs T2: 3 ISP scenarios × 4 horizons to 2050 `[S:au_nem_aemo_isp_2026_iasr_workbook]`; underlying series is a **July-2025 OEA vintage** carried across three workbook editions | EMITTED 18 TWh (2030), 22 TWh (2035 reference, range 20–29) T3 `[S:sg_ace_data_centres_2026]` |
| **B1** DC load vs system | annual EMITTED **19.8 %** (2024; 2020–24) T2 `[S:ie_derived]`; proxy 33.201 % (2026 signed capacity ÷ 2024 winter peak) | annual EMITTED 0.666 % (2022), 2.4337 % (2025) T1; **peak = CODED ABSENCE** `not_separately_measurable`: no matching numerator found | annual EMITTED **2.2 %** FY25 and 0.9 % FY19 T2; **peak = CODED ABSENCE `no_official_series`**: blocked on *both* sides | annual EMITTED **7.0 %** T2; **peak = CODED ABSENCE** `no_official_series`: denominator validated twice, numerator absent |
| **B2** Spatial concentration | EMITTED **97.0 %** Dublin T2 `[S:ie_cru_2025236]` | EMITTED **45.85 %** (2022), **42.5487 %** NO3 (2025) T1 `[S:no_derived]` | EMITTED **70.56 %** NSW in FY2026 (5 regions) T2 `[S:au_nem_aemo_isp_2026_iasr_workbook]`: **forecast basis, not metered history** | **CODED ABSENCE** `not_applicable` T3: one operational zone, one price (USEP); the share is 100 % by construction. Excluded on this boundary |
| **B3** Queued/contracted | EMITTED 2.0 GW (2 recs) T2 `[S:ie_eirgrid_dc_constrained_2026_05]` | EMITTED **7.9 GW** T2 `[S:no_statnett_tariff_horing_2025]` | EMITTED **9.0 GW** T2 `[S:au_nem_aemo_qed_q2_2026_report]`: transcribed, AEMO's own combined total | EMITTED **0.2 GW** T2 `[S:sg_edb_imda_dc_cfa2_2026]`: stage = *provisionally allocated*, DC-CFA2 |
| **C1** Grid average CI | EMITTED 440.036 (2015, 11 recs) T2 `[S:ember_yearly_global]` | EMITTED 29.604 (2022, 4 recs) T2 `[S:ember_yearly_global]` | EMITTED 711.06 → 574.51 (2020–25, 6 recs) T2 `[S:au_nem_aemo_qed; au_nem_aemo_cdeii]`: **NOT Ember**; 2020 uses the QED quarterly route. sent-out combustion plus fugitive CO₂e | EMITTED 407.0 (2020–24, 5 recs) T2 `[S:sg_ema_ses_2025]`: EMA GEF, **NOT Ember**. Average CO₂ per net kWh |
| **C2** Average-factor attribution | EMITTED 0.545 MtCO₂e (2015, 10 recs) T2 `[S:ie_derived]` | EMITTED 0.024551 MtCO₂e (2022, 4 recs) T2 `[S:no_derived]` | EMITTED **2.2 MtCO₂e** on the **FINANCIAL-YEAR** basis T2: intensity recomputed over A1's own window (591.0689 gCO₂e/kWh) | EMITTED 1.3838 MtCO₂ (2020) and 2.613 MtCO₂ (2024) T2 `[S:sg_derived]` |
| **D1** Generation mix: **`conditional`; compared across IE and NO only** | EMITTED 9 fuels, 2025 T2 `[S:ember_yearly_global]` (Ember GLOBAL taxonomy) | EMITTED 9 fuels, 2025 T2 `[S:ember_yearly_global]`: same global release and fuel taxonomy as IE | EMITTED 10 fuels, FY2024-25 T2 `[S:au_nem_aemo_isp_2026_chart_data]`: **NOT Ember**, same boundary reason as C1 | EMITTED 5 fuels, 2024 T2 `[S:sg_ema_ses_2025]`: **94.0 % gas**. 'Others' = waste + biomass + **imports**, not a renewables bucket |
| **D2** PUE band | zone 4A, band 1.109–1.223, central **1.18** T3 `[S:lei_masanet_2022_dataset]` `[S:rq1_frozen_baseline_pue]`: central is RQ1 cohort-vintage, not a zone value | zones 6A/7/8 load-weighted, band 1.077–1.203, central 1.140 T3 | zones 3A/4C (Sydney vs Melbourne), band 1.086–1.251, central **1.179194** T3: DC-consumption-weighted mean of the two zone midpoints at B2's weights; the band spans both climates | zone 1A, band 1.169–1.342, central 1.255 T3: the panel's **highest** band; SG's cooling constraint surfaces as electricity, not water |
| **D3a** Water stress | `Low - Medium (10-20%)` T3 `[S:wri_aqueduct40_baseline]` | `Low (<10%)` T3 | `Low - Medium (10-20%)` T3 | `Low (<10%)` T3: one catchment (pfaf 444055, 4.278 %). Exposure framing understates SG, whose water is imported/desalinated/reclaimed |

**Provenance** is required on every record (contract §5.1). The register row
counts are listed in section 1. `src/scripts/checks/provenance.py` checks each
cited source for a URL and access date or a dated declaration explaining their absence.

### Row notes

**D3a: water.** Aqueduct measures local exposure. The evidence set does
not provide comparable measured data-centre water-consumption series across
these regions, so a facility water footprint is outside the panel's scope.

**A1: tier is heterogeneous by design.** IE metered (1), NO Elhub metered (1),
AU estimated using Oxford Economics (2), SG government estimates (2).
The provenance requirements (contract §5.1) exist to absorb exactly this asymmetry.

**C1 and C2.** IE and NO use Ember production life-cycle CO₂e (methodology p. 15).
AU uses sent-out combustion and fugitive CO₂e (CDEII procedures p. 6). SG uses
EMA net-generation CO₂. Facility TWh times the matched average g/kWh divided
by 1,000 gives Mt, with no second PUE adjustment. This is average attribution.
For 2020 the older EMA CSV gives 0.4080 kg CO₂/kWh. SES 2025 T2.4 gives
0.407 in both files. Both were accessed on 25 August 2026. Selecting the
same vintage as C1 changes SG C2 from 1.3872 to 1.3838 Mt CO₂.

**Coverage and selection.** Under v0.17 the seven required families have
28 populated region–indicator pairs. The four A2 quantities are excluded. B3 permits
dated stage context for IE, AU and SG. SG's 2025 call and 2026 provisional
allocation describe the same process. Only IE and NO share the nine Ember
D1 categories. Each total may deviate from 100% by at most the sum of half
the last reported unit per share. All original fuel shares remain available.

**Why SG and AU do not use Ember for C1.** Ember's global release does cover
Singapore, but EMA's grid emission factor is the regulator's own figure on a
stated plane. Australia's departure rests on boundary-matching guard: Ember is country-level
and AU is the NEM.

The regional notes below give the reasons for the missing values.

### Ireland

There are no coded absences. Annual B1 uses TER including losses and self-consumption.
The 2026 contract of 2 GW over the 2024 winter peak of 6,024 MW is a proxy
outside coincident peak comparisons. AIRAA also gives combined 2035 demand
of 16.16583696 TWh at Demand - IE!I251. The selected energy path ends in 2034.
CSO's judgment about which meters count as data centres travels with A1, B1
and C2; the repository does not independently identify those meters.

### Norway

B1 peak is `not_separately_measurable`. Elhub publishes daily energy by price
area, not a data-centre coincident-peak power series, so the numerator is absent.
The Statnett denominator is approximate: "ca. 25 000 MW".

### Australia (NEM)

B1 peak is a coded absence `no_official_series`. Its numerator can only be derived as a band
from OEA Fig. 43 load factors (70–85%). The ESOO gives non-additive regional
maxima, not a NEM coincident system maximum, so the denominator is missing.
A2 uses 655 MW in NSW and Victoria divided by three paired load and realisation
assumptions. The 1.37 GW midpoint of about 1.284–1.462 GW estimates a two-state
rating. The legacy filename conveys no minimum or contract. A1 uses 3.9 TWh
nationally × 98% = 3.822 TWh, reported as 3.8. The rounding interval assumes
rounding to the displayed precision. The reported 2.2% uses NEM operational
sent-out consumption. Do not recover a denominator from rounded inputs.
No held CDEII settlement file covers 2020; C1 uses QED quarterly evidence checked
against 2021–2024. A1 is calculated onto the NEM boundary at two significant
figures. A1 and B1 annual use the same Oxford Economics figures and do not
corroborate each other. C2 uses the July–June factor for FY2025.

### Singapore

The initial search closed on 6 September 2026. A Singapore update on 18 December
2026 added the October MDDI speech (paragraphs 28–29) and the November ASEAN
Centre for Energy report (page 35). The two publications are linked in the
register and transcribed in the regional table, outside the 111 preserved files.
EMA groups several sectors together. ACE gives a separate projection for data centres.
B2 is `not_applicable`: there is one operational zone and one price (USEP), so
its spatial share is 100% by construction.
B1 peak is `no_official_series`: no data-centre coincident-peak numerator is
available in the screened evidence. EMA system-peak denominators were cross-checked against the SES and
EDSO publications; the numerator cannot be inferred from annual energy by
inventing a load factor.

### Connection-policy evidence

These institutional decisions explain the setting for Family B. They remain
cited documentary evidence alongside the quantitative indicators.

| Region | Institution and document | Date | Operative text | What it means for new data-centre load |
|---|---|---|---|---|
| Ireland | CRU, *Large Energy Users Connection Policy*, decision CRU/2025236 (`ie_cru_2025236`); replaces the 2021 direction CRU/21/124 (`ie_cru_21_124`) | 12 Dec 2025 | A connection only with dispatchable on-site or nearby generation matching the import capacity, additional Irish renewables, and a locational constraint assessment | A conditional regime, after a de facto halt on new Dublin connections from 2021. Dublin remains constrained. |
| Norway | NVE, RAPPORTNR 17/2026, PDF p.31 (`no_nve_status_kraftsystem_2026`), reporting a Statnett measure | late April 2026 (no day given) | "midlertidig stopp i reservasjoner til framtidig stort industriforbruk nord for Svartisen" | A temporary halt on new grid reservations for all large industry north of Svartisen. Not data-centre-specific, and reported by NVE rather than announced by Statnett. |
| Australia (NEM) | AEMO, *2026 Integrated System Plan*, version 1.0, printed p.129 (`au_nem_aemo_isp_2026`) | released 25 Jun 2026 (cut-off 20 Apr 2026) | "AEMO's current focus is on efficient connections, demand forecasting, and system security." | No binding limit documented. The AEMC rule change is a draft, and AEMO's guidelines are interim and support proponents. |
| Singapore | EDB/IMDA, DC-CFA2 fact sheet, p.3 para 5 (`sg_edb_imda_dc_cfa2_2025`) | 1 Dec 2025 | "The DC-CFA is the primary mechanism for DC capacity allocation." | New capacity only through capped, competitive allocation rounds with efficiency and green-energy conditions (PUE of 1.25 or better, at least 50 % green energy). Data-centre-specific and nation-wide. |

Norway's Oslo area plan (`no_statnett_omradeplan_oslo_2024`) and national
data-centre strategy (`no_regjeringen_datasenterstrategi_2025`) provide
context. Singapore's generation-replanting determination
(`sg_ema_replanting_determination_2026`) concerns generation retirement and
supply planning; it does not establish a restriction on new connections.

## 4. Files

The tables below list repository-authored inputs and generated outputs.
Raw publisher files retain their original headers and bytes; their definitions
remain with the publisher. Paths are relative to the repository root.

### Regional input tables

For manual entries, `source_file` identifies the publication and `page_or_cell`
locates the observation. The researcher checks each transcription against the
source before marking it as verified. Derivation scripts record calculations
in `outputs/<region>/script_derivations/` or in the resulting record.

The two flags answer separate questions. `verified=YES` means the row has
been checked. `selected=YES` means that a loader, derivation or the grid
builder uses it. Keep alternatives and documented gaps at `selected=NO`.
For example, all three Irish peak figures for 2024 are verified. Only the
winter peak is selected.

| Field | How to use it |
|---|---|
| `role` | Leave blank for a single series. Where needed, identify the series, zone, scenario or use. Norway keeps both `metered` and `estimate` for A1. |
| `fuel` | Distinguish D1 rows by fuel, including fuels with the same share. |
| `grid_demand` and `grid_peak` roles | Supply the shared grid table from Ireland and Norway. |
| `national` role | Supply the Australia-wide input for the NEM calculation. |

For a different observation of the same quantity, switch the old selection
to `NO` and the reviewed replacement to `YES`. For an updated figure, edit
the CSV and check its source again. The loader requires one selected row per
required input and checks the year and unit. A new measurement basis may
also require a change to the calculation or its interpretation.

The loader reads the selected value directly. Run the tests after a change.
The workbook checks compare transcriptions with source cells and the regression
tests flag changes to emitted records. Check any differences against the source
before updating the reference results.

In Australia the national A1 row supplies `value` in TWh/yr and `nem_share_pct`
in percent. Multiplying the two and dividing by 100 gives NEM consumption
before rounding. The A2 row stores the paired capacity bounds in `unc_low`
and `unc_high`, both in GW. Norway uses `fuel` to distinguish the nine D1
generation shares, including coal and nuclear with equal zero shares.

| Path | Columns | Written or read by |
|---|---|---|
| `inputs/data/australia/au_nem_gated_values.csv` | `indicator_id`, `value`, `unit`, `year`, `selected`, `role`, `basis`, `source_file`, `page_or_cell`, `verified`, `extraction_method`, `nem_share_pct`, `unc_low`, `unc_high`, `fuel` | Written by hand; read by `src/data_loaders/regions/australia/loader.py`. Also read by the A1, A3 and C2 derivation scripts in `src/scripts/australia/`. |
| `inputs/data/ireland/ie_gated_values.csv` | `indicator_id`, `value`, `unit`, `year`, `selected`, `role`, `basis`, `source_file`, `page_or_cell`, `verified`, `extraction_method` | Written by hand; read by `src/data_loaders/regions/ireland/loader.py`. |
| `inputs/data/norway/no_gated_values.csv` | `indicator_id`, `value`, `unit`, `year`, `selected`, `role`, `basis`, `source_file`, `page_or_cell`, `verified`, `extraction_method`, `fuel` | Written by hand; read by `src/data_loaders/regions/norway/loader.py`. |
| `inputs/data/singapore/sg_gated_values.csv` | `indicator_id`, `value`, `unit`, `year`, `selected`, `role`, `basis`, `source_file`, `page_or_cell`, `verified`, `extraction_method`, `fuel` | Written by hand; read by `src/data_loaders/regions/singapore/loader.py`. |

### Shared input tables

| Path | Columns | Written or read by |
|---|---|---|
| `inputs/data/shared/grid_evidence.csv` | `series`, `years`, `source_id`, `document`, `locator`, `published_basis`, `area_label`, `adjacent_caveat`, `value`, `value_low`, `value_high`, `absence_reason`, `vintage` | Manual evidence and keys for `src/scripts/shared/grid_evidence.py`. Numeric table and workbook parents are resolved at build time. |
| `inputs/data/shared/pue_registry.csv` | `region`, `climate_zone`, `dc_case`, `pue_value`, `band_low`, `band_high`, `value_role`, `source_id`, `methodology`, `cooling_context`, `source_citation`, `source_year`, `tier`, `verified`, `verified_by`, `access_date`, `notes` | Written by hand; read by `src/data_loaders/readers/pue.py` and `src/scripts/checks/pue_registry.py`. |
| `inputs/data/shared/rejection_ledger.csv` | `region`, `indicator_id`, `source_ref`, `source_title`, `date_consulted`, `verdict`, `reason`, `recorded_in` | Written by hand; read by `src/scripts/checks/rejection_ledger.py`. |
| `inputs/data/shared/raw_input_manifest.csv` | `local_path`, `original_path`, `original_filename`, `source_id`, `access_date`, `access_date_basis`, `sha256`, `public_copy`, `source_url` | Written by hand; read by `src/scripts/checks/raw_manifest.py`. |

### Refused sources

`inputs/data/shared/rejection_ledger.csv` lists sources that we read and refused.
It shows that we looked for a value and why we did not use what we found.

| Column | Meaning |
|---|---|
| `region` | IE, NO, AU, SG or shared |
| `indicator_id` | The indicator for which we considered the source |
| `source_ref` | Short name of the document |
| `source_title` | Publisher, title, date and the table or paragraph |
| `date_consulted` | The day on which we read the document |
| `verdict` | Always `refused` |
| `reason` | Why the figure is not suitable |
| `recorded_in` | Where else in this repository the refusal is visible |

`src/scripts/checks/rejection_ledger.py` checks the columns and the required text. It
also checks that each combination of region, indicator and document occurs only once.

### Regional records

Every record has twelve columns. `indicator_id` identifies the contract quantity;
`region` is IE, NO, AU or SG; `value` is numeric, categorical or a coded absence;
`unit` is the contract unit; and `year` is the reference year.
`basis` states the quantity family, population and meaning; `tier` grades the
evidence; `source_id` resolves to a source register; `unc_low` and `unc_high` are
supported bounds, left empty when no bound is evidenced; `convention_flags`
records the accounting and boundary assertions; and `notes` carries qualifications.

| Path | Columns | Written or read by |
|---|---|---|
| `outputs/australia/au_records.csv` | `indicator_id`, `region`, `value`, `unit`, `year`, `basis`, `tier`, `source_id`, `unc_low`, `unc_high`, `convention_flags`, `notes` | Written by `src/data_loaders/regions/australia/loader.py`; read by record checks and RQ3. |
| `outputs/ireland/ie_records.csv` | `indicator_id`, `region`, `value`, `unit`, `year`, `basis`, `tier`, `source_id`, `unc_low`, `unc_high`, `convention_flags`, `notes` | Written by `src/data_loaders/regions/ireland/loader.py`; read by record checks and RQ3. |
| `outputs/norway/no_records.csv` | `indicator_id`, `region`, `value`, `unit`, `year`, `basis`, `tier`, `source_id`, `unc_low`, `unc_high`, `convention_flags`, `notes` | Written by `src/data_loaders/regions/norway/loader.py`; read by record checks and RQ3. |
| `outputs/singapore/sg_records.csv` | `indicator_id`, `region`, `value`, `unit`, `year`, `basis`, `tier`, `source_id`, `unc_low`, `unc_high`, `convention_flags`, `notes` | Written by `src/data_loaders/regions/singapore/loader.py`; read by record checks and RQ3. |

### Regional script derivations

| Path | Columns | Written or read by |
|---|---|---|
| `outputs/australia/script_derivations/carbon_intensity.csv` | `indicator_id`, `zone`, `year`, `value`, `unit`, `formula`, `inputs` | Written by `src/scripts/australia/carbon_intensity.py`. |
| `outputs/australia/script_derivations/carbon_intensity_2020.csv` | `indicator_id`, `zone`, `year`, `value`, `unit`, `formula`, `inputs`, `vintage_check` | Written by `src/scripts/australia/carbon_intensity_2020.py`. |
| `outputs/australia/script_derivations/data_centre_electricity_consumption.csv` | `indicator_id`, `value`, `unit`, `year`, `boundary`, `australia_electricity_consumption_twh`, `nem_share_pct`, `unrounded_electricity_consumption_twh`, `significant_figures`, `rounding_interval_low_twh`, `rounding_interval_high_twh`, `source_row_basis`, `source_row_page`, `formula`, `provenance` | Written by `src/scripts/australia/data_centre_electricity_consumption.py`. |
| `outputs/australia/script_derivations/generation_mix.csv` | `indicator_id`, `fuel`, `year`, `financial_year`, `value`, `unit`, `source_workbook`, `sheet`, `source_cell`, `source_year_cell`, `source_header_cell`, `source_row_sum_same_units`, `formula`, `provenance` | Written by `src/scripts/australia/generation_mix.py`. |
| `outputs/australia/script_derivations/growth_projection.csv` | `indicator_id`, `scenario`, `horizon_year`, `financial_year`, `value`, `unit`, `source_workbook`, `sheet`, `source_cells`, `aggregation_method`, `nem_boundary`, `provenance` | Written by `src/scripts/australia/growth_projection.py`. |
| `outputs/norway/script_derivations/derived_values.csv` | `indicator_id`, `zone`, `year`, `value`, `unit`, `formula`, `inputs` | Written by `src/scripts/norway/derived_values.py`. |
| `outputs/singapore/script_derivations/derived_values.csv` | `indicator_id`, `role`, `label`, `year`, `value`, `unit`, `cell`, `formula`, `inputs` | Written by `src/scripts/singapore/derived_values.py`. |
| `outputs/australia/script_derivations/rated_capacity_sensitivity.csv` | `load_factor`, `mature_load_realisation`, `peak_demand_mw`, `peak_demand_gw`, `rated_capacity_mw`, `rated_capacity_gw`, `oxford_published_pair`, `in_operator_requested_band` | Written by `src/scripts/australia/rated_capacity_floor.py`. |
| `outputs/australia/script_derivations/annual_step_change.csv` | `fy_end`, `sector_twh`, `system_twh`, `scenario`, `source_id`, `sector_cell`, `system_cell` | FY2026–35 NEM Step Change levels for evaluation only. Figures 7 and 6 are joined by July–June year ending. |
| `outputs/australia/script_derivations/scope2_emissions.csv` | `indicator_id`, `value`, `unit`, `year`, `basis_year_convention`, `window_start`, `window_end`, `dc_electricity_consumption_twh`, `grid_carbon_intensity_g_per_kwh`, `carbon_intensity_window_days`, `unrounded_scope2_emissions_mt`, `significant_figures`, `formula`, `provenance`, `factor_full_precision_g_per_kwh` | Written by `src/scripts/australia/scope2_emissions.py`. |
| `outputs/australia/script_derivations/spatial_concentration.csv` | `indicator_id`, `scenario`, `horizon_year`, `financial_year`, `nem_region`, `regional_electricity_consumption_twh`, `share_pct`, `nem_electricity_consumption_twh`, `is_top_zone`, `unit`, `source_workbook`, `sheet`, `source_cell`, `nem_total_cells`, `formula`, `provenance` | Written by `src/scripts/australia/spatial_concentration.py`. |
| `outputs/australia/script_derivations/rated_capacity_floor.json` | `capacity_factor_excluded`, `contract_capacity_factor`, `data_centre_type`, `grid_rows`, `implied_ramp_ratio`, `in_operator_requested_band`, `load_factor`, `mature_load_realisation`, `mature_load_realisation_central`, `mix_weighted_rated_capacity_mw`, `oxford_published_pair`, `peak_demand_gw`, `peak_demand_high_mw`, `peak_demand_low_mw`, `peak_demand_midpoint_mw`, `peak_demand_mw`, `published_capacity_addition_mw`, `published_capacity_mature_peak_demand_mw`, `rated_capacity_gw`, `rated_capacity_high_gw`, `rated_capacity_high_mw`, `rated_capacity_low_gw`, `rated_capacity_low_mw`, `rated_capacity_midpoint_gw`, `rated_capacity_midpoint_mw`, `rated_capacity_mw`, `requested_capacity_central_mw`, `requested_capacity_high_mw`, `requested_capacity_low_mw`, `results`, `total_average_demand_gw`, `total_average_demand_mw` | Written by `src/scripts/australia/rated_capacity_floor.py`. |

### Shared outputs

| Path | Columns | Written or read by |
|---|---|---|
| `outputs/shared/comparability_map.csv` | `indicator_id`, `comparability_class`, `comparison_basis`, `companion_bases`, `precondition`, `notes`, `contract_version`, `rule_IE`, `rule_NO`, `rule_AU`, `rule_SG` | Written by `src/scripts/shared/comparability_map.py`; read by comparison tests and RQ3. |
| `outputs/shared/script_derivations/pue_zone_bands.csv` | `climate_zone`, `dc_case`, `cooling_configuration`, `pue_5th`, `pue_95th`, `pue_midpoint` | Written by `src/scripts/shared/pue_zone_bands.py`. |
| `outputs/shared/published_grid_figures.csv` | `region`, `figure_id`, `role`, `figure_kind`, `quantity_kind`, `value`, `value_low`, `value_high`, `unit`, `year`, `year_to`, `boundary`, `area_label`, `adjacent_caveat`, `comparison_basis`, `published_basis`, `tier`, `source_id`, `document`, `page`, `vintage`, `verified`, `verification_note`, `absence_reason`, `notes` | All 54 rows written by `src/scripts/australia/published_grid_figures.py`; also read by `src/scripts/checks/rejection_ledger.py` and RQ3. |

