"""Nepal rail lines from OpenStreetMap (HOT export).

A tiny zip (~30 KB) carrying every railway linestring OpenStreetMap has for Nepal
— the Janakpur – Jayanagar MG line plus the Mechi–Mahakali eastern-west alignment
survey tracks. We extract the raw coordinates only.
"""

from __future__ import annotations

import io
import json
import zipfile

from ..core.source import Source, SourceInfo

RAIL_URL = ("https://production-raw-data-api.s3.amazonaws.com/ISO3/NPL/railways/"
            "hotosm_npl_railways_osm_geojson.zip")
FILE = "hotosm_npl_railways.zip"


class NepalOsm(Source):
    info = SourceInfo(
        id="nepal_osm",
        title="Nepal railways (OpenStreetMap, HOT export)",
        publisher="OpenStreetMap contributors (HOT export)",
        homepage="https://data.humdata.org/dataset/hotosm_npl_railways",
        license="ODbL 1.0 (© OpenStreetMap contributors)",
        description=(
            "OpenStreetMap railway linestrings for Nepal — the operational Jaynagar – "
            "Kurtha broad-gauge line plus every piece of survey or demolished railway "
            "contributors have mapped."
        ),
        used_for=["Rail layer on the map"],
    )

    def fetch(self, force=False):
        self.download(RAIL_URL, FILE, force=force, expect_binary=True)

    def process(self):
        rails = []
        with zipfile.ZipFile(self.raw_dir / FILE) as zf:
            for member in zf.namelist():
                if not member.endswith(".geojson"):
                    continue
                gj = json.loads(zf.read(member))
                for f in gj.get("features", []):
                    g = f.get("geometry") or {}
                    if g.get("type") not in ("LineString", "MultiLineString"):
                        continue
                    coords = g["coordinates"] if g["type"] == "LineString" else \
                             [p for seg in g["coordinates"] for p in seg]
                    if coords:
                        rails.append({
                            "name": (f.get("properties") or {}).get("name") or "",
                            "coords": [[round(x, 5), round(y, 5)] for x, y in coords],
                        })
        return {
            "vintage": "OpenStreetMap via HOT export (snapshot)",
            "_files": [FILE],
            "rail_lines": rails,
        }
