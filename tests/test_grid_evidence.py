import json
from collections import Counter
from decimal import Decimal

import pytest
from data_loaders.core.common import LoaderAbort
from data_loaders.regions.australia import loader
from openpyxl import load_workbook
from scripts.australia import data_centre_electricity_consumption as consumption
from scripts.australia import published_grid_figures as au
from scripts.checks import boundary_flags, rejection_ledger
from scripts.shared import grid_evidence as grid


def test_grid():
    rows = grid.read(au.FIGURES_CSV)
    grid.validate(rows)
    assert "verbatim_quote" not in rows[0]
    assert Counter(r["region"] for r in rows) == {"IE": 34, "AU": 12, "NO": 7, "SG": 1}
    by_id = {r["figure_id"]: r for r in rows}
    (observed,) = [r for r in grid.read(grid.SSB) if r["year"] == "2025"]
    assert int(observed["net_consumption_gwh"]) == 130125
    assert (
        float(by_id["no_ssb_net_consumption_2025"]["value"])
        == int(observed["net_consumption_gwh"]) / 1000
    )
    for id_, value in {
        "ie_airaa_ter_median_2025": 37.2,
        "ie_airaa_ter_median_2034": 48.5,
        "ie_airaa_ter_median_2035": 49.2,
        "ie_airaa_contracted_transmission_mva_2025": 2100,
        "au_electranet_mid_north_load_connection_capacity_2029": 850,
        "no_ssb_net_consumption_2025": 130.125,
    }.items():
        assert float(by_id[id_]["value"]) == value
    assert [float(r["value"]) for r in rows if r["source_id"] == "no_nve_la25"] == [
        134,
        154,
        162,
        172,
        190,
    ]
    assert [float(r["value"]) for r in rows if r["figure_kind"] == "adequacy_surplus"] == [
        1010,
        1020,
        1020,
        830,
        360,
        340,
        -30,
        80,
    ]
    assert not rejection_ledger._unresolved_figure_targets(grid.read(rejection_ledger.LEDGER))
    assert rejection_ledger._unresolved_figure_targets(
        [{"recorded_in": "published_grid_figures.csv::wrong"}]
    )
    for bad in (rows[:-1], rows[:-1] + rows[:1]):
        with pytest.raises(ValueError):
            grid.validate(bad)


@pytest.mark.parametrize(
    "fid,key,bad",
    [
        ("ie_airaa_ter_median_2034", "year", "2035"),
        ("ie_airaa_ter_median_2034", "value", "nan"),
        ("ie_airaa_ter_median_2034", "value", "0"),
        ("ie_airaa_ter_median_2034", "source_id", "other"),
        ("ie_dc_connection_headroom_west_2026", "value_low", ""),
        ("ie_dc_connection_headroom_west_2026", "value_high", "100"),
        ("ie_dc_connection_headroom_west_2026", "value_low", "inf"),
        ("ie_dc_connection_headroom_dublin_2026", "absence_reason", ""),
        ("ie_airaa_mw_secure_2034", "value", "30"),
        ("ie_airaa_mw_base_2034", "boundary", "boundary_republic_only"),
        ("ie_airaa_transmission_peak_median_2026", "unit", "MW"),
        ("ie_airaa_contracted_transmission_mva_2025", "role", "denominator"),
    ],
)
def test_grid_rejects(fid, key, bad):
    rows = grid.read(au.FIGURES_CSV)
    next(r for r in rows if r["figure_id"] == fid)[key] = bad
    with pytest.raises(ValueError):
        grid.validate(rows)


def test_airaa_direct():
    if not grid.AIRAA.exists():
        pytest.skip("Restricted AIRAA workbook absent")
    book = load_workbook(grid.AIRAA, read_only=True, data_only=True)
    sheet = book["Adequacy"]
    assert sheet["G341"].value == "8,30"
    assert "All-Island" in sheet["B351"].value
    assert list(sheet.iter_rows(min_row=354, max_row=356, min_col=3, max_col=7, values_only=True))[
        1:
    ] == [("MW Base", 1010, 1020, 1020, 830), ("MW Secure", 360, 340, -30, 80)]
    assert [c.value for c in sheet["D354:G354"][0]] == list(range(2032, 2036))
    assert book["Demand - IE"]["I251"].value == pytest.approx(16.16583696, abs=1e-10)
    book.close()


def test_nem_join():
    pairs = grid.read(au.AU_RECORDS.parent / "script_derivations/annual_step_change.csv")
    sectors = [
        r
        for r in grid.read(au.AU_RECORDS)
        if r["indicator_id"] == "A3" and "isp2026_step_change" in r["basis"]
    ]
    assert [int(r["fy_end"]) for r in pairs] == list(range(2026, 2036))
    book = load_workbook(au.CHART_WORKBOOK, data_only=True, read_only=True)
    for row in pairs:
        y = int(row["fy_end"])
        for name, sheet, label, number in [
            ("sector", "Figure 7", "Data Centres", 44),
            ("system", "Figure 6", "Operational Consumption", 39),
        ]:
            ws = book[sheet]
            assert (
                "NEM" in ws["E2"].value
                and "Step Change" in ws["E2"].value
                and ws[f"B{number}"].value == label
            )
            (col,) = [c.column_letter for c in ws[37] if c.value == f"{y-1}-{y%100}"]
            assert row[name + "_cell"] == f"{sheet}!{col}{number}"
            assert float(row[name + "_twh"]) == ws[f"{col}{number}"].value
        if y in (2030, 2035):
            (a3,) = [r for r in sectors if int(r["year"]) == y]
            assert abs(float(a3["value"]) - float(row["sector_twh"])) <= 1e-9
    book.close()
    assert [
        (round(float(pairs[i]["sector_twh"]), 6), round(float(pairs[i]["system_twh"]), 6))
        for i in (0, 4, 8)
    ] == [(4.692588, 179.261267), (11.789980, 192.256643), (19.892940, 222.714374)]


@pytest.mark.parametrize("defect", ["duplicate", "missing", "title", "label"])
def test_changed_nem_workbook(defect, monkeypatch):
    cells = {"E2": au.DC_TITLE, "B44": "Data Centres", "D37": "2025-26", "D44": 5}
    if defect == "duplicate":
        cells["E37"] = "2025-26"
    if defect == "missing":
        del cells["D44"]
    if defect == "label":
        cells["B44"] = "Other"
    if defect == "title":
        cells["E2"] = "Slower Growth"
    monkeypatch.setattr(au, "YEARS", {2026: "2025-26"})
    monkeypatch.setattr(au.xlsx_reader, "cells", lambda *_: cells)
    with pytest.raises(ValueError):
        au.load_workbook_row("Figure 7", "E2", au.DC_TITLE, 37, "B44", au.DC_LABEL, 44)


def test_two_state_estimates():
    path = au.AU_RECORDS.parent / "script_derivations"
    data = json.loads((path / "rated_capacity_floor.json").read_text())
    assert data["total_average_demand_mw"] == 655
    pairs = [(0.75, 0.68), (0.85, 0.55), (0.8, 0.56)]
    estimates = []
    for row, (lf, mature) in zip(data["results"], pairs, strict=True):
        assert (row["load_factor"], row["mature_load_realisation"]) == (lf, mature)
        estimates.append(655 / (lf * mature) / 1000)
        assert row["rated_capacity_gw"] == pytest.approx(estimates[-1])
    assert round((min(estimates) + max(estimates)) / 2, 2) == 1.37
    (a2,) = [r for r in grid.read(au.AU_RECORDS) if r["indicator_id"] == "A2"]
    assert float(a2["unc_low"]) == round(min(estimates), 2)
    assert float(a2["unc_high"]) == round(max(estimates), 2)
    (a1,) = grid.read(path / "data_centre_electricity_consumption.csv")
    assert float(a1["unrounded_electricity_consumption_twh"]) == pytest.approx(3.9 * 0.98)
    assert float(a1["value"]) == 3.8
    assert [float(a1[f"rounding_interval_{k}_twh"]) for k in ("low", "high")] == pytest.approx(
        [3.85 * 0.975, 3.95 * 0.985]
    )


def test_australian_inputs_are_numeric_and_bounded():
    row = consumption.load_source_row()
    assert consumption.parse_inputs(row) == (Decimal("3.9"), 98)
    for share in ("", "NaN", "101", "0"):
        with pytest.raises(SystemExit):
            consumption.parse_inputs(dict(row, nem_share_pct=share))
    for high in ("", "inf", "1.30"):
        with pytest.raises(LoaderAbort, match="A2"):
            loader._a2_record(dict(value="1.37", unc_low="1.28", unc_high=high))


def test_displaced_region(tmp_path, monkeypatch):
    root = au.REPO_ROOT / "outputs"
    dest = tmp_path / "outputs/ireland/ie_records.csv"
    dest.parent.mkdir(parents=True)
    monkeypatch.setattr(boundary_flags, "REPO_ROOT", tmp_path)
    dest.write_bytes((root / "ireland/ie_records.csv").read_bytes())
    assert boundary_flags.main() == 0
    dest.write_bytes((root / "norway/no_records.csv").read_bytes())
    assert boundary_flags.main() == 1
