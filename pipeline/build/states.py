"""Provinces: one row per Nepal province (ADM1, 7 rows), with real figures and a label anchor.

Populations, areas and literacy come from CBS 2021. GDP is the Gross Provincial Product
(NSO 2022/23) converted to USD. The frontend loads this file as states.json for schema
compatibility; it is the Nepal provinces.
"""

from __future__ import annotations

import math
from collections import deque

from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web
from .yields import (NATION_EMPLOYED, NATION_HOME_VALUE, NATION_MEDIAN_RENT,
                     NATIONAL_EMPLOYMENT_RATE, PROVINCE_POP_2011, PROVINCES, UNEMP_BY_PROV,
                     YIELDS, home_value_for_city, income_per_hh, province_yields)

REQUIRES = ["_world", "nepal_ocha_boundaries"]
PRODUCES = ["states.json"]

MIN_LABEL_KM, MAX_LABEL_KM = 20.0, 60.0


def label_anchor(grid: HexGrid, owner: list[int], s: int, name: str) -> dict | None:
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
    # Nepal provinces vary in shape; pick a label size that fits the province's own extent along
    # the label's horizontal axis so long names (Sudurpashchim 13 chars) don't overflow.
    pts_list = list(pts.values())
    xs = [p[0] for p in pts_list]
    ys = [p[1] for p in pts_list]
    span_x = max(xs) - min(xs) + 2 * grid.radius
    span_y = max(ys) - min(ys) + 2 * grid.radius
    # Character width is ~0.78 ems; leave some margin so the label stays inside the province.
    fit_width = 0.75 * span_x / max(len(name) * 0.78, 1)
    fit_height = 0.4 * span_y
    size = max(MIN_LABEL_KM, min(MAX_LABEL_KM, fit_width, fit_height))
    return {"x": round(px, 1), "y": round(py, 1), "angle": 0.0, "size": round(size, 1)}


# Narrow provinces whose pole-of-inaccessibility stacks right under a neighbour's label;
# nudge the label by (dx_km, dy_km) in map coordinates.
LABEL_NUDGE_KM = {"2": (-40, 20)}  # Madhesh: slide west + further south into the Terai strip


def _nudge(label, code):
    if not label or code not in LABEL_NUDGE_KM:
        return label
    dx, dy = LABEL_NUDGE_KM[code]
    return {**label, "x": round(label["x"] + dx, 1), "y": round(label["y"] + dy, 1)}


def build() -> None:
    world = load_interim("_world")
    gadm = load_interim("nepal_ocha_boundaries")
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    names = {p["code"]: p for p in gadm["provinces"]}

    states = []
    for i, code in enumerate(world["states"]):
        meta = names.get(code, {"name": code, "gid": None})
        rec = PROVINCES.get(code)
        pop = rec["pop"] if rec else None
        emp = round(pop * NATIONAL_EMPLOYMENT_RATE) if pop else None
        y = province_yields(code)
        abbr_map = {"1": "KO", "2": "MD", "3": "BA", "4": "GA", "5": "LU", "6": "KA", "7": "SW"}
        states.append({
            "fips": code,
            "abbr": abbr_map.get(code, code),
            "name": meta["name"],
            "gid": meta.get("gid"),
            "population": pop,
            "employed": emp,
            "area_km2": rec["area_km2"] if rec else None,
            "density": round(pop / rec["area_km2"], 1) if rec and pop else None,
            "literacy": rec["literacy"] if rec else None,
            "yields": y,
            "jobs": {},
            "median_income": income_per_hh(code),
            "median_rent": NATION_MEDIAN_RENT if rec else None,
            "home_value": NATION_HOME_VALUE if rec else None,
            "unemployment": UNEMP_BY_PROV.get(code),
            "rent_burden": (NATION_MEDIAN_RENT * 12 / income_per_hh(code))
                           if income_per_hh(code) else None,
            "gdp": y.get("gold"),
            "gdp_per_capita": round(y["gold"] / pop) if pop and y.get("gold") else None,
            "gdp_year": 2023,
            "gdp_by_industry": None,
            "growth": round(pop / PROVINCE_POP_2011[code] - 1, 4) if pop and code in PROVINCE_POP_2011 else None,
            "growth_years": [2011, 2021] if code in PROVINCE_POP_2011 else None,
            "ranks": {},
            "label": _nudge(label_anchor(grid, owner, i, meta["name"]), code),
            "land": None,
            "energy": None,
        })
    for y in YIELDS:
        key = y["key"]
        ranked = sorted((s for s in states if s["yields"][key] is not None), key=lambda s: -s["yields"][key])
        for r, s in enumerate(ranked, 1):
            s["ranks"][key] = r
        for s in states:
            s["ranks"].setdefault(key, None)
    write_web("states.json", states)
    print(f"    {len(states)} provinces; national employed ≈ {NATION_EMPLOYED:,}")
