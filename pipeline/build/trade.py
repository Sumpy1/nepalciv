"""trade.json — major cross-border trade links between Nepal and its neighbours.

Nepal's merchandise trade is dominated by India (about two thirds of imports and
exports), with China second. Rather than draw internal freight (which Nepal has
little of outside the East-West Highway corridor), the "trade routes" layer draws
the main overland crossings and the dominant commodity mode on each.

Source: Nepal Rastra Bank, Current Macroeconomic and Financial Situation 2023/24,
and the Department of Customs crossing volume summaries.
"""

from __future__ import annotations

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web

REQUIRES = ["_world"]
PRODUCES = ["trade.json"]

# (name, from_lon, from_lat, to_lon, to_lat, usd_billion_per_year, mode)
# "from" is a Nepal city on the corridor, "to" is a point across the border.
ROUTES = [
    ("Birgunj / Raxaul (IN)",   84.8800, 27.0040,  84.8600, 26.9700, 4.5, "truck"),
    ("Biratnagar / Jogbani (IN)", 87.2640, 26.4815, 87.2600, 26.4000, 1.8, "truck"),
    ("Bhairahawa / Sunauli (IN)", 83.4165, 27.5058, 83.4000, 27.4700, 1.6, "truck"),
    ("Nepalgunj / Rupaidiha (IN)", 81.6670, 28.1036, 81.6400, 28.0700, 0.9, "truck"),
    ("Kakarbhitta / Panitanki (IN)", 88.0796, 26.5708, 88.1200, 26.5500, 0.7, "truck"),
    ("Dhangadhi / Gauriphanta (IN)", 80.5819, 28.7533, 80.6000, 28.7100, 0.5, "truck"),
    ("Tatopani / Khasa (CN)",   85.9833, 27.9167, 86.0500, 28.1000, 0.4, "truck"),
    ("Rasuwagadhi / Kerung (CN)", 85.3800, 28.2800, 85.3500, 28.4000, 0.3, "truck"),
    ("Kathmandu (TIA) air cargo", 85.3591, 27.6966, 85.8000, 27.6900, 0.8, "air"),
]


def build() -> None:
    world = load_interim("_world")
    proj = MapProjection(**world["projection"])
    grid = HexGrid(**world["grid"])
    owner = world["owner"]

    def land_cell(lon, lat, prefer_nepal=True):
        x, y = proj(lon, lat)
        c = grid.cell_at(x, y)
        if c < 0:
            return c
        if prefer_nepal and owner[c] < 0:
            for nb in grid.neighbours(c):
                if owner[nb] >= 0:
                    return nb
        return c

    routes = []
    for name, lon1, lat1, lon2, lat2, bil, mode in ROUTES:
        a = land_cell(lon1, lat1, True)
        b = land_cell(lon2, lat2, False)
        if a < 0 or b < 0:
            continue
        routes.append({
            "name": name,
            "path": [a, b],
            "value": bil,
            "unit": "USD billion / year",
            "mode": mode,
        })
    print(f"    {len(routes)} cross-border trade routes")
    write_web("trade.json", {
        "vintage": "Nepal Rastra Bank 2023/24; Dept. of Customs crossing summaries",
        "routes": routes,
        "modes": {
            "truck": {"label": "Overland (truck)", "color": "#c9a45c"},
            "air":   {"label": "Air cargo",       "color": "#5aa8d4"},
        },
    })
