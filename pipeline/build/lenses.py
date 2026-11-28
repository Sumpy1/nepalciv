"""lenses.json: per-hex data layers the user can colour the map by.

Each lens assigns one number (or null) to every hex. The frontend fits the picked
colour ramp to the 2nd..98th percentile of non-null values (the "domain"), then
draws the hex in that colour.

Walking-skeleton lenses, all available at province resolution plus one from the
hex grid itself:

* elevation (per-hex, from ETOPO1)
* population density (CBS 2021 ÷ province area; broadcast to all hexes in the province)
* literacy (CBS 2021, broadcast)
* GDP per capita (NSO 2022/23 GPP ÷ population, broadcast)
* agricultural employment share (NLFS 2017/18, broadcast)
* service employment share (NLFS 2017/18, broadcast)
"""

from __future__ import annotations

from ..core.store import load_interim, write_web
from .yields import PROVINCES

REQUIRES = ["_world"]
PRODUCES = ["lenses.json"]

GROUPS = [
    {"id": "people",     "name": "People"},
    {"id": "prosperity", "name": "Prosperity"},
    {"id": "knowledge",  "name": "Knowledge"},
    {"id": "land",       "name": "Land"},
]

# Colour ramps: 5 stops, low → high.
RAMP_COOL_WARM = ["#2a4d8f", "#6aa0c8", "#f0e0a0", "#d47f3f", "#8a2a1a"]
RAMP_GREEN     = ["#f0f0d6", "#c4d88e", "#7aad55", "#3a7d35", "#153e1a"]
RAMP_PURPLE    = ["#f2e8f2", "#cba8d2", "#8c5fa0", "#573270", "#2a0e40"]
RAMP_EARTH     = ["#eae5d2", "#c9b07a", "#8f6a3d", "#5d3e1f", "#2d1a0a"]
RAMP_TEAL      = ["#eaf5ef", "#9fd4bd", "#4fa58a", "#216a5a", "#0a3f36"]


def percentile(values: list[float], p: float) -> float:
    s = sorted(v for v in values if v is not None)
    if not s:
        return 0.0
    k = (len(s) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def domain(values: list[float]) -> list[float]:
    vs = [v for v in values if v is not None]
    if not vs:
        return [0.0, 1.0]
    lo, hi = percentile(vs, 2), percentile(vs, 98)
    if lo == hi:
        lo, hi = min(vs), max(vs)
    return [round(lo, 3), round(hi, 3)]


def build() -> None:
    world = load_interim("_world")
    owner = world["owner"]
    size = world["grid"]["cols"] * world["grid"]["rows"]
    province_codes = world["states"]
    # Province index → code so we can look up the PROVINCES table from the per-hex owner.
    code_of = {i: code for i, code in enumerate(province_codes)}

    # Reload elev from the written world.json since the _world interim doesn't carry it.
    import json
    from ..core.paths import WEB_DATA
    world_json = json.loads((WEB_DATA / "world.json").read_text())
    elev_cells = world_json["elev"]

    def broadcast(get_value):
        """Per-hex array: for each cell, get_value(province_record) or null."""
        vals = [None] * size
        for i in range(size):
            o = owner[i]
            if o < 0:
                continue
            rec = PROVINCES.get(code_of.get(o, ""))
            if rec is not None:
                v = get_value(rec)
                if v is not None:
                    vals[i] = v
        return vals

    # Elevation: per-hex, land hexes only.
    elev_values = [None] * size
    for i in range(size):
        if owner[i] >= 0:
            elev_values[i] = elev_cells[i]

    density = broadcast(lambda p: round(p["pop"] / p["area_km2"], 1))
    literacy = broadcast(lambda p: round(p["literacy"] / 100, 4))
    gpp_per_cap = broadcast(lambda p: round(p["gpp_npr_b"] * 1e9 / 132.5 / p["pop"], 1))
    agri_share = broadcast(lambda p: round(p["shares"]["agri"], 4))
    svc_share = broadcast(lambda p: round(p["shares"]["svc"], 4))

    lenses = [
        {
            "id": "elevation", "group": "land", "name": "Elevation", "icon": "l-land", "emoji": "⛰️",
            "unit": "m", "format": "int", "scale": "linear",
            "domain": domain(elev_values), "ramp": RAMP_EARTH, "higher_is": "neutral",
            "source": "etopo",
            "description": "Mean elevation of the hex's land samples (metres above sea level).",
            "values": elev_values,
            "note": "From ETOPO1 (~3.7 km sampling). Water hexes have no value.",
        },
        {
            "id": "density", "group": "people", "name": "Population density", "icon": "l-people", "emoji": "👥",
            "unit": "people / km²", "format": "float", "scale": "log",
            "domain": domain(density), "ramp": RAMP_PURPLE, "higher_is": "neutral",
            "source": "cbs_2021",
            "description": "Province population (CBS 2021 census) divided by its official land area. "
                           "The value is the same across every hex of a province; district detail is a follow-up.",
            "values": density,
            "note": "Per-province, not per-hex. Madhesh (Terai) is the densest province; Karnali the sparsest.",
        },
        {
            "id": "literacy", "group": "knowledge", "name": "Literacy", "icon": "l-knowledge", "emoji": "📖",
            "unit": "share of people 5+", "format": "pct", "scale": "linear",
            "domain": domain(literacy), "ramp": RAMP_GREEN, "higher_is": "good",
            "source": "cbs_2021",
            "description": "Literacy rate of the province population aged 5 and over (CBS 2021 census).",
            "values": literacy,
            "note": "Broadcast from province total; district-level literacy is a follow-up.",
        },
        {
            "id": "gpp_per_capita", "group": "prosperity", "name": "GDP per capita", "icon": "l-prosperity", "emoji": "💰",
            "unit": "USD / person", "format": "usd", "scale": "log",
            "domain": domain(gpp_per_cap), "ramp": RAMP_COOL_WARM, "higher_is": "good",
            "source": "nso_gpp",
            "description": "Gross Provincial Product 2022/23 (NSO Nepal, converted at 132.5 NPR/USD) "
                           "divided by the province's 2021 population. Bagmati (which contains Kathmandu) "
                           "is well above the national average; Karnali and Sudurpashchim are below it.",
            "values": gpp_per_cap,
            "note": "Per-province.",
        },
        {
            "id": "agri_share", "group": "prosperity", "name": "Agricultural employment", "icon": "l-land", "emoji": "🌾",
            "unit": "share of employed", "format": "pct", "scale": "linear",
            "domain": domain(agri_share), "ramp": RAMP_GREEN, "higher_is": "neutral",
            "source": "nlfs_2017_18",
            "description": "Share of a province's workforce in agriculture, forestry and fisheries "
                           "(Nepal Labour Force Survey 2017/18).",
            "values": agri_share,
            "note": "Per-province.",
        },
        {
            "id": "svc_share", "group": "prosperity", "name": "Services employment", "icon": "l-knowledge", "emoji": "🏛️",
            "unit": "share of employed", "format": "pct", "scale": "linear",
            "domain": domain(svc_share), "ramp": RAMP_TEAL, "higher_is": "neutral",
            "source": "nlfs_2017_18",
            "description": "Share of a province's workforce in education, health, public administration "
                           "and professional services (NLFS 2017/18).",
            "values": svc_share,
            "note": "Per-province.",
        },
    ]

    write_web("lenses.json", {
        "vintage": "CBS Nepal 2021; NSO Nepal 2022/23; NLFS 2017/18; ETOPO1",
        "groups": GROUPS,
        "lenses": lenses,
    })
    print(f"    {len(lenses)} lenses: {', '.join(l['id'] for l in lenses)}")
