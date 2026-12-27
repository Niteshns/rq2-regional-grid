"""Regional tables own the observations. Loaders check coverage and dimensions."""

import json
import random
from pathlib import Path

import pytest
from data_loaders.core.common import LoaderAbort, load_gated_values
from data_loaders.regions.ireland import loader as ireland

from tests.conftest import write_gated


def test_shuffled_table(tmp_path, region_case, table_rows, region_result):
    assert "quote" not in table_rows[0]
    random.Random(12).shuffle(table_rows)
    copy = write_gated(tmp_path / "copy.csv", table_rows)
    assert region_case.run(gated_csv=copy).records == region_result.records


@pytest.mark.parametrize("defect", ["missing", "duplicate", "unverified", "unit", "year"])
def test_required_selection(tmp_path, region_case, table_rows, defect):
    row = (
        next(r for r in table_rows if r["selected"] == "YES" and r["indicator_id"] == "C1")
        if region_case.code != "IE"
        else next(r for r in table_rows if r["role"] == "winter_peak")
    )
    if defect == "duplicate":
        table_rows.append(dict(row, value="42"))
    else:
        row.update(
            {
                "missing": {"selected": "NO"},
                "unverified": {"verified": "NO"},
                "unit": {"unit": "GWh"},
                "year": {"year": "2000"},
            }[defect]
        )
    with pytest.raises(LoaderAbort):
        region_case.run(gated_csv=write_gated(tmp_path / "copy.csv", table_rows))


def test_edited_value_flows_to_output_and_differs_from_snapshot(tmp_path):
    rows = load_gated_values(ireland.DEFAULT_GATED_CSV)
    row = next(r for r in rows if r["indicator_id"] == "B2")
    row.update(value="96", basis="Updated description for this observation.")
    result = ireland.run_ireland(gated_csv=write_gated(tmp_path / "copy.csv", rows))
    (dublin,) = [r for r in result.records if r["indicator_id"] == "B2"]
    assert dublin["value"] == 96
    snapshot = Path(__file__).parent / "snapshots/ie_loader_snapshot.json"
    assert result.records != json.loads(snapshot.read_text())["records"]


@pytest.mark.parametrize("role,peak", [("calendar_peak", 5671), ("adjusted_peak", 5912)])
def test_selecting_a_different_peak_changes_the_ratio_and_label(tmp_path, role, peak):
    rows = load_gated_values(ireland.DEFAULT_GATED_CSV)
    for row in rows:
        if row["role"] == "winter_peak":
            row["selected"] = "NO"
        if row["role"] == role:
            row["selected"] = "YES"
    result = ireland.run_ireland(gated_csv=write_gated(tmp_path / "copy.csv", rows))
    (record,) = [r for r in result.records if r["basis"].startswith("system_peak:")]
    assert record["value"] == round(2000 / peak * 100, 3)
    assert role in record["basis"] and str(peak) in record["basis"]
    assert f"{peak:,}" in record["notes"]


def test_two_selected_peaks_are_ambiguous(tmp_path):
    rows = load_gated_values(ireland.DEFAULT_GATED_CSV)
    next(r for r in rows if r["role"] == "calendar_peak")["selected"] = "YES"
    with pytest.raises(LoaderAbort, match="found 2"):
        ireland.run_ireland(gated_csv=write_gated(tmp_path / "copy.csv", rows))
