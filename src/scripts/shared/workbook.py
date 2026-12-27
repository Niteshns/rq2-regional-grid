"""Read-only xlsx workbook reader (stdlib only); cell types are preserved, never coerced."""

from __future__ import annotations

import hashlib
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


class WorkbookLayoutError(RuntimeError):
    """Always fatal: a shifted or partial extract is worse than none."""


class Workbook:
    """Cell types are preserved, never coerced."""

    def __init__(self, path: Path):
        self.path = Path(path)
        if not self.path.exists():
            raise WorkbookLayoutError(f"workbook not found: {self.path}")
        self._zip = zipfile.ZipFile(self.path)

        book = ET.fromstring(self._zip.read("xl/workbook.xml"))
        rels = {
            r.get("Id"): r.get("Target")
            for r in ET.fromstring(self._zip.read("xl/_rels/workbook.xml.rels"))
        }
        self._targets: dict[str, str] = {}
        for sheet in book.find(_MAIN + "sheets"):
            target = rels[sheet.get(_REL + "id")]
            if not target.startswith("xl/"):
                target = "xl/" + target.lstrip("/")
            self._targets[sheet.get("name")] = target

        self._shared: list[str] = []
        if "xl/sharedStrings.xml" in self._zip.namelist():
            for item in ET.fromstring(self._zip.read("xl/sharedStrings.xml")):
                self._shared.append("".join(t.text or "" for t in item.iter(_MAIN + "t")))

        self._cache: dict[str, dict[str, tuple[str | None, str]]] = {}

    def sheet(self, name: str) -> dict[str, tuple[str | None, str]]:
        if name not in self._targets:
            raise WorkbookLayoutError(
                f"sheet {name!r} not in workbook; sheets present: " f"{sorted(self._targets)}"
            )
        if name in self._cache:
            return self._cache[name]
        root = ET.fromstring(self._zip.read(self._targets[name]))
        cells: dict[str, tuple[str | None, str]] = {}
        for c in root.iter(_MAIN + "c"):
            ctype = c.get("t")
            v = c.find(_MAIN + "v")
            inline = c.find(_MAIN + "is")
            if ctype == "s" and v is not None:
                text = self._shared[int(v.text)]
            elif ctype == "inlineStr" and inline is not None:
                text = "".join(t.text or "" for t in inline.iter(_MAIN + "t"))
            elif v is not None:
                text = v.text
            else:
                continue
            cells[c.get("r")] = (ctype, text)
        self._cache[name] = cells
        return cells

    def raw(self, sheet: str, cell: str) -> tuple[str | None, str]:
        cells = self.sheet(sheet)
        if cell not in cells:
            raise WorkbookLayoutError(
                f"{sheet!r}!{cell} is empty; the layout this extractor " "expects has moved"
            )
        return cells[cell]

    def text(self, sheet: str, cell: str) -> str:
        return self.raw(sheet, cell)[1]


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
