"""counties.json: one row per district (77), real figures for the Explorer table.

Columns: GID, name, province, population, area, density, literacy, MPI, representative hex.
"""

from __future__ import annotations

import math

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web
from .census import districts_by_name, match as match_district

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
        _field("population", "Population", "int", "people", "neutral", "cbs_2021", "District population (CBS 2021 National Population and Housing Census)."),
        _field("area_km2", "Area", "km2", "km²", "neutral", "cbs_2021", "District land area."),
        _field("density", "Density", "float", "people / km²", "neutral", "cbs_2021", "Population divided by area."),
        _field("literacy", "Literacy", "pct", "share of people 5+", "good", "cbs_2021", "Share of the district population aged 5 and over that is literate (CBS 2021)."),
        _field("mpi", "MPI headcount", "pct", "share of people", "bad", "npc_mpi_2021", "Share deprived in at least one third of the ten Nepal MPI indicators (NPC/OPHI 2021)."),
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
        row = [
            d["gid"],
            d["name"],
            d["province_code"],
            pop,
            area,
            density,
            round(rec["literacy"] / 100, 4) if rec else None,
            round(rec["mpi"] / 100, 4) if rec and rec.get("mpi") is not None else None,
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
    with_pop = sum(1 for r in rows if r[3] is not None)
    print(f"    {len(rows)} districts, {with_pop} with CBS 2021 population")
