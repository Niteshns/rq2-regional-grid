"""Reconcile current and historical carbon parents independently of the tier check."""

import csv
from decimal import Decimal
from pathlib import Path

import pytest
from data_loaders.core.common import LoaderAbort, estimate_scope2_emissions_mt
from data_loaders.regions.singapore import loader as sg
from scripts.singapore import derived_values as ses

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"


def read(path):
    with path.open(encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def parents():
    return [
        dict(r, verified="YES", period="CY2020")
        for r in sg.run_singapore().records
        if r["year"] == 2020 and r["indicator_id"] in {"A1", "C1"}
    ]


def test_sg_product_and_gate(monkeypatch):
    a, c = parents()
    row = dict(year="2020", value="1.3838")
    assert sg._emit_c2(row, [a, c])["value"] == 1.3838
    for energy, factor, result in [(3.40, 400, 1.3600), (3.41, 407, 1.38787)]:
        assert estimate_scope2_emissions_mt(energy, factor) == pytest.approx(result, abs=1e-12)
        changed = [dict(a, value=energy), dict(c, value=factor)]
        with pytest.raises(LoaderAbort, match="Stale"):
            sg._emit_c2(row, changed)
        assert sg._emit_c2(dict(row, value=str(round(result, 4))), changed)["value"] == round(
            result, 4
        )
    original = sg._emit_c1

    def altered(gate, selected):
        records = original(gate, selected)
        next(r for r in selected if r["indicator_id"] == "C1")["value"] = 400
        return records

    monkeypatch.setattr(sg, "_emit_c1", altered)
    with pytest.raises(LoaderAbort, match="Stale"):
        sg.run_singapore()


def test_bad_sg_parents():
    pair = parents()
    for i in (0, 1):
        for rows in ([pair[i]], pair + [pair[i]]):
            with pytest.raises(LoaderAbort):
                sg.emissions_parents(rows)
        for key, bad in [
            ("verified", "NO"),
            ("region", "IE"),
            ("year", 2021),
            ("period", "FY2020"),
            ("unit", "MW"),
            ("source_id", "wrong"),
            ("value", float("inf")),
            ("value", float("nan")),
            ("value", "3.4"),
            ("value", True),
        ]:
            with pytest.raises(LoaderAbort):
                sg.emissions_parents([dict(pair[i], **{key: bad}), pair[1 - i]])


def test_ema_vintages():
    tab = ses.Workbook(ses.SES_TABULAR)
    assert (float(tab.text("T2.4", "Q4")), float(tab.text("T2.4", "Q6"))) == (2020, 0.407)
    (tidy,) = [
        r for r in ses.tidy_rows(ses.Workbook(ses.SES_TIDY), "T2.4") if float(r["year"]) == 2020
    ]
    assert float(tidy["grid_emission_factor_kgco2-per-kwh"]) == 0.407
    (old,) = [r for r in read(next((ses.RAW / "ema").glob("*methane*.csv"))) if r["year"] == "2020"]
    assert Decimal(old["avg_opt_margin_kgco2-per-kwh"]) == Decimal("0.4080")
    assert parents()[1]["value"] == 407


@pytest.mark.parametrize(
    "folder,code,source,digits,count",
    [("ireland", "ie", "ie_cso_mec02", 3, 10), ("norway", "no", "no_elhub_dc_price_area", 6, 4)],
)
def test_metered_years(folder, code, source, digits, count):
    records = read(OUT / folder / f"{code}_records.csv")
    products = [r for r in records if r["indicator_id"] == "C2"]
    assert len(products) == count
    for row in products:

        def parent(i, s):
            (hit,) = [
                r
                for r in records
                if (r["indicator_id"], r["source_id"], r["year"]) == (i, s, row["year"])
            ]
            return float(hit["value"])

        assert float(row["value"]) == round(
            parent("A1", source) * parent("C1", "ember_yearly_global") / 1000, digits
        )


def test_nem_window():
    (r,) = read(OUT / "australia/script_derivations/scope2_emissions.csv")
    assert (r["window_start"], r["window_end"], r["carbon_intensity_window_days"]) == (
        "2024-07-01",
        "2025-06-30",
        "365",
    )
    factor = Decimal(r["factor_full_precision_g_per_kwh"])
    assert factor == Decimal("591.0688762461416000")
    assert r["grid_carbon_intensity_g_per_kwh"] == "591.0689"
    assert Decimal(r["dc_electricity_consumption_twh"]) == Decimal("3.8")
    assert (
        round(factor * Decimal("3.8") / 1000, 6)
        == Decimal(r["unrounded_scope2_emissions_mt"])
        == Decimal("2.246062")
    )
    assert float(r["value"]) == 2.2
    assert round(3.8 * 574.5076 / 1000, 1) == 2.2


@pytest.mark.parametrize(
    "folder,code,gas",
    [("australia", "au", "CO₂e"), ("norway", "no", "CO₂e"), ("singapore", "sg", "CO₂")],
)
def test_carbon_units_through_pipeline(folder, code, gas):
    outputs = OUT / folder
    stages = outputs / "script_derivations"
    files = (
        ["carbon_intensity.csv", "carbon_intensity_2020.csv", "scope2_emissions.csv"]
        if code == "au"
        else ["derived_values.csv"]
    )
    gated = read(next((ROOT / "inputs/data" / folder).glob("*_gated_values.csv")))
    final = read(outputs / f"{code}_records.csv")
    for row in final:
        i = row["indicator_id"]
        if i not in {"C1", "C2"}:
            continue
        unit = f"g{gas}/kWh" if i == "C1" else f"Mt{gas}/yr"
        (parent,) = [
            r
            for r in gated
            if r["indicator_id"] == i
            and r["year"] == row["year"]
            and r["verified"] == "YES"
            and r["selected"] == "YES"
        ]
        assert parent["unit"] == row["unit"] == unit and float(parent["value"]) == float(
            row["value"]
        )
        if (code, i) == ("sg", "C2"):
            continue
        (mid,) = [
            r
            for f in files
            for r in read(stages / f)
            if r["indicator_id"] == i and r["year"] == row["year"]
        ]
        assert mid["unit"] == unit and float(mid["value"]) == float(row["value"])
