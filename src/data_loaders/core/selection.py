"""Read the choices recorded in a regional CSV independently of row order."""

from math import isfinite
from pathlib import Path

from .common import LoaderAbort, load_gated_values


class RegionalTable:
    """Index selected values by indicator, year and role (fuel for D1)."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.rows = load_gated_values(self.path)
        fields = {
            "indicator_id",
            "year",
            "unit",
            "value",
            "selected",
            "role",
            "verified",
            "basis",
            "source_file",
            "page_or_cell",
            "extraction_method",
        }
        missing = fields.difference(self.rows[0] if self.rows else {})
        if missing:
            raise LoaderAbort(f"{self.path.name}: missing columns {sorted(missing)}")
        self.selected = {}
        self.used = set()
        for line, row in enumerate(self.rows, 2):
            where = f"{self.path.name}:{line}"
            if row.get("selected") not in ("YES", "NO") or None in row or None in row.values():
                raise LoaderAbort(f"{where}: malformed row or invalid selected flag")
            if row["selected"] == "NO":
                continue
            for field in ("indicator_id", "year", "unit", "basis", "source_file", "value"):
                if not row.get(field, "").strip():
                    raise LoaderAbort(f"{where}: missing {field}")
            if row["extraction_method"] != "computed" and not row["page_or_cell"].strip():
                raise LoaderAbort(f"{where}: missing source location")
            if row["verified"] != "YES":
                raise LoaderAbort(f"{where}: selected value {row['value']} is not verified")
            indicator = row["indicator_id"]
            if row["value"] == "NOT_FOUND":
                raise LoaderAbort(f"{where}: a missing value cannot be selected")
            if indicator != "D3a":
                try:
                    value = float(row["value"])
                except ValueError as exc:
                    raise LoaderAbort(f"{where}: invalid numeric value {row['value']!r}") from exc
                if not isfinite(value):
                    raise LoaderAbort(f"{where}: non-finite value")
            role = row["role"]
            if indicator == "D1":
                role = row.get("fuel", "")
                if not role or ("fuel=" in row["basis"] and f"fuel={role};" not in row["basis"]):
                    raise LoaderAbort(f"{where}: missing or inconsistent fuel")
            key = (indicator, row["year"], role)
            if key in self.selected:
                raise LoaderAbort(f"{where}: duplicate selected rows for {key}")
            self.selected[key] = row

    def take(
        self,
        indicator: str,
        year: int | str,
        unit: str,
        role: str | tuple[str, ...] = "",
        *,
        optional: bool = False,
    ) -> dict | None:
        """Require a single selected row. A tuple allows alternative roles for one use."""
        roles = role if isinstance(role, tuple) else (role,)
        keys = [(indicator, str(year), r) for r in roles]
        hits = [key for key in keys if key in self.selected]
        if not hits and optional:
            return None
        if len(hits) != 1:
            raise LoaderAbort(
                f"{self.path.name}: expected one selected {indicator} row for "
                f"{year} {role}, found {len(hits)}"
            )
        key = hits[0]
        row = self.selected[key]
        if row["unit"] != unit:
            raise LoaderAbort(f"{self.path.name}: {key} expected {unit}, got {row['unit']}")
        self.used.add(key)
        return row

    def gap(self, indicator: str, year: int, unit: str, label: str) -> str:
        """Documented gaps are distinct from accidentally omitted inputs."""
        pending = [
            row
            for row in self.rows
            if row["indicator_id"] == indicator
            and row["year"] == str(year)
            and row["unit"] == unit
            and row["extraction_method"] == "pending"
        ]
        if (
            len(pending) != 1
            or pending[0]["value"] != "NOT_FOUND"
            or pending[0]["verified"] != "NO"
        ):
            raise LoaderAbort(
                f"{self.path.name}: expected one documented gap for {indicator} {year}"
            )
        return f"{indicator} placeholder: {label}: no row in {self.path.name}"

    def check_used(self, *, other_roles=()):
        """Only named calculation or grid inputs may bypass the regional loader."""
        unused = [key for key in self.selected.keys() - self.used if key[2] not in other_roles]
        if unused:
            raise LoaderAbort(f"{self.path.name}: unused selected rows {sorted(unused)}")
