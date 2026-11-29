"""Nepal administrative boundaries from UN OCHA Common Operational Datasets.

OCHA's COD-AB release for Nepal carries the Survey Department of Nepal's authoritative
boundaries at three levels:
 - ADM1: 7 provinces
 - ADM2: 77 districts  (vs geoBoundaries' 75 — includes Jajarkot + Nawalpur)
 - ADM3: 753 local levels (gaunpalika / nagarpalika / rural municipality / metro / sub-metro)

Published under CC BY IGO. Pinned to the current COD-AB release (validity 2024-03-14).

The source ships as a single GeoJSON zip (~60 MB) with three member files, one per level.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from ..core.geo import Shape, ShapeIndex, geojson_rings, load_geojson
from ..core.source import Source, SourceInfo

OCHA_URL = ("https://data.humdata.org/dataset/07db728a-4f0f-4e98-8eb0-8fa9df61f01c/"
            "resource/dea34e50-37d5-4e36-98ae-2b7b1b4c43de/download/"
            "npl_admin_boundaries.geojson.zip")

ZIP_FILE = "npl_admin_boundaries.geojson.zip"

# OCHA ADM1 ships English province names; map to our canonical short labels.
CANONICAL_NAMES = {"1": "Koshi", "2": "Madhesh", "3": "Bagmati", "4": "Gandaki",
                   "5": "Lumbini", "6": "Karnali", "7": "Sudur"}

# Province name → 1..7 code (OCHA English spellings + variants).
PROVINCE_CODES = {
    "koshi": "1", "province 1": "1", "province no. 1": "1", "koshi pradesh": "1",
    "madhesh": "2", "madhesh pradesh": "2", "province 2": "2", "province no. 2": "2",
    "bagmati": "3", "bagmati pradesh": "3", "province 3": "3", "province no. 3": "3",
    "gandaki": "4", "gandaki pradesh": "4", "province 4": "4", "province no. 4": "4",
    "lumbini": "5", "lumbini pradesh": "5", "province 5": "5", "province no. 5": "5",
    "karnali": "6", "karnali pradesh": "6", "province 6": "6", "province no. 6": "6",
    "sudurpashchim": "7", "sudurpaschim": "7", "sudur paschim": "7",
    "sudur pashchim": "7", "far western": "7",
    "province 7": "7", "province no. 7": "7",
}


def _province_code(name: str) -> str:
    key = (name or "").strip().lower()
    return PROVINCE_CODES.get(key, "?")


def _extract(zip_path: Path, out_dir: Path) -> list[str]:
    """Extract every member of the zip into out_dir; return the list of .geojson paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    geojsons = []
    with zipfile.ZipFile(zip_path) as zf:
        for member in zf.namelist():
            if member.endswith("/"):
                continue
            target = out_dir / Path(member).name
            with zf.open(member) as src, open(target, "wb") as dst:
                dst.write(src.read())
            if target.name.endswith(".geojson"):
                geojsons.append(target.name)
    return geojsons


class NepalOchaBoundaries(Source):
    info = SourceInfo(
        id="nepal_ocha_boundaries",
        title="Nepal administrative boundaries (OCHA COD-AB)",
        publisher="UN OCHA (from Nepal Survey Department)",
        homepage="https://data.humdata.org/dataset/cod-ab-npl",
        license="CC BY IGO (© UN OCHA / Survey Department of Nepal).",
        description=(
            "Common Operational Dataset of Nepal's administrative boundaries: 7 provinces "
            "(ADM1), 77 districts (ADM2), 753 local levels (ADM3 — metro, sub-metro, "
            "municipality, rural municipality). Published by the Survey Department of Nepal "
            "and released through OCHA."
        ),
        used_for=[
            "Map: province borders",
            "District lookup for lenses",
            "Local-level lookup for ward-free summaries",
        ],
    )

    def fetch(self, force=False):
        self.download(OCHA_URL, ZIP_FILE, force=force, expect_binary=True)

    def process(self):
        zip_path = self.raw_dir / ZIP_FILE
        extracted_dir = self.raw_dir / "extracted"
        geojsons = _extract(zip_path, extracted_dir)

        # OCHA ships npl_admin{level}.geojson (and an "_em" emergency variant we skip).
        def _find(level: int) -> Path:
            target = f"npl_admin{level}.geojson"
            for g in geojsons:
                if g.lower() == target:
                    return extracted_dir / g
            raise FileNotFoundError(f"{target} not in {geojsons}")

        provinces_path = _find(1)
        districts_path = _find(2)
        locals_path = _find(3)

        # --- provinces ------------------------------------------------------------
        provinces = []
        for f in load_geojson(provinces_path):
            p = f["properties"]
            raw = (p.get("adm1_name") or p.get("ADM1_EN") or p.get("admin1Name")
                   or p.get("shapeName") or p.get("name") or "")
            pcode = (p.get("adm1_pcode") or p.get("ADM1_PCODE")
                     or p.get("admin1Pcode") or "").strip()
            # OCHA pcodes look like "NP01".."NP07" — the last 1-2 digits are 1..7.
            code = "?"
            if pcode.startswith("NP") and pcode[2:].isdigit():
                code = str(int(pcode[2:]))
            if code == "?":
                code = _province_code(raw)
            provinces.append({
                "code": code,
                "gid": pcode or raw,
                "name": CANONICAL_NAMES.get(code, raw),
                "raw_name": raw,
                "rings": geojson_rings(f["geometry"]),
            })
        provinces.sort(key=lambda p: (p["code"] == "?", p["code"]))

        prov_shapes = [Shape(p["rings"]) for p in provinces]
        prov_index = ShapeIndex(prov_shapes, cell_km=2.0)

        def _assign_province(rings) -> tuple[str, str | None]:
            if not rings:
                return "?", None
            pts = rings[0]
            cx = sum(x for x, _ in pts) / len(pts)
            cy = sum(y for _, y in pts) / len(pts)
            k = prov_index.locate(cx, cy)
            if k >= 0:
                return provinces[k]["code"], provinces[k]["name"]
            return "?", None

        # --- districts ------------------------------------------------------------
        districts = []
        for f in load_geojson(districts_path):
            p = f["properties"]
            name = (p.get("adm2_name") or p.get("ADM2_EN") or p.get("admin2Name")
                    or p.get("shapeName") or "").strip()
            pcode = (p.get("adm2_pcode") or p.get("ADM2_PCODE")
                     or p.get("admin2Pcode") or "").strip()
            parent = (p.get("adm1_pcode") or p.get("ADM1_PCODE")
                      or p.get("admin1Pcode") or "").strip()
            rings = geojson_rings(f["geometry"])
            prov_code = "?"
            prov_name = None
            if parent.startswith("NP") and parent[2:].isdigit():
                prov_code = str(int(parent[2:]))
                prov_name = CANONICAL_NAMES.get(prov_code)
            if prov_code == "?":
                prov_code, prov_name = _assign_province(rings)
            districts.append({
                "gid": pcode or name,
                "code": pcode or name,
                "name": name,
                "province_code": prov_code,
                "province_name": prov_name,
                "rings": rings,
            })

        # --- local levels (753) ---------------------------------------------------
        locals_ = []
        for f in load_geojson(locals_path):
            p = f["properties"]
            name = (p.get("adm3_name") or p.get("ADM3_EN") or p.get("admin3Name")
                    or p.get("shapeName") or "").strip()
            pcode = (p.get("adm3_pcode") or p.get("ADM3_PCODE")
                     or p.get("admin3Pcode") or "").strip()
            d_pcode = (p.get("adm2_pcode") or p.get("ADM2_PCODE")
                       or p.get("admin2Pcode") or "").strip()
            pr_pcode = (p.get("adm1_pcode") or p.get("ADM1_PCODE")
                        or p.get("admin1Pcode") or "").strip()
            # OCHA tags local-level type in adm3_type or similar; preserve what is there.
            kind = (p.get("adm3_type") or p.get("type_3")
                    or p.get("ADM3_TYPE") or p.get("admin3Type") or "").strip()
            rings = geojson_rings(f["geometry"])
            prov_code = "?"
            if pr_pcode.startswith("NP") and pr_pcode[2:].isdigit():
                prov_code = str(int(pr_pcode[2:]))
            locals_.append({
                "gid": pcode or name,
                "code": pcode or name,
                "name": name,
                "kind": kind,
                "district_code": d_pcode,
                "province_code": prov_code,
                "rings": rings,
            })

        return {
            "vintage": "OCHA COD-AB Nepal (validity 2024-03-14)",
            "_files": [ZIP_FILE],
            "provinces": provinces,
            "districts": districts,
            "locals": locals_,
        }
