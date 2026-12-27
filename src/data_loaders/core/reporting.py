"""Shared record exports and summary layout for all four regions."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd

from .common import convert_records_to_dataframe, write_sources_csv


@dataclass
class RunResult:
    records: list[dict]
    banner: str
    gaps: list[str]
    warnings: list[str]
    sources: list[dict]

    def to_dataframe(self) -> pd.DataFrame:
        return convert_records_to_dataframe(self.records)


def write_region_outputs(
    result: RunResult,
    out_dir: Path,
    sources_csv: Path,
    region: str,
    label: str,
    notes: list[str],
    *,
    boundary: str = "",
    pinned_years: dict | None = None,
) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    records_path = out_dir / f"{region.lower()}_records.csv"
    df = result.to_dataframe()
    df.to_csv(records_path, index=False)
    write_sources_csv(sources_csv, result.sources)

    lines = [
        f"# {label} loader run summary",
        "",
        f"Run date: {datetime.now().isoformat(timespec='seconds')}",
        "",
    ]
    if boundary:
        lines += [boundary, ""]
    lines += [f"**{result.banner}**", "", "| indicator | records | tiers |", "|---|---|---|"]
    for iid, rows in df.groupby("indicator_id", sort=False):
        tiers = sorted(set(rows["tier"]))
        lines.append(f"| {iid} | {len(rows)} | {tiers} |")
    if pinned_years is not None:
        lines += [
            "",
            "## Pinned vintages",
            "",
            "The loader checks the selected rows for these years.",
            "",
            "| key | pinned |",
            "|---|---|",
        ]
        lines += [f"| `{k}` | {v} |" for k, v in pinned_years.items()]
    lines += ["", "## Gaps", ""]
    lines += [f"- {g}" for g in result.gaps] or ["- none"]
    if result.warnings:
        lines += ["", "## Warnings", ""] + [f"- {w}" for w in result.warnings]
    lines += notes
    summary_path = records_path.with_suffix(".md")
    summary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return records_path, summary_path
