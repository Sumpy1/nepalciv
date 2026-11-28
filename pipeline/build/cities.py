"""Cities = populated places in Nepal from GeoNames, with a yield profile and a hex banner.

Each city keeps its true position (x, y) and gets one land cell for its banner.
Yields are proportional to population using the national shares in `yields.py`.
Also writes nation.json (national totals + yield metadata).
"""

from __future__ import annotations

import math

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web
from .yields import (GDP_INDUSTRIES, GDP_YEAR, INDUSTRIES, NATION_EMPLOYED, NATION_GDP_USD,
                     NATION_POP, NATIONAL_GROWTH_2011_2021, POP_2001, POP_2011, POP_2021,
                     PROVINCES, YIELDS, gdp_by_industry, nation_yields, province_yields)

REQUIRES = ["_world", "nepal_boundaries", "nepal_cities"]
PRODUCES = ["cities.json", "nation.json"]

PEERS = 5
RANK_KEYS = ["population", "gdp", "gdp_per_capita"] + [y["key"] for y in YIELDS]
CAPITAL_CODE = "KTM"  # city id prefix we never duplicate; the national capital is Kathmandu
CAPITAL_NAME = "Kathmandu"


def ring_search(grid: HexGrid, start: int, max_rings: int):
    seen = {start}
    frontier = [start]
    yield 0, start
    for ring in range(1, max_rings + 1):
        nxt = []
        for c in frontier:
            for n in grid.neighbours(c):
                if n not in seen:
                    seen.add(n)
                    nxt.append(n)
                    yield ring, n
        frontier = nxt


def nearest_land(grid: HexGrid, owner: list[int], cell: int, x: float, y: float, prov: int, max_rings=6):
    best = None
    found_ring = None
    for ring, c in ring_search(grid, cell, max_rings):
        if found_ring is not None and ring > found_ring + 1:
            break
        if owner[c] < 0:
            continue
        found_ring = ring if found_ring is None else found_ring
        cx, cy = grid.center(*grid.col_row(c))
        score = (owner[c] != prov, math.hypot(cx - x, cy - y))
        if best is None or score < best[0]:
            best = (score, c)
    return best[1] if best else -1


def free_cell(grid: HexGrid, owner, taken, cell: int, x: float, y: float, prov: int, max_rings=3):
    best = None
    for ring, c in ring_search(grid, cell, max_rings):
        if owner[c] < 0 or c in taken:
            continue
        cx, cy = grid.center(*grid.col_row(c))
        score = (owner[c] != prov, math.hypot(cx - x, cy - y))
        if best is None or score < best[0]:
            best = (score, c)
    return best[1] if best else None


def add_ranks(cities: list[dict]) -> None:
    def value(c, key):
        if key == "gdp_per_capita":
            return c["gdp"] / c["population"] if c.get("gdp") is not None and c.get("population") else None
        if key in ("population", "gdp"):
            return c.get(key)
        return c["yields"].get(key)

    for c in cities:
        c["ranks"] = {}
    for key in RANK_KEYS:
        have = [c for c in cities if value(c, key) is not None]
        have.sort(key=lambda c: -value(c, key))
        for r, c in enumerate(have, 1):
            c["ranks"][key] = r
        for c in cities:
            c["ranks"].setdefault(key, None)
    for i, c in enumerate(cities):
        if not c["population"]:
            c["peers"] = []
            continue
        lp = math.log(c["population"])
        near = sorted((abs(math.log(o["population"]) - lp), j)
                      for j, o in enumerate(cities) if j != i and o["population"])
        c["peers"] = [cities[j]["id"] for _, j in near[:PEERS]]


def build() -> None:
    world = load_interim("_world")
    gadm = load_interim("nepal_boundaries")
    places = load_interim("nepal_cities")["cities"]
    proj = MapProjection(**world["projection"])
    grid = HexGrid(**world["grid"])
    owner = world["owner"]

    province_by_code = {p["code"]: i for i, p in enumerate(gadm["provinces"])}
    province_pop_total = {}
    for p in places:
        province_pop_total[p["province_code"]] = province_pop_total.get(p["province_code"], 0) + (p["population"] or 0)

    # Each city's yields are its parent province's per-capita yields scaled by city population.
    # (NLFS 2017/18 sector shares are published by province, not by city; this makes city yields
    # consistent with the province totals the states file reports.)
    def city_yields(pop: int, prov_code: str) -> dict:
        p = PROVINCES.get(prov_code)
        if not pop or not p:
            return {k["key"]: None for k in YIELDS}
        prov_emp = round(p["pop"] * 0.243)
        if not prov_emp:
            return {k["key"]: None for k in YIELDS}
        pv = province_yields(prov_code)
        city_emp = round(pop * 0.243)
        return {
            "food":       round(pv["food"] * city_emp / prov_emp),
            "production": round(pv["production"] * city_emp / prov_emp),
            "gold":       round(pv["gold"] * pop / p["pop"]),       # GDP by population share
            "science":    round(pv["science"] * city_emp / prov_emp),
            "culture":    round(pv["culture"] * city_emp / prov_emp),
        }

    cities = []
    for p in places:
        x, y = proj(p["lon"], p["lat"])
        prov = province_by_code.get(p["province_code"], -1)
        y_mix = city_yields(p["population"] or 0, p["province_code"])
        cities.append({
            "id": p["id"],
            "name": p["name"],
            "full": p["name"],
            "states": [p["province_code"] or ""],
            "metro": False,
            "capital": p["name"] == CAPITAL_NAME,
            "x": round(x, 1),
            "y": round(y, 1),
            "cell": grid.cell_at(x, y),
            "population": p["population"] or None,
            "employed": round(p["population"] * 0.243) if p["population"] else None,
            "yields": y_mix,
            "jobs": {},
            "median_income": None,
            "median_rent": None,
            "home_value": None,
            "unemployment": None,
            "rent_burden": None,
            "gdp": y_mix.get("gold"),
            "gdp_year": GDP_YEAR,
            "growth": None,
            "growth_years": None,
            "counties": [],
            "footprint": [],
            "pop_series": None,
        })
    cities.sort(key=lambda c: -(c["population"] or 0))

    # Banner cells: one city per cell where possible (bigger cities first).
    taken: set[int] = set()
    snapped = []
    for c in cities:
        prov = province_by_code.get(c["states"][0], -1)
        cell = c["cell"]
        if cell < 0 or owner[cell] < 0:
            cell = nearest_land(grid, owner, max(cell, 0), c["x"], c["y"], prov)
            snapped.append(c["name"])
        if cell in taken:
            alt = free_cell(grid, owner, taken, cell, c["x"], c["y"], prov)
            if alt is not None:
                cell = alt
        taken.add(cell)
        c["cell"] = cell
        c["footprint"] = [cell]

    add_ranks(cities)

    nation = {
        "population": NATION_POP,
        "employed": NATION_EMPLOYED,
        "yields": nation_yields(),
        "jobs": {},
        "median_income": None,
        "median_rent": None,
        "home_value": None,
        "unemployment": None,
        "rent_burden": None,
        "gdp": round(NATION_GDP_USD),
        "gdp_year": GDP_YEAR,
        "gdp_by_industry": gdp_by_industry(),
        "growth": NATIONAL_GROWTH_2011_2021,
        "growth_years": [2011, 2021],
        "pop_series": {"2001": POP_2001, "2011": POP_2011, "2021": POP_2021},
    }

    print(f"    {len(cities)} cities; {len(snapped)} snapped onto land; capital: {CAPITAL_NAME}")
    write_web("cities.json", cities)
    write_web(
        "nation.json",
        {
            "vintage": "CBS 2021 census; NSO Nepal 2022/23 GPP",
            "year": GDP_YEAR,
            "gdp_vintage": "NSO Nepal Province Accounts, 2022/23 (converted at 132.5 NPR/USD)",
            "nation": nation,
            "yields": YIELDS,
            "industries": INDUSTRIES,
            "gdp_industries": GDP_INDUSTRIES,
        },
    )
