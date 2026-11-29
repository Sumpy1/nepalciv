"""ESA WorldCover 2021 v200 land-cover raster, tiles overlapping Nepal.

WorldCover is a 10 m global land-cover map published as COG GeoTIFFs. Nepal's
land spans eight 3° × 3° tiles (N24E084, N24E087, N27E078, N27E081, N27E084,
N27E087, N30E078, N30E081). Each tile is ~100 MB compressed; together ~800 MB.

Process samples the raster once per hex (using the /32 internal COG overview, so
each sample is a ~300 m window — plenty for a 5 km hex) and tallies the share of
each WorldCover class inside Nepal land.

Classes (v200):
  10  Tree cover            60  Bare / sparse vegetation
  20  Shrubland             70  Snow and ice
  30  Grassland             80  Permanent water bodies
  40  Cropland              90  Herbaceous wetland
  50  Built-up              95  Mangroves
                            100 Moss and lichen
"""

from __future__ import annotations

import base64
from pathlib import Path

from ..core.geotiff import read_cog_overview
from ..core.source import Source, SourceInfo

BASE = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map"

# Each tile name = NxxExxx where xx is the SW corner (south lat, west lon).
TILES = ["N24E084", "N24E087",
         "N27E078", "N27E081", "N27E084", "N27E087",
         "N30E078", "N30E081"]


def _tile_url(name: str) -> str:
    return f"{BASE}/ESA_WorldCover_10m_2021_v200_{name}_Map.tif"


class NepalWorldCover(Source):
    info = SourceInfo(
        id="nepal_worldcover",
        title="ESA WorldCover 2021 (Nepal tiles)",
        publisher="ESA WorldCover consortium (Sentinel-2 / Sentinel-1)",
        homepage="https://esa-worldcover.org/",
        license=("CC BY 4.0. © ESA WorldCover project 2021 / Contains modified "
                 "Copernicus Sentinel data processed by the ESA WorldCover consortium."),
        description=(
            "ESA WorldCover 2021 v200 — 10 m global land cover from Sentinel-2 and "
            "Sentinel-1, 11 classes. Nepal is covered by 8 GeoTIFF tiles; we read "
            "each tile's internal /32 overview (about 300 m per pixel) and tally "
            "class counts and bounding boxes."
        ),
        used_for=["Land-cover shares per hex (replaces ETOPO1-synthesised cover)"],
    )

    def fetch(self, force=False):
        for t in TILES:
            self.download(_tile_url(t), f"{t}.tif", force=force, expect_binary=True)

    def process(self):
        # For each tile, read the smallest internal overview and return its pixels
        # together with its geographic extent. The builder aggregates per hex.
        tiles_out = []
        for t in TILES:
            path = self.raw_dir / f"{t}.tif"
            if not path.exists():
                continue
            ov = read_cog_overview(path)
            tiles_out.append({
                "name": t,
                "west": ov["west"], "east": ov["east"],
                "south": ov["south"], "north": ov["north"],
                "width": ov["width"], "height": ov["height"],
                "pixel_lon": ov["pixel_lon"], "pixel_lat": ov["pixel_lat"],
                # Base64-encode the raw pixel bytes so the interim JSON stays small
                # (a 562×562 uint8 overview is ~420 KB of base64).
                "pixels_b64": base64.b64encode(ov["pixels"]).decode("ascii"),
            })

        return {
            "vintage": "ESA WorldCover 2021 v200",
            "_files": [f"{t}.tif" for t in TILES],
            "class_names": {
                10: "tree_cover", 20: "shrubland", 30: "grassland",
                40: "cropland", 50: "built_up", 60: "bare",
                70: "snow_ice", 80: "water", 90: "wetland",
                95: "mangrove", 100: "moss_lichen",
            },
            "tiles": tiles_out,
        }
