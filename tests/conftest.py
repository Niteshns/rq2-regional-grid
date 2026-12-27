"""Load each region's real table for conformance and selection tests."""

import csv
from dataclasses import dataclass
from pathlib import Path

import pytest
from data_loaders.core.common import load_gated_values
from data_loaders.regions.australia import loader as au
from data_loaders.regions.ireland import loader as ie
from data_loaders.regions.norway import loader as no
from data_loaders.regions.singapore import loader as sg


@dataclass(frozen=True)
class RegionCase:
    code: str
    run: object
    table: Path


REGIONS = [
    RegionCase("IE", ie.run_ireland, ie.DEFAULT_GATED_CSV),
    RegionCase("NO", no.run_norway, no.DEFAULT_EVIDENCE_DIR / no.GATED_NAME),
    RegionCase("AU", au.run_australia, au.DEFAULT_GATED_CSV),
    RegionCase("SG", sg.run_singapore, sg.DEFAULT_GATED_CSV),
]
REGION_IDS = [r.code for r in REGIONS]


def write_gated(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    return path


@pytest.fixture(scope="session", params=REGIONS, ids=REGION_IDS)
def region_case(request):
    return request.param


@pytest.fixture(scope="session")
def region_result(region_case):
    return region_case.run()


@pytest.fixture
def table_rows(region_case):
    return load_gated_values(region_case.table)
