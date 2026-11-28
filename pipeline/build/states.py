"""Provinces: one row per Nepal province (ADM1, 7 rows), with a yield profile and a label anchor.

The frontend loads this file as states.json for schema compatibility; it is the Nepal provinces.
A later pass will replace the walking-skeleton totals with CBS Nepal 2021 figures.
"""

from __future__ import annotations

import math
from collections import deque

from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web
from .yields import YIELDS, province_yields

REQUIRES = ["_world", "nepal_boundaries"]
PRODUCES = ["states.json"]

# CBS Nepal 2021 census by province (population).
PROVINCE_POP = {
    "1": 4_961_412,  # Koshi
    "2": 6_114_600,  # Madhesh
    "3": 6_084_042,  # Bagmati
    "4": 2_479_745,  # Gandaki
    "5": 5_124_225,  # Lumbini
    "6": 1_694_889,  # Karnali
    "7": 2_711_270,  # Sudurpashchim
}

MIN_LABEL_KM, MAX_LABEL_KM = 14.0, 110.0


def label_anchor(grid: HexGrid, owner: list[int], s: int, name: str) -> dict | None:
    """Pole of inaccessibility for the province's hex footprint; returns {x, y, angle, size}."""
    cells = [i for i, o in enumerate(owner) if o == s]
    if not cells:
        return None
    dist = {}
    queue = deque()
    for c in cells:
        nb = grid.neighbours(c)
        if len(nb) < 6 or any(owner[n] != s for n in nb):
            dist[c] = 0
            queue.append(c)
    while queue:
        c = queue.popleft()
        for n in grid.neighbours(c):
            if owner[n] == s and n not in dist:
                dist[n] = dist[c] + 1
                queue.append(n)
    far = max(dist.values()) if dist else 0
    pts = {c: grid.center(*grid.col_row(c)) for c in cells}
    # pick the deepest hex, ties broken by proximity to centroid
    mx = sum(p[0] for p in pts.values()) / len(cells)
    my = sum(p[1] for p in pts.values()) / len(cells)
    best = None
    for c in cells:
        if dist[c] < far:
            continue
        score = -math.hypot(pts[c][0] - mx, pts[c][1] - my)
        if best is None or score > best[0]:
            best = (score, c)
    pole = best[1]
    px, py = pts[pole]
    # Suggested font height: a bit smaller than the hex radius × a factor depending on name length.
    size = max(MIN_LABEL_KM, min(MAX_LABEL_KM, grid.radius * 3.5 / max(len(name), 4)))
    return {"x": round(px, 1), "y": round(py, 1), "angle": 0.0, "size": round(size, 1)}


def build() -> None:
    world = load_interim("_world")
    gadm = load_interim("nepal_boundaries")
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    names = {p["code"]: p for p in gadm["provinces"]}

    states = []
    for i, code in enumerate(world["states"]):
        meta = names.get(code, {"name": code, "gid": None})
        pop = PROVINCE_POP.get(code, 0)
        y = province_yields(pop) if pop else {k["key"]: None for k in YIELDS}
        states.append({
            "fips": code,
            "abbr": code,          # single-digit province id (1..7); the UI expects an "abbr" field
            "name": meta["name"],
            "gid": meta.get("gid"),
            "population": pop or None,
            "employed": round(pop * 0.243) if pop else None,
            "yields": y,
            "jobs": {},
            "median_income": None,
            "median_rent": None,
            "home_value": None,
            "unemployment": None,
            "rent_burden": None,
            "gdp": y.get("gold"),
            "gdp_year": 2023,
            "gdp_by_industry": None,
            "growth": None,
            "growth_years": None,
            "ranks": {},
            "label": label_anchor(grid, owner, i, meta["name"]),
            "land": None,
            "energy": None,
        })
    # ranks by yield (1 = largest)
    for y in YIELDS:
        key = y["key"]
        ranked = sorted((s for s in states if s["yields"][key] is not None), key=lambda s: -s["yields"][key])
        for r, s in enumerate(ranked, 1):
            s["ranks"][key] = r
        for s in states:
            s["ranks"].setdefault(key, None)
    write_web("states.json", states)
    no_label = [s["name"] for s in states if not s["label"]]
    print(f"    {len(states)} provinces" + (f"; no hexes (no label anchor): {', '.join(no_label)}" if no_label else ""))
