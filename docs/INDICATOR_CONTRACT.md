# RQ2 indicator contract — v0.17

This is the current RQ2 design artifact: the 11 indicators, their units,
comparability rules, active region set, record schema with the provenance
requirements every record carries, and convention guards.
Each region is a loader that populates this contract; comparison logic reads
one schema.

The [data-gathering procedure in README.md](../README.md#the-five-rules-of-the-data-gathering-procedure) applies this contract through
five rules: keep the evidence, explain each value, check the inputs, preserve
meaning, and make changes visible.

---

## 1. Research question

*How can regional electricity-system and sustainability data from different sources be collected in a traceable way and compared across regions?*

**Traceability.** Each record identifies its source, measurement basis and
evidence tier (§5). The four source registers contain 62 entries, including
54 external sources. The regional records cite 30 entries directly, including
24 external sources. The registers also cover sources considered for context,
such as the three Uptime survey publications.

**Comparability.** A common indicator name can cover different measurements.
The rules in §2a specify which records can be compared and the conditions
for doing so. Section 6 explains how the pipeline distinguishes, for example,
electrical capacity in GW from annual electricity use in TWh.

**Access.** Free access to a publication does not establish permission to
redistribute it. The [data notes](DATA.md#1-sources-and-licences) identify the
77 files included in the repository and explain how to reproduce the
calculations with two additional workbooks.

## 2. Core indicator set (11)

| ID | Indicator | Unit | Family |
|---|---|---|---|
| A1 | Data-centre electricity consumption (facility-level) | TWh/yr | A: Demand / footprint |
| A2 | Operational DC capacity | GW | A |
| A3 | Growth projection | TWh or GW + horizon year, as band | A |
| B1 | DC load/capacity relative to system demand or peak | % (basis stated) | B: Grid and system-stress indicators |
| B2 | Spatial concentration / main grid region | % in top zone | B |
| B3 | Queued / contracted / requested grid capacity | GW | B |
| C1 | Grid average carbon intensity | gCO₂e/kWh or gCO₂/kWh | C: Carbon |
| C2 | Attributed DC emissions | MtCO₂e/yr or MtCO₂/yr | C |
| D1 | Electricity generation mix | % shares | D: Sustainability |
| D2 | Climate/cooling risk | zone/CDD → PUE band | D |
| D3a | Water-stress / cooling-water relevance | Aqueduct stress class | D |

B1's annual-energy basis carries the data-centre share of system demand.
Provenance is required on every record (§5.1). Connection-policy evidence is
described in [docs/DATA.md, section 3](DATA.md#connection-policy-evidence). Water coverage is
limited to the Aqueduct exposure indicator D3a; a facility water-footprint
model is outside this study's scope.

## 2a. Comparability classification

This section fixes which emitted rows may be placed side by side. It assigns
each indicator a comparability class and, where a cross-region row is allowed,
the one `basis` family that qualifies for that comparison.

### 2a.1 What a comparison basis is

Every emitted `basis` reads `basis_type:REGION_label <descriptive prose>`.
**Only the `basis_type` (everything left of the first colon) is ever
compared.** That is the machine half, and it is what the table below
mandates. The parser is `src/data_loaders/core/common.py::basis_family()`, and it
is the only one: a substring test, a `startswith`, or a match on the full
verbose string is what makes a reworded basis fail silently.

The right-hand `REGION_label` is **not** a boundary field and must not be
read as one. Across the panel it variously names a source, a method, a
resolution, a model, a population or a network level. Boundary is carried by
the `boundary_*` convention flags (§5). The label disambiguates two
rows of one family (Australia's three ISP scenarios, Norway's two A1
populations) and carries nothing else.

A region may emit further rows on other bases. **Only the mandated one
enters the cross-region comparison.**

### 2a.2 The classification

| ID | Class | `comparison_basis` (mandated family) | Precondition, where conditional |
|---|---|---|---|
| A1 | `universal` | `annual_energy` | n/a |
| A2 | `conditional` | `operational_capacity` | An official register publishes **operational** data-centre capacity — installed and in service, as distinct from contracted, rated or reserved. |
| A3 | `universal` | `projection_point` | n/a |
| B1 | `universal` | `annual_energy` | n/a |
| B2 | `regional` | n/a | n/a |
| B3 | `conditional` | `queued_contracted_requested_capacity` | The system operator or allocating authority publishes a data-centre-specific figure at a **named pipeline stage** (enquiry, application, offered, contracted, under construction). |
| C1 | `universal` | `annual_carbon_intensity` | n/a |
| C2 | `universal` | `derived` | n/a |
| D1 | `conditional` | `annual_generation_share` | The region's generation mix is published on a fuel taxonomy that maps **without loss** onto the panel's common coarse set — Coal / Gas / Other fossil / Nuclear / Hydro / Wind / Solar / Bioenergy / Other renewables. Shares being shares is not sufficient: the categories they are shares *of* must line up. |
| D2 | `universal` | `climate_zone*` | n/a |
| D3a | `universal` | `aqueduct40_baseline_annual_bws` | n/a |

**Conditional subsets, named wherever the indicator appears.** A conditional
indicator is compared only across the regions meeting its precondition, and
that subset is printed on the table:

| ID | IE | NO | AU | SG |
|---|---|---|---|---|
| A2 | exclude: signed capacity | exclude: member register | exclude: estimated two-state rating | exclude: maximum IT load including allocations |
| B3 | allow | exclude: all-user transmission reservation | allow | allow |
| D1 | allow | allow | exclude: AEMO categories lack a verified mapping to the common set | exclude: 2.7% Others cannot be allocated across the common fuels |

Permission allows dated context with the stage named for B3. A3 years and scenarios may differ.
No permission authorises ranking, addition, imputation or changing values. Keep all original fuels.
The AU legacy key denotes an estimated NSW and Victoria rating midpoint (1.37 GW from
three paired assumptions). It guarantees no minimum and measures no contract.

A2's retained regional quantities use separate basis families:
`contracted_capacity` (IE), `industry_member_capacity` (NO),
`rated_capacity_floor` (AU) and `maximum_it_capacity` (SG).
They populate the evidence panel without satisfying the `operational_capacity`
comparison precondition. These labels preserve the quantity each source supports;
none creates a new observation or changes its value.

### 2a.3 D2's stem rule, the one exception

D2's family carries the climate zone (`climate_zone_4A`, `climate_zone_1A`,
`climate_zone_6A_7_8`, `climate_zone_3A_4C`), so it can never be uniform
across regions, and making it uniform would delete the zone assignment §3
requires each region to state. **D2 is therefore mandated on the stem
`climate_zone*`: a record matches if its family begins `climate_zone`.**

D2's comparable quantity is the **band with its central**, not the central
alone. Every region emits a numeric central with `unc_low`/`unc_high` from
`inputs/data/shared/pue_registry.csv`, and the core row carries all
three. Two regions carry a *spanning* central across candidate zones
(NO 6A/7/8, AU 3A/4C) because the zone follows the load; the spread between
candidate-zone midpoints is recorded in the registry and is part of the
comparison, not a defect in it.

### 2a.4 Two facts a core row must carry

Both are stated here rather than left to the chapter, because a reader who
does not have them will misread the table.

**(a) B1's annual-energy denominator differs across the panel.** B1 divides
data-centre annual consumption by an annual system total, and each region's
total is a different quantity: Ireland's is EirGrid's Total Electricity
Requirement, which includes self-consumption and losses; Norway's is
Statistics Norway's net consumption; Australia's is the NEM's operational
sent-out consumption; Singapore's is the national consumption behind the
government's published share. These differ by several percent and are not
interchangeable. The denominator is therefore a **required named field** on
every core row for B1; a core table that prints the value without naming its
denominator is invalid.

**(b) Every C1 and C2 comparison must name the measurement basis, gas and period.**
IE and NO use Ember production life-cycle CO₂e (methodology p. 15).
AU uses AEMO sent-out combustion plus fugitive CO₂e (CDEII procedures p. 6).
AU C1 uses calendar years. C2 pairs July 2024–June 2025 facility use with the matching fiscal factor.
SG uses EMA SES 2025 net-generation CO₂, with matched calendar years (2020 and 2024) for both C2 parents.

### 2a.5 The declared-exception protocol

A region that cannot emit a `universal` indicator on its mandated basis
**does not cause the schema to bend**. It does two things, both of them:

1. emits a **coded absence** (§5: `not_separately_measurable`,
   `no_official_series`, `not_applicable`) with its reason, on the mandated
   family, so the absence is legible to the same matcher as a value; and
2. carries an entry in **`docs/COMPARABILITY_EXCEPTIONS.md`** giving the
   region, the indicator, the reason, and whether the absence is
   **permanent** or **pending**.

**An undeclared absence fails the build** (`tests/test_comparability_gate.py`).
A blank cell and a substituted value are both defects; a declared coded
absence is a finding.

### 2a.6 Licensed companion families

A `universal` indicator may carry rows on a second family where the contract
already licenses a genuinely different quantity under the same ID. A
companion row is **never** placed in a cross-region comparison; it goes in
the per-region annex. Any family not mandated in §2a.2 and not licensed here
is a defect: it would be invisible to the comparison and silently dropped
from it, which is the failure §2a exists to prevent.

| ID | Companion family | What it is, and why it is never compared |
|---|---|---|
| B1 | `system_peak` | The peak basis is a different quantity against a different denominator. §3 B1 already forbids mixing the two inside one comparison row, and on the current panel only Ireland has a value. NO, AU and SG each emit a coded absence, for three different reasons. |
| A3 | `projection_base` | The **observed base year** a published trajectory starts from, not a forecast point. Norway's LA25 carries one (2.0 TWh, 2023). Comparing it against another region's projection point would compare an observation with a forecast. |
| A2, A3 | `context` | A `unit_as_printed` record, carried so a figure is not silently relabelled into a unit its publisher did not use. Examples are Ireland's AIRAA MVA rows, which are apparent-power demand and not energy, and merge data centres with new technology load. Keeping the published unit prevents an unsupported conversion; these rows remain outside the cross-region comparison. Excluded from the loader's own `n/11` banner for the same reason. |

## 3. Indicator specifications

**How to read this section.** Each entry is deliberately region-neutral.
It fixes four things and nothing else: what the indicator *is*, what question it
answers, the *class* of source admissible for it, and the rules a
loader must honour. Which publisher fills it for a
given region is **not** part of the definition: that belongs to §4
(region slots) and, authoritatively, to each region's source register
(`docs/sources/<region_code>.csv`), where every record's `source_id`
resolves to a URL, a reference period and an access date.

That split is the point. A region is added by writing a loader and a
register, not by editing this section. If an indicator's text here
mentions a specific country, it has leaked an implementation detail
into the contract and should be moved.

Every entry uses the same four labels:

- **Answers:** the question this indicator exists to settle, and what
  else in the panel depends on it.
- **Source classes:** admissible source *types* in descending
  provenance tier (§5.1), with the pan-regional dataset named only
  where one genuinely serves every region.
- **Each region states:** what a loader must record explicitly on the
  value, because leaving it implicit is how two regions stop being
  comparable.
- **Rules:** the binding constraints, including which convention guard
  (§6) applies.

Where a region cannot supply an indicator, the loader emits one of the
contract's absence values (§5) with a reason, never a substituted
number, an interpolation, or a silent omission. An absence is a
finding; a fabricated value is a defect.

### Family A: Demand / footprint

*What the family establishes: how much electricity data centres draw in
a region, how much physical capacity sits behind it, and where it is
heading. How large that draw is relative to the region's system is B1's
annual-energy basis (Family B). A1 anchors the family: C2 and the
annual-energy basis of B1 are both computed from it, so an A1 on the wrong
boundary propagates into three indicators.*

**A1: Data-centre electricity consumption.** Unit `TWh/yr`, measured
at the **facility** boundary: cooling, power conversion and other
non-IT overhead are already inside the number.

- **Answers.** The absolute size of the region's data-centre electricity
  demand. Every other Family A and Family C quantity is derived from it.
- **Source classes.** (1) A metered series published by an official body
  (tier 1). (2) An official estimate, register or survey (tier 2).
  (3) A bottom-up reconstruction from capacity, floor area or facility
  inventories (tier 3), admissible only with its system boundary
  stated. Methodological lineage: Mytton & Ashtine (2022) for source
  grading; Koomey (2011) and Masanet et al. (2020) for the bottom-up
  tradition.
- **Each region states.** The geographic boundary of the figure, and how
  the source *identified* a data centre. In most official series this
  is a classification judgment, not a measurement, and it is the single
  largest source of cross-region incomparability.
- **Rules.** Facility-level means cooling is included, so the value is
  **never multiplied by PUE** (PUE double-counting guard). A source published at IT level
  is a different quantity: flag it `it_level` and convert explicitly, or
  do not use it.

**A2: Operational data-centre capacity.** Unit `GW`, installed and
operational.

- **Answers.** The physical plant actually in service, as distinct from
  what it consumed (A1) and from what has been requested or promised
  (B3). The gap between A2 and B3 is what makes a queue interpretable.
- **Source classes.** An official register or licensing body (tier 2)
  where one exists; industry-association or commercial trackers
  (tier 3) where it does not, labelled with their scope
  when coverage is partial.
- **Each region states.** Whether the figure is installed electrical
  capacity, contracted capacity or IT capacity; and the coverage of the
  reporting population.
- **Rules.** Capacity is not consumption (capacity-versus-consumption guard): `GW` is never read
  as `TWh`. Where a bridge between them is genuinely needed it is
  explicit, labelled, and emitted with `derived_estimate`:

  `derived_consumption_twh = capacity_gw × 8.760 × CF`

  **CF is server/capacity utilisation, not electrical load factor.** It
  is region-specific with a sensitivity band; the contract default is
  **0.70 (0.50–0.80)**. The band is a **judgement interval**, not a
  literature-disagreement envelope: both endpoints come from one source.
  LBNL (2024) reports ~50% blended fleet utilisation (the lower endpoint)
  with a ~30–80% *server-level* band whose upper end gives the 0.80.
  **LBNL's ~30% server-level floor is deliberately excluded** as implausible
  for a whole-facility population, and excluding it raises the lower bound of
  every bridged figure, so it must be declared rather than silently dropped.
  Guidi et al. (2024) at 0.75 and THEMA (2025) at 0.70 sit inside the retained
  interval and corroborate it rather than widening it. A single point value
  here would fabricate a precision no source supports.

**A3: Growth projection.** Unit `TWh` or `GW`, plus a horizon year,
expressed as a **band**.

- **Answers.** The direction and pace of demand growth, which is the input to
  any forward-looking statement in the chapter, and the seed for RQ3
  scenarios.
- **Source classes.** A published official projection (system operator,
  regulator or energy agency) is strongly preferred, because it carries
  the scenario assumptions with it. A third-party forecast is tier 3 and
  must name its scenario.
- **Each region states.** The horizon year, the scenario label the
  publisher used (low/median/high or equivalent), and whether the series
  is data-centre-only or a merged category.
- **Rules.** A band with a stated horizon, never a bare point. Where a
  publisher issues several scenarios, either carry them as separate
  records or carry the band's endpoints. Never average them into one
  number, and never mix editions of the same projection in one band.

### Family B: Grid and system-stress indicators

*Scope, stated at RQ level: indicators plus system-operator and
regulator documentary evidence, **not** power-flow simulation.*

*The family answers one question in three parts: is this grid under
pressure from data-centre load? B1 sizes the load against the system, B2
locates it, and B3 measures what is still coming. What the responsible
institutions have decided about new connections is the documentary evidence
named in the scope line above; it is cited beside the family, not coded as an
indicator (§2).*

**B1: Data-centre load relative to system demand or peak.** Unit `%`.

- **Answers.** Whether data-centre demand is material *to the system*.
  On the annual-energy basis it is data centres' share of the system's
  annual electricity, the figure that makes a small absolute number in a
  small system comparable to a large one in a large system. On the peak
  basis it is their share of the system peak, which is a different
  question: a load can be modest in annual energy and decisive at peak.
- **Source classes.** The numerator follows A1 (annual-energy basis) or
  a published data-centre peak-power series (peak basis). The
  denominator is the system operator's own published demand or peak, or a
  total from the same statistical system as the numerator; a denominator
  from any other publisher is admissible only if its boundary is verified
  to match.
- **Each region states.** The basis (annual energy or peak power) on
  every value, in the `basis` field, and which total the denominator is
  (final consumption, metered consumption, total electricity requirement,
  generation, system peak). These differ by several percent and are not
  interchangeable.
- **Rules.** The two bases are different quantities and are **never
  mixed inside one comparison row** across regions. The peak basis is
  frequently not computable: most systems publish a system peak but no
  data-centre peak series, and deriving one from energy would require
  inventing a load factor. Where that is so, emit the annual-energy
  basis and record the peak basis as an absence with its reason.
  Numerator and denominator sit on **one** boundary (boundary-matching guard). A regional
  share computed against a national total, or a data-centre numerator
  against a broader large-user denominator, is invalid. The
  broader-category trap is common, because several regulators publish a
  "large energy user" aggregate that is wider than data centres.

**B2: Spatial concentration.** Unit `%` in the top zone.

- **Answers.** Whether the load is concentrated enough to be a *local*
  network problem rather than a national one. Constraint is almost
  always geographic, so a national average can conceal it entirely.
- **Source classes.** Operator or regulator disclosures by network zone
  or price area; failing that, a facility inventory aggregated to zone.
- **Each region states.** Which zone is the top zone, what the share is
  measured over (capacity, consumption or facility count, which give
  materially different answers), and the zone definition used.
- **Rules.** The unit of concentration is the **operational zone**
  (price area, network region or control area), not an administrative
  boundary that happens to share a name with one.

**B3: Queued, contracted or requested grid capacity.** Unit `GW`.

- **Answers.** The demand that has approached the grid but is not yet
  serving load, the forward pressure that A2 cannot show. Read against
  A2, it is the clearest single indicator of stress in this panel.
- **Source classes.** System-operator connection-queue disclosures and
  capacity statements (tier 2). Where a queue is not published, the
  absence is itself a documented finding.
- **Each region states.** Which stage of the pipeline the figure covers
  (enquiry, application, offered, contracted or under construction),
  because these differ by multiples, and whether the category is
  data-centre-only or a wider new-consumption aggregate.
- **Rules.** Queued is not built (capacity-versus-consumption guard). Queue figures are never
  summed with A2, and stages are never summed with each other. Interest
  or enquiry volumes are the weakest stage and are labelled as such.

### Family C: Carbon

C2 attributes emissions using average factors. The regional methods do not
establish harmonised Scope 2 inventories or marginal effects.

**C1: Grid average carbon intensity.** Unit `gCO₂e/kWh` for IE, NO and AU or `gCO₂/kWh` for SG.

- **Answers.** How carbon-intensive a unit of electricity is in this
  region, the factor that converts demand into emissions.
- **Source classes.** Published annual grid emission factors with a stated
  measurement plane and electricity-system boundary. Ember's yearly release
  (annual, CC BY 4.0) serves Ireland and Norway; Australia and Singapore use
  official factors on their stated boundaries (§2a.4).
- **Each region states.** Whether the value is production-based or
  consumption/flow-traced, and the year.
- **Rules.** **Never computed from generation shares.** A share-derived
  intensity silently ignores imports and exports, which for an
  interconnected system can be a large fraction of supply.

**C2: Average-factor attribution.** Unit `MtCO₂e/yr` for IE, NO and AU or `MtCO₂/yr` for SG.

  `C2 = A1 × C1 / 1000`

- **Answers.** The emissions attributable to data-centre electricity use,
  the headline carbon number of the panel.
- **Source classes.** Derived, always. Its tier is the **weakest** of
  its two inputs, recomputed per record rather than asserted. Unlike
  the general rule, this is machine-checked: `tests/test_tier_inheritance.py`
  asserts `tier(C2) == max(tier(A1), tier(C1))` on every region-year that
  emits all three.
- **Each region states.** The reference period of both inputs, since A1 and C1
  frequently have different newest years.
- **Rules.** A1 is facility-level, so there is **no PUE re-application**
  (PUE double-counting guard). Multiply TWh by grams per kWh and divide by 1000 for Mt of the same gas.

### Family D: Sustainability

**D1: Electricity generation mix.** Unit `%` shares.

- **Answers.** What the region's electricity is actually made of, the
  physical explanation behind C1 and the basis for describing a grid as
  hydro, coal or wind dominated rather than asserting it.
- **Source classes.** Published annual generation statistics with an explicit
  fuel taxonomy. Ember serves Ireland and Norway; other official sources
  are admitted subject to the comparison precondition in §2a.2.
- **Each region states.** The year, and that the shares are generation.
- **Rules.** **Generation mix, not capacity mix**, stated explicitly on
  the record. The two diverge sharply wherever variable renewables are
  significant, and confusing them overstates renewable penetration.
  D1 is legitimately multi-row: one record per fuel, not a scalar.

**D2: Climate and cooling risk.** A PUE band, keyed to climate zone or
cooling-degree-days.

- **Answers.** How much non-IT overhead the local climate imposes on a
  facility, the mechanism by which a cold region and a tropical region
  produce different electricity demand from identical IT hardware.
- **Source classes.** A literature band, assigned by mapping the region
  to a climate zone (IECC/ASHRAE or equivalent) and a cooling
  configuration. Lei & Masanet (2020, *Energy* 201:117556; 2022, *RCR*
  182:106323) is the thermodynamic-model lineage; the per-zone numeric
  bands come from the 2022 paper's supplementary dataset rather than
  from its figures, since a value read off a chart is not a
  transcription. Operator-survey figures (e.g. Uptime Institute) are
  **context anchors only** and are explicitly not subject to the band
  rule below: a survey fleet mean is not a literature band and must not
  be substituted for one.
- **Each region states.** The climate zone assigned and why; where the
  region spans zones, the zone follows the **load**, not the capital
  city or the largest population centre. The cooling configuration
  assumed (economiser type) belongs on the record, since it moves the
  band materially.
- **Rules.** **No invented PUE values**, and no interpolation between
  zones. Any PUE used anywhere else in the pipeline must be consistent
  with this band. This is a binding constraint on downstream
  consumers, not advice. A central point inside the band and the band
  itself are separate quantities with separate provenance; where they
  come from different sources, both are recorded.

**D3a: Water stress and cooling-water relevance.** An Aqueduct stress
class.

- **Answers.** Whether cooling water is a live constraint or a
  non-issue where these facilities sit. This is the exposure question, which
  is answerable for every region at equal cost.
- **Source classes.** PRIMARY, and the core indicator: overlay the
  region's data-centre locations on WRI Aqueduct 4.0 baseline water
  stress (catchment-level; the high-stress convention is ≥ 40%).
- **Each region states.** The geographic unit the overlay was taken at,
  and how multiple catchments were reduced to one class.
- **Rules.** This is an **exposure** framing: it states the water-stress
  context of the location, and does not claim a facility's water
  consumption.

## 4. Regions

**The active study region set is four.** Slots are listed in the order the
contract uses them, not in study order.

| Slot | Region | Code | Archetype | A1 tier | Use |
|---|---|---|---|---|---|
| 1 | Ireland | `IE` | DC-saturated mature grid | 1 (CSO metered; identification judgment caveat carried) | emitted |
| 2 | Norway | `NO` | green/cold hydro frontier | 1/2 (Elhub metered; NVE/Nkom/SSB) | emitted |
| 3 | Singapore | `SG` | land/water/energy-constrained tropical hub; capacity released only through capped competitive rounds | 2 (MCI/MDDI, EMA, EDB/IMDA) | emitted |
| 4 | Australia — the **National Electricity Market** | `AU` | coal-to-renewables transition grid, DC growth concentrated in Sydney/Melbourne | 2 (AEMO-metered, third-party published) | emitted |

**Boundary note on slot 4.** Region `AU` is the NEM (NSW with the ACT,
VIC, QLD, SA and TAS) and **not the whole country**: Western Australia's SWIS
and the Northern Territory are separate grids outside the boundary. The
boundary is carried on the data, not on the enum token: every Australian
basis string reads `AU_NEM_…`, so a record states its own scope. A
whole-of-Australia figure may not be entered as an `AU` record without a
stated NEM reconciliation in the record's notes.

## 5. Record schema

Every emitted value is one record:

| Field | Type | Notes |
|---|---|---|
| `indicator_id` | enum A1…D3a | per §2 (11 IDs) |
| `region` | enum IE / NO / SG / AU | the four regions of §4 |
| `value` | number \| categorical \| coded absence | coded absences: `not_separately_measurable`, `no_official_series`, `not_applicable` |
| `unit` | str | fixed by this contract, not by loaders |
| `year` | int | data reference year |
| `basis` | str | e.g. `annual_energy`, `system_peak`, `annual_carbon_intensity` |
| `tier` | enum 1/2/3 | per §5.1 |
| `source_id` | str | Key in the [regional source registers](sources/) (access date, URL, reference period) |
| `unc_low`, `unc_high` | number \| null | wider for lower tiers by design |
| `convention_flags` | list[enum] | see below |
| `notes` | str | anything needed to not misread the value |

**convention_flags enum:**
`facility_level`, `it_level`, `pue_applied_it_base`,
`capacity_not_consumption`, `derived_estimate`, `attributional`, `annual_carbon_intensity`,
`boundary_republic_only`, `boundary_all_island`,
`boundary_no_mainland`, `boundary_au_nem`, `boundary_sg_single_area`,
`documentary`, `state_level`.

**The five boundary tokens, and what each asserts.** A record carries exactly
one of these if, and only if, the quantity it reports is bounded by an
electricity system. `scripts/checks/boundary_flags.py` enforces that rule.

| token | region | the boundary it names |
|---|---|---|
| `boundary_republic_only` | IE | the Republic of Ireland, excluding Northern Ireland |
| `boundary_all_island` | IE | the all-island system (SEM), Republic + Northern Ireland |
| `boundary_no_mainland` | NO | the Norwegian mainland synchronous system / Nordic bidding-zone footprint (NO1–NO5). Excludes Svalbard, which is not connected to it |
| `boundary_au_nem` | AU | the **National Electricity Market**, a market and not a state: NSW/ACT, VIC, QLD, SA, TAS. **Excludes Western Australia (SWIS) and the Northern Territory**, which are separate grids inside the same country |
| `boundary_sg_single_area` | SG | Singapore's single control area, coextensive with the state |

Two notes the tokens exist to prevent misreading:

* **`boundary_au_nem` is not "Australia".** A NEM figure is not a national
  figure, and any ratio that pairs a NEM numerator with an Australian
  denominator breaks boundary-matching guard. The token says *market*, which is the whole
  reason it could not be spelled with a country name.
* **`boundary_sg_single_area` is not the same claim as `state_level`, and
  neither replaces the other.** They are coextensive for Singapore and are
  still different assertions: `boundary_sg_single_area` says *the electricity
  system this quantity is bounded by is one control area*; `state_level` says
  *this figure is a whole-of-state aggregate rather than a facility, zone or
  sector figure*. A region can be one without the other: Norway's LA25
  national projections are `state_level` and are bounded by
  `boundary_no_mainland`.

The long-format record table is the pipeline output; comparison logic
reads it; RQ3 ingests it. Unit strings, year conventions, and
provenance style follow RQ1's output conventions for later
joinability (repos stay separate).

### 5.1 Provenance requirements

*Every record carries its provenance in the §5 columns (`source_id`, `tier`,
`basis`, `convention_flags`, `notes`, `unc_low` and `unc_high`), never as a row
of its own.*

- **Answers.** How much weight a reader may place on any given number,
  and where it came from.
- **Tier definitions.** **1** = metered or measured by an official body.
  **2** = official estimate or register. **3** = derived, modelled, or
  third-party.
- **Rules.** The grading follows Mytton & Ashtine (2022): source type,
  availability and transparency. It is carried here as a live contract
  field rather than as a literature-review afterthought. **Every
  cross-regional claim inherits the weakest tier among its inputs**, and a
  derived record recomputes its tier from its inputs rather than copying
  one. This is a **discipline applied when a record is emitted**, not a
  property the schema computes: no loader takes a max over input tiers, and
  `data_loaders/core/common.py` validates only that a tier is one of 1, 2 or
  3. The one derived indicator where the rule is machine-checked is **C2**,
  whose tier is asserted to equal `max(tier(A1), tier(C1))` for its
  region-year in `tests/test_tier_inheritance.py`. Elsewhere the rule is
  held by review, and a record that broke it would fail no test. Sources are never spliced: filling a tier-1 gap with
  tier-2 years to lengthen a series injects a definitional step into
  exactly the growth rates a projection is made of. Where two series
  disagree, both are kept as separate records so the divergence stays
  visible.

## 6. Convention guards

1. **No PUE double-count:** facility-level values are never multiplied by
   PUE.
2. **Capacity ≠ consumption:** GW is never read as TWh; bridges are explicit,
   labelled, region-specific CF with band.
3. **Attributional, not marginal:** marginal emissions are named and excluded.
4. **Annual vs hourly CI:** the panel is annual: C1 and C2 use
   annual-average intensity. An hourly intensity series is never
   substituted for an annual one, never mixed into one, and never
   fabricated.
5. **Boundary matching:** one boundary per ratio; IE all-island vs
   Republic-only; LEU ≠ DC.
6. **DC load is the measurement base; AI factory is the analytical
   lens:** any AI-specific split requires its own evidence; the
   observed regional quantities describe the data-centre sector.

## Naming and schema conventions

The long-format `indicator_id`, `value`, `unit`, `unc_low`, `unc_high` schema is
an explicit exception to the quantity-column unit-suffix rule: each row states
its own quantity and unit, and its bounds use that same unit. Mixed-quantity
staging and companion tables follow the same documented convention. Columns
representing one specific physical quantity use descriptive names and unit
suffixes. Source snapshots retain their publishers' headers and contents.
Every authored table column is described in [docs/DATA.md, section 4](DATA.md#4-files).
