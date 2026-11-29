"""Department of Electricity Development (DoED) licence lists.

Two public DoED pages list operating power plants ≥1 MW (hydro) and PV (solar).
Both ship as HTML tables we scrape with a regex-based row extractor.
"""

from __future__ import annotations

import re

from ..core.source import Source, SourceInfo

HYDRO_URL = "https://doed.gov.np/pages/powerplantsmorethan1/"
SOLAR_URL = "https://doed.gov.np/pages/powerplantssolar/"


# A row of each DoED table alternates <td>…</td> cells. Grab every row with 4+ cells.
TR_RE = re.compile(r"<tr[^>]*>(.*?)</tr>", re.I | re.S)
TD_RE = re.compile(r"<t[hd][^>]*>(.*?)</t[hd]>", re.I | re.S)
TAG_RE = re.compile(r"<[^>]+>")


def _strip(s: str) -> str:
    return re.sub(r"\s+", " ", TAG_RE.sub("", s or "")).strip()


def _parse_table(html: str) -> list[list[str]]:
    rows: list[list[str]] = []
    for tr in TR_RE.findall(html):
        cells = [_strip(c) for c in TD_RE.findall(tr)]
        if len(cells) >= 3:
            rows.append(cells)
    return rows


def _num(s: str) -> float | None:
    s = (s or "").replace(",", "").strip()
    if not s:
        return None
    m = re.search(r"-?\d+(\.\d+)?", s)
    return float(m.group()) if m else None


class NepalDoED(Source):
    info = SourceInfo(
        id="nepal_doed",
        title="Nepal operating power plants (DoED licence lists)",
        publisher="Department of Electricity Development, Nepal",
        homepage="https://doed.gov.np/",
        license="© DoED. Published lists used with attribution.",
        description=(
            "DoED's current public lists of operating hydropower (≥1 MW) and solar "
            "plants in Nepal. Includes plant name, capacity, river/location and the "
            "developer where DoED discloses it."
        ),
        used_for=["Power plants layer", "Energy advisor totals"],
    )

    def fetch(self, force=False):
        self.download(HYDRO_URL, "hydro.html", force=force)
        self.download(SOLAR_URL, "solar.html", force=force)

    def process(self):
        hydro_html = (self.raw_dir / "hydro.html").read_text(errors="replace")
        solar_html = (self.raw_dir / "solar.html").read_text(errors="replace")

        # DoED tables share: [SN, project name, capacity MW, river, license no,
        # license date, expiry, developer, address, N-lat1, N-lat2, E-lon1, E-lon2,
        # location, status date]. Capacity is always column 2.
        def _parse(html: str, min_mw: float) -> list[dict]:
            out = []
            for row in _parse_table(html):
                if len(row) < 3:
                    continue
                name = row[1].strip()
                if not name or name.lower() in ("s.n.", "sn", "s.n", "name of the project"):
                    continue
                cap = _num(row[2])
                if cap is None or cap < min_mw:
                    continue
                # Crude centroid from the "N-lat1" / "E-lon1" DMS columns when present.
                def _dms(s: str) -> float | None:
                    if not s:
                        return None
                    m = re.search(r"(\d+)\D+(\d+)\D+(\d+)", s)
                    if not m:
                        return None
                    d, mi, se = (int(x) for x in m.groups())
                    return round(d + mi / 60 + se / 3600, 4)
                lat = _dms(row[9]) if len(row) > 9 else None
                lon = _dms(row[11]) if len(row) > 11 else None
                location = row[13] if len(row) > 13 else ""
                developer = row[7] if len(row) > 7 else ""
                river = row[3] if len(row) > 3 else ""
                out.append({
                    "name": name,
                    "capacity_mw": cap,
                    "river": river,
                    "developer": developer,
                    "location": location,
                    "lat": lat, "lon": lon,
                })
            return out

        hydro = _parse(hydro_html, min_mw=0.5)
        solar = _parse(solar_html, min_mw=0.05)

        return {
            "vintage": "DoED operating-plants lists (snapshot)",
            "_files": ["hydro.html", "solar.html"],
            "hydro": hydro,
            "solar": solar,
        }
