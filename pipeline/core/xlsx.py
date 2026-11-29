"""Tiny stdlib-only reader for .xlsx (Office Open XML SpreadsheetML).

An xlsx is a zip bundle; the useful parts are:
 - xl/sharedStrings.xml  — a string table, cells reference indexes into it
 - xl/worksheets/sheetN.xml — the cells themselves, as <c r="A1" t="s">…<v>idx</v></c>
 - xl/workbook.xml — sheet names and their rId → relationships map
 - xl/_rels/workbook.xml.rels — rId → sheet file

We return each sheet as a list-of-lists of strings. Numeric cells come back as
their printed digits (no formatting applied) which is enough for what we parse.
"""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
      "rel": "http://schemas.openxmlformats.org/package/2006/relationships"}


def _cell_col(ref: str) -> int:
    """'A1' → 0, 'B1' → 1, 'AA3' → 26."""
    letters = re.match(r"([A-Z]+)", ref or "").group(1) if ref else ""
    n = 0
    for c in letters:
        n = n * 26 + (ord(c) - ord("A") + 1)
    return n - 1


def _parse_shared_strings(zf: zipfile.ZipFile) -> list[str]:
    try:
        xml = zf.read("xl/sharedStrings.xml")
    except KeyError:
        return []
    root = ET.fromstring(xml)
    out = []
    for si in root.findall("s:si", NS):
        parts = [t.text or "" for t in si.findall(".//s:t", NS)]
        out.append("".join(parts))
    return out


def _parse_sheet(zf: zipfile.ZipFile, path: str, strings: list[str]) -> list[list[str]]:
    xml = zf.read(path)
    root = ET.fromstring(xml)
    data = root.find("s:sheetData", NS)
    rows: list[list[str]] = []
    if data is None:
        return rows
    for r in data.findall("s:row", NS):
        cells: dict[int, str] = {}
        for c in r.findall("s:c", NS):
            ref = c.get("r", "")
            col = _cell_col(ref)
            t = c.get("t", "n")  # default numeric
            v_el = c.find("s:v", NS)
            is_el = c.find("s:is", NS)  # inline string
            val = ""
            if t == "s" and v_el is not None and v_el.text is not None:
                try:
                    val = strings[int(v_el.text)]
                except (ValueError, IndexError):
                    val = ""
            elif t == "inlineStr" and is_el is not None:
                val = "".join(t_el.text or "" for t_el in is_el.findall(".//s:t", NS))
            elif t == "str":
                val = (v_el.text or "") if v_el is not None else ""
            elif t == "b":
                val = "TRUE" if (v_el is not None and v_el.text == "1") else "FALSE"
            else:
                val = (v_el.text or "") if v_el is not None else ""
            cells[col] = val
        if cells:
            width = max(cells) + 1
            rows.append([cells.get(i, "") for i in range(width)])
        else:
            rows.append([])
    return rows


def _sheet_targets(zf: zipfile.ZipFile) -> list[tuple[str, str]]:
    """Return list of (sheet_name, path-inside-zip), in workbook order."""
    wb_xml = zf.read("xl/workbook.xml")
    rels_xml = zf.read("xl/_rels/workbook.xml.rels")
    wb_root = ET.fromstring(wb_xml)
    rels_root = ET.fromstring(rels_xml)
    rid_to_target = {}
    for rel in rels_root.findall("rel:Relationship", NS):
        rid_to_target[rel.get("Id")] = rel.get("Target")
    out = []
    sheets_el = wb_root.find("s:sheets", NS)
    if sheets_el is None:
        return out
    for sheet in sheets_el.findall("s:sheet", NS):
        name = sheet.get("name") or ""
        rid = sheet.get(f"{{{NS['r']}}}id")
        target = rid_to_target.get(rid)
        if not target:
            continue
        if not target.startswith("xl/"):
            target = "xl/" + target.lstrip("/")
        out.append((name, target))
    return out


def read_xlsx(path: Path) -> dict[str, list[list[str]]]:
    """Return {sheet_name: rows_as_list_of_lists}."""
    with zipfile.ZipFile(path) as zf:
        strings = _parse_shared_strings(zf)
        sheets = _sheet_targets(zf)
        return {name: _parse_sheet(zf, target, strings) for name, target in sheets}
