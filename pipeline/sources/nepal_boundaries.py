"""Nepal administrative boundaries from geoBoundaries (gbOpen release).

geoBoundaries (UCSB / wmgeolab) is an academic open dataset of current global admin
units. It reflects Nepal's 2015 constitution: 7 provinces (ADM1) and 77 districts
(ADM2). Distributed as GeoJSON under a non-restrictive attribution license, pinned
here to the gbOpen release.

Fallbacks for province code: geoBoundaries carries each province's name but not a
stable 1..7 code; we assign codes from the canonical list below.
"""

from __future__ import annotations

from ..core.geo import Shape, ShapeIndex, geojson_rings, load_geojson
from ..core.source import Source, SourceInfo

# geoBoundaries labels provinces 1 and 2 by number; the current constitutional names are
# Koshi (2023) and Madhesh. Keep a canonical display-name map.
CANONICAL_NAMES = {"1": "Koshi", "2": "Madhesh", "3": "Bagmati",
                   "4": "Gandaki", "5": "Lumbini", "6": "Karnali",
                   # Province 7's full name is Sudurpashchim ("Far West"); we show the shorter
                   # form so its label fits inside the province on the map.
                   "7": "Sudur"}

# media.githubusercontent.com resolves git-lfs pointers to the actual file content; the plain
# raw.githubusercontent.com URL returns the LFS pointer text, which is not valid GeoJSON.
BASE = "https://media.githubusercontent.com/media/wmgeolab/geoBoundaries/main/releaseData/gbOpen/NPL"
PROVINCES_FILE = "geoBoundaries-NPL-ADM1.geojson"
DISTRICTS_FILE = "geoBoundaries-NPL-ADM2.geojson"

# geoBoundaries gbOpen (NPL) ships 75 ADM2 features; two polygons are duplicated with
# the wrong shapeName, and another two carry a name that identifies a neighbouring
# district. Fix them by stable shapeID, verified against the polygon centroid against
# authoritative district centroids (CBS 2021 + NEHRC maps).
RENAME_BY_GID = {
    # "Bara" centred at 84.73, 27.27 is actually Parsa (Birgunj area).
    "79688334B59716070388160": "Parsa",
    # "Saptari" centred at 86.40, 26.75 is actually Siraha.
    "79688334B4946100078623": "Siraha",
    # "Jajarkot" centred at 81.71, 28.91 is actually Dailekh in central Karnali.
    "79688334B23259783147235": "Dailekh",
    # "Nawalapur" centred at 83.37, 27.60 is actually Rupandehi (Butwal / Bhairahawa).
    "79688334B17767934844471": "Rupandehi",
}

# Common misspellings in the source's shapeName field, mapped to the CBS spelling.
NAME_FIXES = {
    "Baijura":           "Bajura",
    "Dadeidhura":        "Dadeldhura",
    "Kabherepalanchok":  "Kavrepalanchok",
    "Synagja":           "Syangja",
    "Tanahu":            "Tanahun",
    "Chitawan":          "Chitawan",   # keep (CBS also uses this)
    "Dhanusha":          "Dhanusa",
    "Kapilbastu":        "Kapilvastu",
    "Makawanpur":        "Makwanpur",
    "Nawalparasi":       "Nawalparasi",  # unchanged; the one true Nawalparasi (West)
}


# Canonical province numbering from Nepal's 2015 constitution (names vary by dataset).
PROVINCE_CODES = {
    "koshi": "1", "province no. 1": "1", "province 1": "1",
    "madhesh": "2", "madhesh pradesh": "2", "province no. 2": "2", "province 2": "2",
    "bagmati": "3", "bagmati pradesh": "3", "province no. 3": "3", "province 3": "3",
    "gandaki": "4", "gandaki pradesh": "4", "province no. 4": "4", "province 4": "4",
    "lumbini": "5", "lumbini pradesh": "5", "province no. 5": "5", "province 5": "5",
    "karnali": "6", "karnali pradesh": "6", "province no. 6": "6", "province 6": "6",
    "sudurpashchim": "7", "sudurpaschim": "7", "sudur paschim": "7", "sudur pashchim": "7",
    "far western": "7", "province no. 7": "7", "province 7": "7",
}


def _province_code(name: str) -> str:
    """Return 1..7 for a province name string; "?" if unknown."""
    key = (name or "").strip().lower()
    key = key.replace("province", "").strip()
    return PROVINCE_CODES.get(key) or PROVINCE_CODES.get(f"province {key}") or "?"


class NepalBoundaries(Source):
    info = SourceInfo(
        id="nepal_boundaries",
        title="Nepal provinces and districts (geoBoundaries gbOpen)",
        publisher="geoBoundaries (UCSB / wmgeolab)",
        homepage="https://www.geoboundaries.org/",
        license="Open: redistributable with attribution (see geoboundaries.org/license).",
        description="Province (ADM1, 7 features) and district (ADM2, 77 features) outlines for the "
        "Federal Democratic Republic of Nepal as of the 2015 constitution. Used to decide which "
        "province and district each hex belongs to and to draw their borders.",
        used_for=["Map: Nepal borders", "Province borders", "District lookup for lenses"],
    )

    FILES = [PROVINCES_FILE, DISTRICTS_FILE]

    def fetch(self, force=False):
        for name in self.FILES:
            self.download(f"{BASE}/ADM1/{name}" if "ADM1" in name else f"{BASE}/ADM2/{name}", name, force=force)

    def process(self):
        provinces = []
        for f in load_geojson(self.raw_dir / PROVINCES_FILE):
            p = f["properties"]
            raw = p.get("shapeName") or p.get("ADM1_EN") or p.get("name") or ""
            code = _province_code(raw)
            provinces.append({
                "code": code,
                "gid": p.get("shapeID") or p.get("shapeISO") or raw,
                "name": CANONICAL_NAMES.get(code, raw),
                "raw_name": raw,
                "rings": geojson_rings(f["geometry"]),
            })
        provinces.sort(key=lambda p: (p["code"] == "?", p["code"]))
        # geoBoundaries ADM2 does not carry the parent province, so assign it spatially: a
        # district's first-ring centroid is used to locate it inside a province polygon.
        prov_shapes = [Shape(p["rings"]) for p in provinces]
        prov_index = ShapeIndex(prov_shapes, cell_km=2.0)
        districts = []
        for f in load_geojson(self.raw_dir / DISTRICTS_FILE):
            p = f["properties"]
            gid = p.get("shapeID") or ""
            name = p.get("shapeName") or p.get("ADM2_EN") or p.get("name") or ""
            # Apply the gid-based correction first (overrides duplicated / mislabelled names),
            # then normalise to the CBS spelling.
            name = RENAME_BY_GID.get(gid, name)
            name = NAME_FIXES.get(name, name)
            rings = geojson_rings(f["geometry"])
            prov_code = "?"
            prov_name = None
            if rings:
                # centroid of the first (outer) ring in lon/lat
                pts = rings[0]
                cx = sum(x for x, _ in pts) / len(pts)
                cy = sum(y for _, y in pts) / len(pts)
                k = prov_index.locate(cx, cy)
                if k >= 0:
                    prov_code = provinces[k]["code"]
                    prov_name = provinces[k]["name"]
            districts.append({
                "gid": gid or name,
                "code": p.get("shapeISO") or name,
                "name": name,
                "province_code": prov_code,
                "province_name": prov_name,
                "rings": rings,
            })
        return {
            "vintage": "geoBoundaries gbOpen (NPL, current release)",
            "_files": self.FILES,
            "provinces": provinces,
            "districts": districts,
        }
