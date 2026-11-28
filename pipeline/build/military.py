"""military.json — Nepal Army division headquarters and corps corps HQs.

Nepal Army divides the country into 8 Division Commands, each headquartered at
a historic cantonment. Coordinates are approximate (publicly listed cantonment
towns). This file lets the frontend's Military map layer show forts on the
divisional HQ hexes. Sources: Nepal Army web site listing of divisional areas
of responsibility; press reports.
"""

from __future__ import annotations

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web

REQUIRES = ["_world"]
PRODUCES = ["military.json"]

# (name, cantonment town, lon, lat, tier)
DIVISIONS = [
    ("Valley Division HQ",        "Kathmandu",   85.3240, 27.7172, 1),
    ("Eastern Division HQ",       "Itahari",     87.2800, 26.6600, 2),
    ("Mid-Eastern Division HQ",   "Birgunj",     84.8800, 27.0040, 2),
    ("Central Division HQ",       "Bharatpur",   84.4294, 27.6781, 2),
    ("Mid-Western Division HQ",   "Butwal",      83.4480, 27.7000, 2),
    ("Western Division HQ",       "Pokhara",     83.9857, 28.1909, 2),
    ("No. 1 Brigade",             "Surkhet",     81.6361, 28.5860, 3),
    ("Far-Western Division HQ",   "Dhangadhi",   80.5819, 28.7533, 2),
    ("Mountain Warfare Training", "Jomsom",      83.7230, 28.7822, 3),
]


def snap(grid, owner, proj, lon, lat):
    x, y = proj(lon, lat)
    c = grid.cell_at(x, y)
    if c < 0:
        return c, round(x, 1), round(y, 1)
    if owner[c] >= 0:
        return c, round(x, 1), round(y, 1)
    for nb in grid.neighbours(c):
        if owner[nb] >= 0:
            return nb, round(x, 1), round(y, 1)
    return c, round(x, 1), round(y, 1)


def build() -> None:
    world = load_interim("_world")
    proj = MapProjection(**world["projection"])
    grid = HexGrid(**world["grid"])
    owner = world["owner"]

    installations = []
    for name, town, lon, lat, tier in DIVISIONS:
        c, x, y = snap(grid, owner, proj, lon, lat)
        if c < 0:
            continue
        installations.append({
            "name": name, "city": town, "component": "army",
            "tier": tier, "status": "act", "cell": c, "x": x, "y": y,
        })
    print(f"    {len(installations)} Nepal Army installations")
    write_web("military.json", {
        "vintage": "Nepal Army public listings; press reports",
        "installations": installations,
        "ranges": [],
        "rules": {
            "tier": "1 = Valley Division HQ (national capital); 2 = regional Division HQ; 3 = brigade or specialist formation.",
        },
    })
