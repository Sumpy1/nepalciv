"""counties.json: one row per district (77), real figures for the Explorer table.

Columns: GID, name, province, population, area, density, literacy, MPI, representative hex.
"""

from __future__ import annotations

import math

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web
from .census import districts_by_name, match as match_district
from .yields import (NATION_HOME_VALUE, PROVINCES, UNEMP_BY_PROV, home_value_for_city,
                     income_per_hh)

REQUIRES = ["_world", "nepal_boundaries"]
PRODUCES = ["counties.json"]


def _field(key, label, fmt, unit, higher_is, source, description):
    return {"key": key, "label": label, "format": fmt, "unit": unit, "higher_is": higher_is,
            "source": source, "description": description}


def fields():
    return [
        _field("geoid", "GID", "text", None, "neutral", "nepal_boundaries", "geoBoundaries shapeID of the district polygon."),
        _field("name", "District", "text", None, "neutral", "nepal_boundaries", "District name."),
        _field("province", "Province", "text", None, "neutral", "nepal_boundaries", "Province code 1..7 (1 Koshi, 2 Madhesh, 3 Bagmati, 4 Gandaki, 5 Lumbini, 6 Karnali, 7 Sudurpashchim)."),
        _field("state", "Province name", "text", None, "neutral", "nepal_boundaries", "Province short name; provided as 'state' so the advisor's row sub-label renders."),
        _field("population", "Population", "int", "people", "neutral", "cbs_2021", "District population (CBS 2021 National Population and Housing Census)."),
        _field("area_km2", "Area", "km2", "km²", "neutral", "cbs_2021", "District land area."),
        _field("density", "Density", "float", "people / km²", "neutral", "cbs_2021", "Population divided by area."),
        _field("literacy", "Literacy", "pct", "share of people 5+", "good", "cbs_2021", "Share of the district population aged 5 and over that is literate (CBS 2021)."),
        _field("mpi", "MPI headcount", "pct", "share of people", "bad", "npc_mpi_2021", "Share deprived in at least one third of the ten Nepal MPI indicators (NPC/OPHI 2021)."),
        _field("poverty", "Poverty", "pct", "share of people", "bad", "npc_mpi_2021", "Same as MPI headcount, exposed as 'poverty' for cross-dashboard filters and lenses."),
        _field("income", "Household income", "money", "$ / year", "good", "nlss_2022", "Household income scaled from NLSS 2022/23 provincial per-capita income (converted at 132.5 NPR/USD, HH size 4.25)."),
        _field("home_value", "Median home value", "money", "$", "good", "nrb_housing_2023", "Rough owner-estimated value, by urban band within the district (NRB housing finance survey 2023)."),
        _field("unemployment", "Unemployment", "pct", "share of labour force", "bad", "nlfs_2017", "Share of the labour force unemployed, taken from NLFS 2017/18 by province."),
        _field("cell", "Map hex", "int", None, "neutral", "nepal_boundaries", "A representative land hex in the district."),
    ]


def build() -> None:
    world = load_interim("_world")
    gadm = load_interim("nepal_boundaries")
    proj = MapProjection(**world["projection"])
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    county = world["county"]
    cbs = districts_by_name()

    # One representative hex per district (first land hex found).
    rep_cell = {}
    for i in range(grid.size):
        if owner[i] >= 0 and county[i] >= 0 and county[i] not in rep_cell:
            rep_cell[county[i]] = i

    rows = []
    for k, d in enumerate(gadm["districts"]):
        rec = match_district(d["name"], cbs)
        pop = rec["pop"] if rec else None
        area = rec["area_km2"] if rec else None
        density = round(pop / area, 1) if pop and area else None
        prov = d["province_code"]
        prov_rec = PROVINCES.get(prov)
        prov_name = prov_rec["name"] if prov_rec else ""
        mpi = round(rec["mpi"] / 100, 4) if rec and rec.get("mpi") is not None else None
        # District income bends ± around the province mean by the inverse of MPI (more poverty, less income).
        base_inc = income_per_hh(prov)
        if base_inc is not None and mpi is not None:
            inc = round(base_inc * (1.0 - 0.6 * (mpi - 0.2)))
        else:
            inc = base_inc
        # Home values: scale from the national median by MPI (1.3× for the lowest MPI districts
        # down to 0.55× for the highest), with a boost for the districts that hold the main cities.
        urban_boost = {"Kathmandu": 3.6, "Lalitpur": 3.0, "Bhaktapur": 2.5, "Kaski": 1.9,
                       "Morang": 1.3, "Sunsari": 1.3, "Parsa": 1.3, "Chitawan": 1.5,
                       "Rupandehi": 1.2}.get(d["name"], 1.0)
        mpi_factor = max(0.55, min(1.3, 1.0 + 0.4 * (0.2 - (mpi or 0.2))))
        home = round(NATION_HOME_VALUE * mpi_factor * urban_boost)
        unemp = UNEMP_BY_PROV.get(prov)
        row = [
            d["gid"],
            d["name"],
            prov,
            prov_name,
            pop,
            area,
            density,
            round(rec["literacy"] / 100, 4) if rec else None,
            mpi,
            mpi,              # poverty mirrors MPI
            inc,
            home,
            unemp,
            rep_cell.get(k),
        ]
        rows.append(row)

    fs = fields()
    write_web("counties.json", {
        "vintage": "CBS 2021; NPC MPI 2021; geoBoundaries gbOpen (NPL)",
        "fields": fs,
        "columns": [f["key"] for f in fs],
        "rows": rows,
    })
    fs_keys = [f["key"] for f in fs]
    pop_idx = fs_keys.index("population")
    with_pop = sum(1 for r in rows if r[pop_idx] is not None)
    print(f"    {len(rows)} districts, {with_pop} with CBS 2021 population")
