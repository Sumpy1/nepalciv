"""Nepal rivers from OpenStreetMap (HOT export).

A big GeoJSON zip (~60 MB) of every OSM `waterway=*` linestring in Nepal. We keep
only `waterway=river` with a name, merge touching pieces of the same river, and
drop anything shorter than 25 km. That trims ~30,000 rows to the ~50 rivers a
political-level map should carry.
"""

from __future__ import annotations

import io
import json
import math
import zipfile
from collections import defaultdict

from ..core.source import Source, SourceInfo

URL = ("https://production-raw-data-api.s3.amazonaws.com/ISO3/NPL/waterways/"
       "hotosm_npl_waterways_osm_geojson.zip")
FILE = "hotosm_npl_waterways.zip"

MIN_KM = 25.0
EARTH_KM = 111.0  # 1° ≈ 111 km (lat); for crude length math only

# Nepal rivers often appear with Devanagari names; map the big ones to the
# English form so labels on the map match sibling text (CBS, maps in English).
NAME_FIX = {
    "कर्णाली": "Karnali",
    "राप्ती नदी": "Rapti",
    "कालीगण्डकी नदी": "Kali Gandaki",
    "कालीगण्डकी": "Kali Gandaki",
    "कमला नदि": "Kamala",
    "कमला नदी": "Kamala",
    "अरुण नदी": "Arun",
    "दुधकोशी नदी": "Dudh Koshi",
    "त्रिशुली नदी": "Trishuli",
    "माडी नदी": "Madi",
    "बागमती नदी": "Bagmati",
    "सुनकोशी": "Sun Koshi",
    "कोशी": "Koshi",
    "सेती": "Seti",
    "भेरी": "Bheri",
    "महाकाली": "Mahakali",
    "तमोर": "Tamor",
    "मर्स्याङ्दी": "Marsyangdi",
    "Bagmati River (बागमती नदी)": "Bagmati",
    "Seti Nadi": "Seti",
    "Tamor Nadi": "Tamor",
    "Tila Nadi": "Tila",
    "Parmān Nadi": "Parman",
}


def _clean_name(raw: str) -> str:
    if raw in NAME_FIX:
        return NAME_FIX[raw]
    # Strip trailing Nepali river noun words and romanise common suffixes.
    for suf in (" नदी", " नदि", " खोला", " Nadi", " River", " khola", " Khola"):
        if raw.endswith(suf):
            raw = raw[: -len(suf)].strip()
            break
    return raw


def _linestring_coords(geom: dict) -> list[list[tuple[float, float]]]:
    t = geom.get("type")
    if t == "LineString":
        return [[(float(x), float(y)) for x, y in geom["coordinates"]]]
    if t == "MultiLineString":
        return [[(float(x), float(y)) for x, y in seg] for seg in geom["coordinates"]]
    return []


def _length_km(pts: list[tuple[float, float]]) -> float:
    if len(pts) < 2:
        return 0.0
    tot = 0.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        # Haversine would be overkill at Nepal's extent; equirectangular is within 1%.
        meanlat = math.radians((y1 + y2) / 2)
        dx = (x2 - x1) * math.cos(meanlat)
        dy = (y2 - y1)
        tot += math.hypot(dx, dy) * EARTH_KM
    return tot


def _merge_endpoints(pieces: list[list[tuple[float, float]]],
                     tol: float = 0.002) -> list[list[tuple[float, float]]]:
    """Join pieces whose ends touch within `tol` degrees (~200 m)."""
    def _key(p):
        return (round(p[0] / tol), round(p[1] / tol))

    remaining = list(pieces)
    out: list[list[tuple[float, float]]] = []
    while remaining:
        head = remaining.pop()
        changed = True
        while changed:
            changed = False
            for i, other in enumerate(remaining):
                if _key(head[-1]) == _key(other[0]):
                    head = head + other[1:]; remaining.pop(i); changed = True; break
                if _key(head[-1]) == _key(other[-1]):
                    head = head + list(reversed(other[:-1])); remaining.pop(i); changed = True; break
                if _key(head[0]) == _key(other[-1]):
                    head = other + head[1:]; remaining.pop(i); changed = True; break
                if _key(head[0]) == _key(other[0]):
                    head = list(reversed(other[1:])) + head; remaining.pop(i); changed = True; break
        out.append(head)
    return out


class NepalOsmWaterways(Source):
    info = SourceInfo(
        id="nepal_osm_waterways",
        title="Nepal rivers (OpenStreetMap, HOT export)",
        publisher="OpenStreetMap contributors (HOT export)",
        homepage="https://data.humdata.org/dataset/hotosm_npl_waterways",
        license="ODbL 1.0 (© OpenStreetMap contributors)",
        description=(
            "OpenStreetMap waterways in Nepal (HOT export). We keep only `waterway=river` "
            "lines with a name, join touching segments of the same river, and drop any "
            "river shorter than 25 km, so the output is a readable headline set rather "
            "than every streamlet."
        ),
        used_for=["River layer on the map"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        zip_path = self.raw_dir / FILE
        rivers_by_name: dict[str, list[list[tuple[float, float]]]] = defaultdict(list)
        with zipfile.ZipFile(zip_path) as zf:
            for member in zf.namelist():
                if not member.endswith(".geojson"):
                    continue
                gj = json.loads(zf.read(member))
                for f in gj.get("features", []):
                    props = f.get("properties") or {}
                    if (props.get("waterway") or "").lower() != "river":
                        continue
                    name = (props.get("name:en") or props.get("name") or "").strip()
                    if not name:
                        continue
                    name = _clean_name(name)
                    for seg in _linestring_coords(f.get("geometry") or {}):
                        if seg:
                            rivers_by_name[name].append(seg)

        rivers = []
        for name, pieces in rivers_by_name.items():
            merged = _merge_endpoints(pieces)
            for piece in merged:
                km = _length_km(piece)
                if km < MIN_KM:
                    continue
                # Simplify: drop points that are within ~0.002° (~200 m) of the previous one.
                simple = [piece[0]]
                for p in piece[1:]:
                    if abs(p[0] - simple[-1][0]) + abs(p[1] - simple[-1][1]) >= 0.005:
                        simple.append(p)
                if simple[-1] != piece[-1]:
                    simple.append(piece[-1])
                if len(simple) < 2:
                    continue
                rivers.append({
                    "name": name,
                    "length_km": round(km, 1),
                    "coords": [[round(x, 5), round(y, 5)] for x, y in simple],
                })
        rivers.sort(key=lambda r: -r["length_km"])

        return {
            "vintage": "OpenStreetMap waterways via HOT export (snapshot)",
            "_files": [FILE],
            "rivers": rivers,
        }
