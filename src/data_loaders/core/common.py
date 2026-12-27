from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONTRACT_PATH = REPO_ROOT / "docs/INDICATOR_CONTRACT.md"

INPUTS_ROOT = REPO_ROOT / "inputs"

#: Sources and tables that serve several regions.
SHARED_INPUTS = INPUTS_ROOT / "data/shared"


class LoaderAbort(RuntimeError):
    pass


# Lexer vocabulary only: a token is allowed for an indicator only if that
# indicator's contract unit string contains it.
_UNIT_TOKEN_RE = re.compile(
    r"TWh/yr|MtCO₂e?/yr|gCO₂e?/kWh|TWh|GW|%|PUE band|" r"Aqueduct stress class"
)


@dataclass
class Contract:
    indicator_ids: list[str]
    indicator_units: dict[str, str]
    region_enum: list[str]
    convention_flags: list[str]
    coded_absences: list[str]
    schema_fields: list[str]

    def allowed_units(self, indicator_id: str) -> set[str]:
        return set(_UNIT_TOKEN_RE.findall(self.indicator_units[indicator_id]))


def _backticked(text: str) -> list[str]:
    return re.findall(r"`([^`]+)`", text)


def parse_contract(path: Path = DEFAULT_CONTRACT_PATH) -> Contract:
    text = Path(path).read_text(encoding="utf-8")
    lines = text.split("\n")

    indicator_ids: list[str] = []
    indicator_units: dict[str, str] = {}
    in_core_table = False
    for line in lines:
        if line.startswith("## 2."):
            in_core_table = True
            continue
        if in_core_table and line.startswith("## "):
            in_core_table = False
        if in_core_table:
            m = re.match(r"^\|\s*([A-E]\d?\w*)\s*\|(.+?)\|(.+?)\|", line)
            if m and m.group(1) not in ("ID",):
                iid = m.group(1).strip()
                indicator_ids.append(iid)
                indicator_units[iid] = m.group(3).strip()

    region_enum: list[str] = []
    m = re.search(r"`region`\s*\|\s*enum ([A-Z0-9\-/ ]+?)\s*\|", text)
    if m:
        region_enum = [tok.strip() for tok in m.group(1).split("/") if tok.strip()]

    flags: list[str] = []
    # Match by enum name, not the heading's parenthetical, which changes across versions.
    m = re.search(r"\*\*convention_flags enum[^*]*:\*\*(.*?)(?:\n\n)", text, re.DOTALL)
    if m:
        flags = _backticked(m.group(1))

    coded_absences: list[str] = []
    m = re.search(r"coded absences:\s*(.+)", text)
    if m:
        coded_absences = _backticked(m.group(1))

    # Only the first Section 5 table is the schema; the second lists boundary tokens.
    schema_fields: list[str] = []
    in_schema = False
    started = False
    for line in lines:
        if line.startswith("## 5."):
            in_schema = True
            continue
        if in_schema and line.startswith("## "):
            break
        if in_schema and line.startswith("|"):
            started = True
            for name in _backticked(line.split("|")[1]):
                schema_fields.append(name)
        elif started:
            break

    contract = Contract(
        indicator_ids=indicator_ids,
        indicator_units=indicator_units,
        region_enum=region_enum,
        convention_flags=flags,
        coded_absences=coded_absences,
        schema_fields=schema_fields,
    )

    problems = []
    if len(contract.indicator_ids) != 11:
        problems.append(
            f"expected 11 indicator IDs in contract Section 2, got "
            f"{len(contract.indicator_ids)}: {contract.indicator_ids}"
        )
    for needed in ("region_enum", "convention_flags", "coded_absences"):
        if not getattr(contract, needed):
            problems.append(f"could not parse {needed} from {path}")
    if problems:
        raise LoaderAbort("contract parse failure: " + "; ".join(problems))
    return contract


def load_gated_values(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def parse_numeric_value(row: dict) -> float:
    return float(row["value"])


# basis = `family:REGION_label prose`. Only the family (left of the first colon)
# is compared. The label only disambiguates rows within a family and carries no
# boundary meaning. Comma-separated basis strings are also supported.


def basis_family(basis: str) -> str:
    """The only basis parser; never prose-match on basis."""

    head = (basis or "").split(":", 1)[0]
    head = head.split(",", 1)[0]
    return head.strip().split(" ")[0] if head.strip() else ""


def basis_label(basis: str) -> str:
    after = basis.split(":", 1)[1] if ":" in (basis or "") else ""
    tokens = after.split()
    return tokens[0] if tokens else ""


# The only permitted unit conversions (no-silent-conversion rule).


def convert_gwh_to_twh(gwh: float) -> float:
    return gwh / 1000.0


def estimate_scope2_emissions_mt(
    dc_electricity_consumption_twh: float, grid_carbon_intensity_g_per_kwh: float
) -> float:
    """TWh × g/kWh = 1e9 g = 1e-3 Mt."""

    return dc_electricity_consumption_twh * grid_carbon_intensity_g_per_kwh / 1000.0


SOURCES_SCHEMA = [
    "source_id",
    "region",
    "indicator_ids",
    "publisher",
    "url",
    "access_date",
    "reference_period",
    "tier",
    "granularity",
    "license",
    "notes",
]


def write_sources_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    existing: dict[str, dict] = {}
    if path.exists():
        with open(path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                existing[r["source_id"]] = r
    for r in rows:
        existing.setdefault(r["source_id"], r)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SOURCES_SCHEMA)
        w.writeheader()
        for r in existing.values():
            w.writerow(r)


RECORD_FIELDS = [
    "indicator_id",
    "region",
    "value",
    "unit",
    "year",
    "basis",
    "tier",
    "source_id",
    "unc_low",
    "unc_high",
    "convention_flags",
    "notes",
]


# Not grid-bounded (D2 = site climate, D3a = catchment).
# Mirrors src/scripts/checks/boundary_flags.py::EXEMPT.
BOUNDARY_EXEMPT = frozenset({"D2", "D3a"})

# IE is absent on purpose: it has two possible boundaries, so it passes its
# flag at each call site.
REGION_BOUNDARY = {
    "NO": "boundary_no_mainland",
    "AU": "boundary_au_nem",
    "SG": "boundary_sg_single_area",
}


def make_record(
    region: str,
    indicator_id: str,
    value,
    unit: str,
    year,
    basis: str,
    tier: int,
    source_id: str,
    flags: list[str],
    notes: str,
    unc_low=None,
    unc_high=None,
) -> dict:
    """Adds the region's boundary flag unless exempt, already supplied, or ambiguous; an explicit flag always wins."""

    flags = list(flags)
    boundary = REGION_BOUNDARY.get(region)
    if (
        boundary is not None
        and indicator_id not in BOUNDARY_EXEMPT
        and not any(f.startswith("boundary_") for f in flags)
    ):
        flags.append(boundary)

    return {
        "indicator_id": indicator_id,
        "region": region,
        "value": value,
        "unit": unit,
        "year": year,
        "basis": basis,
        "tier": tier,
        "source_id": source_id,
        "unc_low": unc_low,
        "unc_high": unc_high,
        "convention_flags": flags,
        "notes": notes,
    }


def convert_records_to_dataframe(records: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(records, columns=RECORD_FIELDS)
    df["convention_flags"] = df["convention_flags"].map(";".join)
    return df


def validate_records(records: list[dict], contract: Contract, source_ids: set[str]) -> None:
    errors: list[str] = []
    for i, r in enumerate(records):
        where = f"record #{i} ({r.get('indicator_id')}, year={r.get('year')})"
        if r["indicator_id"] not in contract.indicator_ids:
            errors.append(f"{where}: unknown indicator_id")
        if r["region"] not in contract.region_enum:
            errors.append(f"{where}: region {r['region']} not in contract enum")
        bad_flags = set(r["convention_flags"]) - set(contract.convention_flags)
        if bad_flags:
            errors.append(f"{where}: flags outside frozen enum: {sorted(bad_flags)}")
        if r["tier"] not in (1, 2, 3):
            errors.append(f"{where}: tier {r['tier']!r} invalid")
        if not r["source_id"] or r["source_id"] not in source_ids:
            errors.append(f"{where}: source_id {r['source_id']!r} not in sources.csv")
        if not r["basis"]:
            errors.append(f"{where}: empty basis")
        if isinstance(r["value"], str) and not r["value"].strip():
            errors.append(f"{where}: empty value")
        # Exception: context records with a printed MVA figure are never relabelled to MW/GW.
        allowed = contract.allowed_units(r["indicator_id"])
        if r["indicator_id"] in {"C1", "C2"}:
            sg = r["region"] == "SG"
            gas = "CO₂" if sg else "CO₂e"
            expected = f"g{gas}/kWh" if r["indicator_id"] == "C1" else f"Mt{gas}/yr"
            if r["unit"] != expected or r["source_id"].startswith("sg_") != sg:
                errors.append(f"{where}: incompatible gas or source, expected {expected}")
        if r["unit"] not in allowed:
            is_printed_context = (
                r["unit"] == "MVA"
                and "unit_as_printed" in r["notes"]
                and "capacity_not_consumption" in r["convention_flags"]
            )
            if not is_printed_context:
                errors.append(
                    f"{where}: unit {r['unit']!r} not allowed for "
                    f"{r['indicator_id']} (contract says "
                    f"{contract.indicator_units[r['indicator_id']]!r})"
                )
        if isinstance(r["value"], str) and r["value"] in contract.coded_absences:
            if "reason" not in r["notes"].lower():
                errors.append(f"{where}: coded absence without a reason in notes")
    if errors:
        raise LoaderAbort("record validation failed:\n  - " + "\n  - ".join(errors))


@dataclass(frozen=True)
class IndicatorEvidenceSpec:
    indicator_id: str
    value: str
    unit: str
    year: int
    basis: str
    flags: tuple[str, ...]
    reason: str

    def coded_absence(self, region: str, source: str) -> dict:
        return make_record(
            region,
            self.indicator_id,
            self.value,
            self.unit,
            self.year,
            self.basis,
            3,
            source,
            list(self.flags),
            f"reason: {self.reason}",
        )
