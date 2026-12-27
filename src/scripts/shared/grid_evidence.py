"""Reconstruct the controlled grid series without reading an earlier export."""

import csv
from math import isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile

from data_loaders.core.selection import RegionalTable
from scripts.shared.workbook import Workbook

DATA = Path(__file__).resolve().parents[3] / "inputs/data"
AIRAA = DATA / "ireland/raw/eirgrid/eirgrid_airaa_workbook_2026_2035_2026-07-30.xlsx"
SSB = DATA / "norway/raw/ssb/ssb_annual_electricity_consumption_2009_2025_2026-07-02.csv"
FIELDS = "region figure_id role figure_kind quantity_kind value value_low value_high unit year year_to boundary area_label adjacent_caveat comparison_basis published_basis tier source_id document page vintage verified verification_note absence_reason notes".split()
BOUNDARIES = {
    "IE": "boundary_republic_only",
    "NO": "state_level",
    "AU": "boundary_au_nem",
    "SG": "boundary_sg_single_area",
}
AIR = "ie_eirgrid_airaa_2026_2035"
NEM = "au_isp2026_step_change_operational_consumption"
# The schema retains legacy quantity keys. Always dispatch on the printed unit.
SERIES = {
    "ie_dc_connection_headroom_west": ([2026], "MW", "ie_eirgrid_dc_constrained_2026_05"),
    "ie_dc_connection_headroom_dublin": ([2026], "MW", "ie_eirgrid_dc_constrained_2026_05"),
    "ie_soef_v11_outside_dublin": ([2023], "MW", "ie_eirgrid_dc_constrained_2026_05"),
    "ie_airaa_mw_base": (range(2032, 2036), "MW", AIR + "_workbook"),
    "ie_airaa_mw_secure": (range(2032, 2036), "MW", AIR + "_workbook"),
    "ie_airaa_ter_median": (range(2025, 2036), "TWh", AIR + "_workbook"),
    "ie_airaa_transmission_peak_median": (range(2026, 2036), "GW", AIR + "_workbook"),
    "ie_airaa_contracted_transmission_mva": ([2025], "MVA", AIR),
    "no_nve_la25_national_total": ([2023, 2030, 2035, 2040, 2050], "TWh", "no_nve_la25"),
    "no_ssb_net_consumption": ([2025], "TWh", "no_ssb_08307"),
    "au_electranet_mid_north_load_connection_capacity": (
        [2029],
        "MW",
        "au_nem_electranet_network_capacity_connections_2029",
    ),
    NEM: (range(2026, 2036), "TWh", "au_nem_aemo_isp_2026_chart_data"),
}
for code, source in zip(
    ("ie", "no", "au", "sg"),
    (AIR, "no_statnett_tariff_horing_2025", "au_nem_aemo_isp_2026", "sg_ema_edso_2025"),
    strict=True,
):
    SERIES[code + "_coverage_window_connection_headroom_mw"] = ([2026], "MW", source)


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def dimensions(series, year):
    region = series[:2].upper()
    _, unit, source = SERIES[series]
    window = series.endswith("_window_connection_headroom_mw")
    adequacy = series.startswith("ie_airaa_mw_")
    context = (
        unit == "MVA" or series.startswith("au_electranet") or (region == "NO" and year == 2023)
    )
    kind = (
        "coverage_window"
        if window
        else "adequacy_surplus"
        if adequacy
        else "demand_series"
        if unit in ("TWh", "GW")
        else "connection_headroom"
    )
    return dict(
        figure_id=series if window else f"{series}_{year}",
        region=region,
        year=str(year),
        year_to="2035" if window else "",
        source_id=source,
        unit=unit,
        boundary="boundary_all_island" if adequacy else BOUNDARIES[region],
        role="coverage_window" if window else "context_only" if context else "denominator",
        figure_kind=kind,
        quantity_kind="energy_twh" if unit == "TWh" else "capacity_mw",
        comparison_basis={"TWh": "energy_twh", "GW": "system_peak_mw"}.get(unit, "headroom_mw"),
        tier="1" if source == "no_ssb_08307" else "2",
        verified="YES",
    )


def positive(value):
    n = float(value)
    return isfinite(n) and n > 0


def validate(rows):
    expected = {
        r["figure_id"]: r
        for s, (years, _, _) in SERIES.items()
        for y in years
        for r in [dimensions(s, y)]
    }
    if len(rows) != 54 or {r["figure_id"] for r in rows} != expected.keys():
        raise ValueError("Missing or duplicate grid ID")
    for r in rows:
        fid = r["figure_id"]
        for k, v in expected[fid].items():
            if r[k] != v:
                raise ValueError(f"{fid} {k} expected {v}")
        if not all(
            r[k].strip()
            for k in (
                "document",
                "page",
                "area_label",
                "adjacent_caveat",
                "published_basis",
                "verification_note",
            )
        ):
            raise ValueError(fid)
        lo, hi, v = r["value_low"], r["value_high"], r["value"]
        absent = (
            "no_official_series"
            if r["role"] == "coverage_window"
            else "not_applicable"
            if fid == "ie_dc_connection_headroom_dublin_2026"
            else None
        )
        if absent:
            if v != absent or not r["absence_reason"].strip() or lo or hi:
                raise ValueError(fid)
        elif fid == "ie_dc_connection_headroom_west_2026":
            if v or not (positive(lo) and positive(hi) and float(lo) < float(hi)):
                raise ValueError(fid)
        elif lo or hi or not (float(v) == -30 if fid == "ie_airaa_mw_secure_2034" else positive(v)):
            raise ValueError(fid)


def adequacy(book):
    sheet = "Adequacy"
    if (
        book.text(sheet, "B351")
        != "Figure 6.11 MW results for the All-Island in terms of surplus (+) and deficit (-) of perfect plant"
    ):
        raise ValueError("Adequacy B351")
    out = {}
    for case, row in (("Base", 355), ("Secure", 356)):
        if book.text(sheet, f"C{row}") != "MW " + case:
            raise ValueError(case)
        for year, col in enumerate("DEFG", 2032):
            cell = f"{col}{row}"
            kind, value = book.raw(sheet, cell)
            if book.text(sheet, col + "354") != str(year) or kind not in (None, "n"):
                raise ValueError(cell)
            out[case.lower(), year] = (cell, value)
    return out


def controlled_rows():
    gates = {
        "IE": RegionalTable(DATA / "ireland/ie_gated_values.csv"),
        "NO": RegionalTable(DATA / "norway/no_gated_values.csv"),
    }
    margins = adequacy(Workbook(AIRAA))
    (ssb,) = [r for r in read(SSB) if r["year"] == "2025"]
    net = int(ssb["net_consumption_gwh"])
    if net != 130125:
        raise ValueError("SSB 08307 net_consumption_gwh")
    for meta in read(DATA / "shared/grid_evidence.csv"):
        series = meta["series"]
        for year in map(int, meta["years"].split()):
            r = dict.fromkeys(FIELDS, "")
            r.update(dimensions(series, year))
            r.update({k: v for k, v in meta.items() if k in FIELDS})
            r.update(
                page=meta["locator"],
                verification_note="Manual review against cited evidence and screening decisions.",
                notes=r["adjacent_caveat"],
            )
            unit = r["unit"]
            if r["figure_kind"] == "adequacy_surplus":
                cell, value = margins[series.split("_")[-1], year]
                r.update(
                    value=value,
                    page=f"Adequacy!{cell}, Figure 6.11",
                    verification_note="Extracted from the numeric all-island cell after checking heading, year and case.",
                )
            elif series == "no_ssb_net_consumption":
                r.update(
                    value=str(net / 1000),
                    verification_note="Unique 2025 CSV row, GWh divided by 1000 once.",
                )
            elif unit in ("GW", "TWh", "MVA"):
                indicator = "A2" if unit == "MVA" else "B1"
                role = {"MVA": "transmission", "TWh": "grid_demand", "GW": "grid_peak"}[unit]
                parent = gates[r["region"]].take(indicator, year, unit, role)
                locator = parent["page_or_cell"]
                if r["region"] == "IE" and indicator == "B1":
                    col = "M" if unit == "GW" else "D"
                    if (
                        not locator.endswith(f"sheet 'Appendix 2'; cell {col}{year-2015}")
                        or parent["source_file"] != str(AIRAA.relative_to(DATA.parents[1]))
                        or "version 1.1" not in locator
                        or not meta["locator"].startswith("Appendix 2!" + col)
                    ):
                        raise ValueError(locator)
                elif locator != meta["locator"] or (
                    r["region"] == "NO" and "NO_la25_basis" not in parent["basis"]
                ):
                    raise ValueError(locator)
                r.update(
                    value=parent["value"],
                    page=locator,
                    verification_note=f"Verified {indicator} parent in {r['region']} gated table by year and printed unit ({parent['extraction_method']}).",
                )
            yield r
    for table in gates.values():
        for key in table.selected.keys() - table.used:
            if key[2] in {"grid_demand", "grid_peak"}:
                raise ValueError(f"{table.path.name}: unused grid input {key}")


def write_table(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", dir=path.parent, encoding="utf-8", newline="", delete=False
    ) as f:
        tmp = Path(f.name)
        try:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)
        except Exception:
            tmp.unlink()
            raise
    tmp.replace(path)
