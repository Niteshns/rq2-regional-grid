"""Input validation shared by regional loaders and derivation scripts."""

import pytest
from data_loaders.core.common import LoaderAbort, load_gated_values
from data_loaders.core.selection import RegionalTable
from data_loaders.regions.singapore import loader as sg
from scripts.australia import data_centre_electricity_consumption as energy
from scripts.shared import grid_evidence as grid

from tests.conftest import write_gated


@pytest.mark.parametrize(
    "change",
    [
        {"selected": "maybe"},
        {"value": ""},
        {"value": "NOT_FOUND"},
        {"value": "NaN"},
        {"value": "inf"},
        {"source_file": ""},
        {"page_or_cell": ""},
        {"basis": ""},
    ],
)
def test_bad_row(tmp_path, change):
    row = energy.load_source_row()
    with pytest.raises(LoaderAbort):
        RegionalTable(write_gated(tmp_path / "copy.csv", [dict(row, **change)]))


def test_national_parent_must_be_selected(tmp_path, monkeypatch):
    rows = load_gated_values(energy.GATED_CSV)
    next(r for r in rows if r["role"] == "national")["selected"] = "NO"
    monkeypatch.setattr(energy, "GATED_CSV", write_gated(tmp_path / "copy.csv", rows))
    with pytest.raises(LoaderAbort, match="national"):
        energy.load_source_row()


def test_explicit_gap_cannot_disappear(tmp_path):
    rows = load_gated_values(sg.DEFAULT_GATED_CSV)
    rows = [r for r in rows if r["extraction_method"] != "pending"]
    with pytest.raises(LoaderAbort, match="documented gap"):
        sg.run_singapore(gated_csv=write_gated(tmp_path / "copy.csv", rows))


def test_grid_parent_must_be_selected(tmp_path, monkeypatch):
    for name in (
        "ireland/ie_gated_values.csv",
        "norway/no_gated_values.csv",
        "shared/grid_evidence.csv",
    ):
        rows = grid.read(grid.DATA / name)
        if name.startswith("ireland"):
            next(r for r in rows if r["role"] == "grid_demand")["selected"] = "NO"
        (tmp_path / name).parent.mkdir()
        write_gated(tmp_path / name, rows)
    monkeypatch.setattr(grid, "DATA", tmp_path)
    monkeypatch.setattr(
        grid,
        "adequacy",
        lambda _: {
            (case, y): ("D355", "1") for case in ("base", "secure") for y in range(2032, 2036)
        },
    )
    monkeypatch.setattr(grid, "Workbook", lambda _: None)
    with pytest.raises(LoaderAbort, match="grid_demand"):
        list(grid.controlled_rows())
