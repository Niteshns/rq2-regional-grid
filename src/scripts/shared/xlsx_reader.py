"""Minimal read-only xlsx reader (stdlib only).

No Excel engine is installed, and anchors must be read from the registered
workbook rather than transcribed into code.
"""

from __future__ import annotations

import re
import zipfile
from xml.etree import ElementTree as ET

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RNS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def _shared_strings(archive: zipfile.ZipFile) -> list[str]:
    try:
        raw = archive.read("xl/sharedStrings.xml")
    except KeyError:
        return []
    return [
        "".join(t.text or "" for t in si.iter(f"{NS}t"))
        for si in ET.fromstring(raw).findall(f"{NS}si")
    ]


def sheets(path) -> dict[str, str]:
    with zipfile.ZipFile(path) as archive:
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        rels = {
            r.get("Id"): r.get("Target")
            for r in ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        }
        out = {}
        for sheet in workbook.find(f"{NS}sheets"):
            target = rels.get(sheet.get(f"{RNS}id"), "")
            if not target.startswith("xl/"):
                target = "xl/" + target.lstrip("/")
            out[sheet.get("name")] = target
        return out


def cells(path, sheet_path: str) -> dict[str, object]:
    """Formula cells yield their cached value."""

    with zipfile.ZipFile(path) as archive:
        strings = _shared_strings(archive)
        out: dict[str, object] = {}
        for _, element in ET.iterparse(archive.open(sheet_path), events=("end",)):
            if element.tag != f"{NS}c":
                continue
            ref, kind = element.get("r"), element.get("t")
            value_el = element.find(f"{NS}v")
            if kind == "inlineStr":
                inline = element.find(f"{NS}is")
                value = (
                    "".join(t.text or "" for t in inline.iter(f"{NS}t"))
                    if inline is not None
                    else None
                )
            elif value_el is None or value_el.text is None:
                value = None
            elif kind == "s":
                value = strings[int(value_el.text)]
            elif kind == "str":
                value = value_el.text
            else:
                try:
                    value = float(value_el.text)
                except ValueError:
                    value = value_el.text
            if value not in (None, ""):
                out[ref] = value
            element.clear()
        return out


def column_letter(index: int) -> str:
    out = ""
    while index:
        index, rem = divmod(index - 1, 26)
        out = chr(65 + rem) + out
    return out


def parse_ref(ref: str) -> tuple[int, int]:
    match = re.match(r"([A-Z]+)(\d+)", ref)
    column = 0
    for char in match.group(1):
        column = column * 26 + (ord(char) - 64)
    return int(match.group(2)), column
