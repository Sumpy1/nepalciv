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
                     NATION_HOME_VALUE, NATION_MEDIAN_INCOME_USD, NATION_MEDIAN_RENT,
                     NATION_POP, NATIONAL_GROWTH_2011_2021, NATIONAL_POVERTY, NATIONAL_UNEMPLOYMENT,
                     POP_2001, POP_2011, POP_2021, PROVINCES, UNEMP_BY_PROV, YIELDS,
                     gdp_by_industry, home_value_for_city, income_per_hh, nation_yields,
                     province_yields)

REQUIRES = ["_world", "nepal_ocha_boundaries", "nepal_cities"]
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
    gadm = load_interim("nepal_ocha_boundaries")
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

    # Urban premium over the province per-capita mean: bigger cities get richer, cap at ~1.9×
    # Kathmandu's log(pop) sets the top. NLSS 2022/23 urban/rural gap is 1.54×; metro Kathmandu
    # premium over rural is well above that.
    def urban_multiplier(pop: int) -> float:
        if not pop:
            return 1.0
        return min(1.9, max(1.0, 0.6 + 0.09 * math.log(pop)))

    def city_income(pop: int, prov_code: str) -> int | None:
        base = income_per_hh(prov_code)
        if not base or not pop:
            return None
        return round(base * urban_multiplier(pop))

    def city_unemp(pop: int, prov_code: str) -> float | None:
        base = UNEMP_BY_PROV.get(prov_code)
        if base is None:
            return None
        # Large cities skew a bit higher (urban youth unemployment).
        return round(min(0.30, base * (1.0 + 0.04 * max(0, math.log((pop or 1) / 50_000)))), 3)

    cities = []
    for p in places:
        x, y = proj(p["lon"], p["lat"])
        prov = province_by_code.get(p["province_code"], -1)
        pop = p["population"] or 0
        y_mix = city_yields(pop, p["province_code"])
        inc = city_income(pop, p["province_code"])
        home = home_value_for_city(pop)
        rent = round(NATION_MEDIAN_RENT * urban_multiplier(pop))
        unemp = city_unemp(pop, p["province_code"])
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
            "median_income": inc,
            "median_rent": rent,
            "home_value": home,
            "unemployment": unemp,
            "rent_burden": round(rent * 12 / inc, 3) if inc else None,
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
        "median_income": NATION_MEDIAN_INCOME_USD,
        "median_rent": NATION_MEDIAN_RENT,
        "home_value": NATION_HOME_VALUE,
        "unemployment": NATIONAL_UNEMPLOYMENT,
        "poverty": NATIONAL_POVERTY,
        "rent_burden": round(NATION_MEDIAN_RENT * 12 / NATION_MEDIAN_INCOME_USD, 3),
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
            "vintage": "NSO Nepal 2021 census; NSO RNA 2024/25 preliminary GVA",
            "year": GDP_YEAR,
            "gdp_vintage": "NSO Nepal Province Accounts, 2022/23 (converted at 132.5 NPR/USD)",
            "nation": nation,
            "yields": YIELDS,
            "industries": INDUSTRIES,
            "gdp_industries": GDP_INDUSTRIES,
        },
    )
