# rq2-regional-grid

## Overview

This repository collects data on data centres and the electricity system in four regions: Ireland, Norway, Australia's National Electricity Market (NEM) and Singapore. We use the same eleven indicators for every region:

| Category | Indicators |
|---|---|
| A. Demand and capacity | Data centre electricity use (A1), reported data centre capacity (A2), projected electricity use (A3) |
| B. Grid conditions | Data centre share of system demand (B1), spatial concentration (B2), grid connections by status (B3) |
| C. Carbon | Grid emissions factor (C1), emissions attributed to data centres (C2) |
| D. Sustainability | Electricity generation mix (D1), climate and cooling conditions (D2), water stress (D3a) |

The result is a set of 166 records. Each record contains a value, its unit and year, what it measures, where it comes from and how strong the evidence is. If a value is missing, the record gives the reason.

The repository is part of the MSc thesis *AI factories impact on the grid* by Nitesh Shahatoe (MSc Software Engineering, University of Amsterdam, 2026). The thesis explains the method and the results. This README explains how to use the software.

## Research question

This repository answers the second research question (RQ2):

> How can regional electricity-system and sustainability data from different sources be collected in a traceable way and compared across regions?

## Relationship to the other repositories

The thesis has three software artefacts. Each artefact answers one research question and has its own repository.

| Repository | Role |
|---|---|
| [`rq1-ai-fleet`](https://github.com/Niteshns/rq1-ai-fleet) | Estimates the annual electricity use of AI accelerators worldwide |
| `rq2-regional-grid` (this repository) | Collects eleven indicators on data centres and the electricity system in four regions |
| [`rq3-sim`](https://github.com/Niteshns/rq3-scenario-analyser) | Adds an AI factory to a region and calculates its impact |

The scenario analyser in `rq3-sim` uses the regional records, published grid figures and comparison rules from this repository. We use the power usage effectiveness (PUE) of 1.18 from `rq1-ai-fleet` as the central value for Ireland. We copied these values by hand. The artefacts do not share code, so each repository can be installed, run and tested on its own.

## Installation

We used Python 3.12.13 for all three repositories. The commands are written for a Bash shell on Linux, macOS or WSL.

```bash
git clone https://github.com/Niteshns/rq2-regional-grid.git
cd rq2-regional-grid
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
```

`requirements.txt` contains the package versions that we used.

## Quick start

The public copy includes the results and 77 source files. You can inspect the records, rerun all four regional loaders and run the test suite without downloading anything else after installation.

| Region | Records | Summary |
|---|---|---|
| Ireland | [`ie_records.csv`](outputs/ireland/ie_records.csv) | [`ie_records.md`](outputs/ireland/ie_records.md) |
| Norway | [`no_records.csv`](outputs/norway/no_records.csv) | [`no_records.md`](outputs/norway/no_records.md) |
| Australia (NEM) | [`au_records.csv`](outputs/australia/au_records.csv) | [`au_records.md`](outputs/australia/au_records.md) |
| Singapore | [`sg_records.csv`](outputs/singapore/sg_records.csv) | [`sg_records.md`](outputs/singapore/sg_records.md) |

To check the supplied files and regenerate the four regional tables, run these commands from the repository root. Keep the supplied calculation tables in `outputs/` for this procedure.

```bash
(
    set -e
    PYTHONPATH=src python3 -m scripts.checks.raw_manifest
    for region in ireland norway australia singapore; do
        PYTHONPATH=src python3 -m "data_loaders.regions.$region"
    done
    python3 -m pytest -q -rs
)
```

Expect 77 matching files, 34 reported omissions, 129 passing test cases and two skips. The four regional CSVs should be unchanged. The summaries record the new run date.

## Reproducing the thesis results

To rebuild all outputs, add two workbooks to the public copy. Download the original files without opening and resaving them.

1. In [Lei and Masanet's Simulation Results](https://github.com/nuoaleon/Data-Center-Water-footprint/tree/main/Simulation%20Results), download `UE.xlsx`. Step 3 uses it to calculate the PUE ranges.
2. On [EirGrid's AIRAA page](https://www.eirgrid.ie/airaa), select the **2026–2035 Data Workbook** (version 1.1, March 2026). Step 18 uses it for the Irish grid figures. Two tests also read this workbook.

The commands below assume both files are in `$HOME/Downloads`. Change `downloads` if you saved them elsewhere. The pipeline checks the original files against the [manifest](inputs/data/shared/raw_input_manifest.csv) before it runs any calculations.

```bash
(
    set -e
    downloads="$HOME/Downloads"
    mkdir -p inputs/data/shared/raw/lei_masanet inputs/data/ireland/raw/eirgrid
    cp "$downloads/UE.xlsx" \
        inputs/data/shared/raw/lei_masanet/lei_masanet_climate_and_technology_pue_dataset_2022_2026-08-13.xlsx
    cp "$downloads/AIRAA-2026-2035_DataWorkbook.xlsx" \
        inputs/data/ireland/raw/eirgrid/eirgrid_airaa_workbook_2026_2035_2026-07-30.xlsx
    PYTHONPATH=src python3 -m scripts.run_all
    python3 -m pytest -q -rs
    git diff -- 'outputs/*.csv' 'outputs/*.json'
)
```

With these 79 files, all 23 steps and 131 test cases should pass. The pipeline overwrites the stored results. An empty diff means the 18 CSV files and one JSON file match the reference results. Only the run dates in the four summaries should change. Use `PYTHONPATH=src python3 -m scripts.run_all --list` to see the steps.

### Thesis to code

Replace `<region>` with `ireland`, `norway`, `australia` or `singapore` and `<code>` with `ie`, `no`, `au` or `sg`.

| Thesis | Code and data | Test |
|---|---|---|
| Section 4.2.2 indicators, record format and comparison rules | `docs/INDICATOR_CONTRACT.md`, `docs/COMPARABILITY_EXCEPTIONS.md`, `src/scripts/shared/comparability_map.py` | `tests/test_comparability_gate.py`, `tests/test_region_conformance.py` |
| Section 4.2.3 preserved source files | `inputs/data/<region>/raw/`, `inputs/data/shared/raw_input_manifest.csv` | `src/scripts/checks/raw_manifest.py` |
| Section 4.2.3 regional tables with one row per value | `inputs/data/<region>/*_gated_values.csv` | `tests/test_workbook_cells.py` |
| Section 4.2.3 calculated values | `src/scripts/<region>/`, with the results in `outputs/<region>/script_derivations/`. Ireland's calculations are in its loader | `tests/test_emissions_parents.py`, `tests/test_tier_inheritance.py` |
| Section 4.2.3 selection of the values | `src/data_loaders/regions/<region>/loader.py`, `src/data_loaders/core/selection.py` | `tests/test_single_row_selection.py`, `tests/test_gated_values_selection.py` |
| Section 4.4.3 checks on the records | `src/scripts/checks/` | |
| Section 5.2.1 full pipeline | `src/scripts/run_all.py` | |
| Section 5.2.2 sources without a capacity figure for a whole region | `inputs/data/shared/rejection_ledger.csv` | `src/scripts/checks/rejection_ledger.py` |
| Tables 5.5 and 5.6 records of the regions | `outputs/<region>/<code>_records.csv` | `tests/test_loader_characterization.py` |

## Running the tests

```bash
python3 -m pytest -q
```

The 44 tests cover 131 cases. Two cases need the AIRAA workbook and are skipped in the public copy. The tests check that:

- every record has a source and an allowed unit, and every missing value has a reason
- the records follow the rules for comparing regions
- the 58 values copied from workbooks match their original cells
- the loaders stop when a table contains an error
- the output of every loader matches a reviewed copy

If you also have `rq3-sim`, you can check that both repositories contain the same eight shared files:

```bash
python3 src/scripts/checks/baseline_sync.py
```

The script looks for `rq3-sim` next to this repository. Use `--rq3-root PATH` for another location.

The three repositories use the same code style. To check it, install [Ruff](https://docs.astral.sh/ruff/) (we used version 0.4.10) and run:

```bash
ruff format --check . && ruff check .
```

## Repository structure

```text
rq2-regional-grid/
├── inputs/data/
│   ├── <region>/
│   │   ├── raw/                     original files from the publishers
│   │   └── *_gated_values.csv       copied and calculated values with their source
│   └── shared/                      files used by several regions and the list of all source files
├── src/
│   ├── data_loaders/
│   │   ├── regions/<region>/        one loader per region
│   │   ├── readers/                 readers for datasets that cover several regions
│   │   └── core/                    selection of values and format of the records
│   └── scripts/
│       ├── run_all.py               runs the full pipeline
│       ├── <region>/                calculations per region
│       ├── shared/                  shared calculations and workbook readers
│       └── checks/                  checks on the source files and records
├── outputs/
│   ├── <region>/                    records, summary and calculated values
│   └── shared/                      grid figures and comparison rules
├── tests/
└── docs/
```

| Document | Content |
|---|---|
| [docs/DATA.md](docs/DATA.md) | Sources, licences, evidence tiers, missing values, refused sources and the columns of every table |
| [docs/INDICATOR_CONTRACT.md](docs/INDICATOR_CONTRACT.md) | Indicators, record format and rules for comparing regions |
| [docs/COMPARABILITY_EXCEPTIONS.md](docs/COMPARABILITY_EXCEPTIONS.md) | Exceptions to the rules for comparing regions |
| [docs/sources/](docs/sources/) | One list of sources per region |

## Data sources and availability

We preserved 111 source files. The [manifest](inputs/data/shared/raw_input_manifest.csv) records their paths, checksums and source addresses where available. We include 77 files with redistribution permission. The other 34 are marked `public_copy=no` because we could not establish permission to redistribute them.

Two of the omitted workbooks are needed for the [full rebuild](#reproducing-the-thesis-results). The other 32 files support checks against original publications and the review of sources we excluded. The pipeline can use the transcribed tables without those 32 files.

The following command shows which files are missing and where they come from:

```bash
PYTHONPATH=src python3 -m scripts.checks.raw_manifest
```

Three omitted files have no recorded URL. Both workbooks needed for the rebuild have source links above. See [docs/DATA.md](docs/DATA.md#1-sources-and-licences) for attribution and licence details.

### The five rules of the data-gathering procedure

We follow five rules so that every value can be traced back to its source.

1. **Keep the evidence.** We register every source in `docs/sources/` and store the original files in a `raw/` folder. The list of source files records the original name, path, access date and checksum of each file.
2. **Explain each value.** If we copy a value by hand, the regional table records the source and the page or cell. If we calculate a value, the script and its output show the inputs and the formula. The pipeline uses only the rows with `selected=YES`, and these rows must also have `verified=YES`. [docs/DATA.md](docs/DATA.md#regional-input-tables) explains the columns.
3. **Check the inputs.** The first step of the pipeline compares every source file with its checksum. The pipeline stops if a file has changed, is missing or is not in the list. The files without an open licence are an exception. The check only reports them when they are missing.
4. **Preserve meaning.** The [indicator contract](docs/INDICATOR_CONTRACT.md) defines the units, periods and rules for comparing regions. Each record states what its value measures in the columns `basis`, `convention_flags` and `notes`.
5. **Make changes visible.** Missing values have a reason, and we document exceptions in `docs/`. The tests compare the output of every loader with a reviewed copy, so a change in the results does not go unnoticed.

## Known limitations

- The emissions factors do not measure the same emissions in every region. Ireland and Norway use life-cycle emissions per kWh generated. The NEM factor covers combustion and fugitive emissions per kWh sent out. Singapore's factor covers only CO₂ from combustion per kWh of net generation.
- The attributed emissions (C2) use average emissions factors. They do not show how much actual emissions rise when demand increases.
- The capacity figures (A2) do not show how much capacity is in operation. Each region reports a different type of capacity, so we do not compare them.
- Spatial concentration (B2) is measured differently in each region. For Ireland it counts the number of data centres in Dublin and not their capacity or electricity use.
- Before 1 September 2026 we did not record every source that we refused. We also took some access dates from the file timestamps, because we had not recorded the day of the download. The notes in [docs/sources/](docs/sources/) show which dates.
- One researcher copied the values and checked them in a second reading. A test compares only the values from workbooks with their source. Two rows in the regional tables are not verified. They have no value and mark a missing figure.
- The checksums show that the source files have not changed. They do not show that the figures of the publishers are correct.

## Citation

If you use this software, please cite the thesis. [CITATION.cff](CITATION.cff) contains the reference.

## Licence

The code is available under the [MIT licence](LICENSE). The source files keep the licences of their publishers, which are listed in [docs/DATA.md](docs/DATA.md#1-sources-and-licences) and [docs/sources/](docs/sources/).
