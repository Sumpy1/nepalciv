"""lenses.json: per-hex data layers the user can colour the map by.

Lenses that have district-level data (population density, literacy, poverty)
are drawn per hex using the hex's own district (world.county). Lenses that
only have province-level data (electrification, piped water, internet,
sector-share proxies) broadcast the province value to every hex of the
province. Elevation is a pure per-hex layer from ETOPO1.
"""

from __future__ import annotations

import json

from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from .census import (BUDDHIST_BY_PROV, CHILD_MARRIAGE_BY_PROV, DALIT_SHARE_BY_PROV,
                     ELECTRIFICATION_BY_PROV, HINDU_BY_PROV, INTERNET_BY_PROV, MUSLIM_BY_PROV,
                     NEPALI_SHARE_BY_PROV, NEWAR_SHARE_BY_PROV, PIPED_WATER_BY_PROV,
                     REMITTANCE_HH_BY_PROV, SEX_RATIO_BY_PROV, districts_by_name, match)
from .yields import NPR_PER_USD, PROVINCES

REQUIRES = ["_world", "nepal_ocha_boundaries", "nepal_census_long"]
PRODUCES = ["lenses.json"]

GROUPS = [
    {"id": "people",     "name": "People"},
    {"id": "prosperity", "name": "Prosperity"},
    {"id": "knowledge",  "name": "Knowledge"},
    {"id": "life",       "name": "Daily life"},
    {"id": "land",       "name": "Land"},
]

RAMP_COOL_WARM = ["#2a4d8f", "#6aa0c8", "#f0e0a0", "#d47f3f", "#8a2a1a"]
RAMP_GREEN     = ["#f0f0d6", "#c4d88e", "#7aad55", "#3a7d35", "#153e1a"]
RAMP_PURPLE    = ["#f2e8f2", "#cba8d2", "#8c5fa0", "#573270", "#2a0e40"]
RAMP_EARTH     = ["#eae5d2", "#c9b07a", "#8f6a3d", "#5d3e1f", "#2d1a0a"]
RAMP_TEAL      = ["#eaf5ef", "#9fd4bd", "#4fa58a", "#216a5a", "#0a3f36"]
RAMP_RED       = ["#f5ead4", "#eacf7f", "#d47f3f", "#a63720", "#521511"]


def percentile(values, p):
    s = sorted(v for v in values if v is not None)
    if not s:
        return 0.0
    k = (len(s) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def domain(values):
    vs = [v for v in values if v is not None]
    if not vs:
        return [0.0, 1.0]
    lo, hi = percentile(vs, 2), percentile(vs, 98)
    if lo == hi:
        lo, hi = min(vs), max(vs)
    return [round(lo, 3), round(hi, 3)]


def build() -> None:
    world = load_interim("_world")
    gadm = load_interim("nepal_ocha_boundaries")
    census = load_interim("nepal_census_long")
    owner = world["owner"]
    size = world["grid"]["cols"] * world["grid"]["rows"]
    province_codes = world["states"]
    district_gids = world["counties"]
    code_of_prov = {i: code for i, code in enumerate(province_codes)}

    # Look up each district's CBS record once, keyed by district index.
    cbs_index = districts_by_name()
    gadm_districts = gadm["districts"]
    dist_record_by_index = [None] * len(district_gids)
    dist_name_by_index = [None] * len(district_gids)
    for i, gid in enumerate(district_gids):
        # find the gadm district by matching gid, then look up CBS by name
        gd = next((d for d in gadm_districts if d["gid"] == gid), None)
        if gd:
            dist_record_by_index[i] = match(gd["name"], cbs_index)
            dist_name_by_index[i] = gd["name"]

    # Per-district census look-ups, keyed by district name (OCHA spelling).
    cf = census["cooking_fuel"]
    fac = census["facility"]
    toi = census["toilet"]
    lig = census["lighting"]
    wat = census["water"]
    demo = census["sex"]
    abr = census["absent_abroad"]

    def _share(table: dict, name: str, part: str, whole: str = "total"):
        rec = table.get(name) or {}
        tot = rec.get(whole) or 0
        if not tot:
            return None
        v = rec.get(part) or 0
        return round(v / tot, 4)

    world_json = json.loads((WEB_DATA / "world.json").read_text())
    elev_cells = world_json["elev"]
    county = world_json["county"]

    def per_district(get_value):
        """Per-hex array using the hex's district record."""
        vals = [None] * size
        for i in range(size):
            if owner[i] < 0 or county[i] < 0:
                continue
            rec = dist_record_by_index[county[i]]
            if rec is not None:
                v = get_value(rec)
                if v is not None:
                    vals[i] = v
        return vals

    def per_district_name(get_value):
        """Per-hex array using the hex's district NAME (OCHA spelling)."""
        vals = [None] * size
        for i in range(size):
            if owner[i] < 0 or county[i] < 0:
                continue
            name = dist_name_by_index[county[i]]
            if name is None:
                continue
            v = get_value(name)
            if v is not None:
                vals[i] = v
        return vals

    def per_province(get_value):
        """Per-hex array using the province record."""
        vals = [None] * size
        for i in range(size):
            if owner[i] < 0:
                continue
            rec = PROVINCES.get(code_of_prov.get(owner[i], ""))
            if rec is not None:
                v = get_value(rec)
                if v is not None:
                    vals[i] = v
        return vals

    def by_province_lookup(table):
        return per_province(lambda rec: table.get(code_of_prov_for_rec(rec)))

    # Build quick prov-code lookup from PROVINCES dict order (= code string)
    prov_record_to_code = {id(rec): code for code, rec in PROVINCES.items()}
    def code_of_prov_for_rec(rec):
        return prov_record_to_code.get(id(rec), "")

    # Elevation: per-hex land only.
    elev_values = [None] * size
    for i in range(size):
        if owner[i] >= 0:
            elev_values[i] = elev_cells[i]

    # Per-district lenses --------------------------------------------------------
    density = per_district(lambda r: round(r["pop"] / r["area_km2"], 1))
    literacy = per_district(lambda r: round(r["literacy"] / 100, 4))
    poverty  = per_district(lambda r: round(r["mpi"] / 100, 4) if r.get("mpi") is not None else None)
    pop_absolute = per_district(lambda r: r["pop"])

    # ---- New per-district lenses from NSO census 2021 long-form ---------------
    lpg_share       = per_district_name(lambda n: _share(cf, n, "lpg"))
    wood_share      = per_district_name(lambda n: _share(cf, n, "wood"))
    electric_cook   = per_district_name(lambda n: _share(cf, n, "electric"))
    internet_hh     = per_district_name(lambda n: _share(fac, n, "internet"))
    def _mobile(name):
        r = fac.get(name) or {}
        t = r.get("total") or 0
        if not t:
            return None
        return round(max(r.get("mobile") or 0, r.get("mobile_multi") or 0) / t, 4)
    mobile_hh       = per_district_name(_mobile)
    computer_hh     = per_district_name(lambda n: _share(fac, n, "computer"))
    tv_hh           = per_district_name(lambda n: _share(fac, n, "tv"))
    refrigerator_hh = per_district_name(lambda n: _share(fac, n, "refrigerator"))
    motorcycle_hh   = per_district_name(lambda n: _share(fac, n, "motorcycle"))
    flush_toilet    = per_district_name(lambda n: _share(toi, n, "flush"))
    no_toilet       = per_district_name(lambda n: _share(toi, n, "none"))
    tap_water       = per_district_name(lambda n: _share(wat, n, "tap"))
    hh_electricity  = per_district_name(lambda n: _share(lig, n, "electric"))

    def _abs_share(name):
        d = demo.get(name); a = abr.get(name)
        if not d or not a:
            return None
        pop = d.get("total") or 0
        if not pop:
            return None
        return round((a.get("total") or 0) / pop, 4)

    abroad_share = per_district_name(_abs_share)
    growth_rate  = per_district_name(lambda n: (demo.get(n) or {}).get("growth_rate"))
    hhsize       = per_district_name(lambda n: (demo.get(n) or {}).get("avg_hhsize"))

    # Per-province lenses --------------------------------------------------------
    gpp_per_cap = per_province(lambda p: round(p["gpp_npr_b"] * 1e9 / NPR_PER_USD / p["pop"], 1))
    agri_share  = per_province(lambda p: round(p["shares"]["agri"], 4))
    svc_share   = per_province(lambda p: round(p["shares"]["svc"], 4))
    trade_share = per_province(lambda p: round(p["shares"]["trade"], 4))
    electricity = by_province_lookup({k: v / 100 for k, v in ELECTRIFICATION_BY_PROV.items()})
    piped_water = by_province_lookup({k: v / 100 for k, v in PIPED_WATER_BY_PROV.items()})
    internet    = by_province_lookup({k: v / 100 for k, v in INTERNET_BY_PROV.items()})
    hindu       = by_province_lookup({k: v / 100 for k, v in HINDU_BY_PROV.items()})
    buddhist    = by_province_lookup({k: v / 100 for k, v in BUDDHIST_BY_PROV.items()})
    muslim      = by_province_lookup({k: v / 100 for k, v in MUSLIM_BY_PROV.items()})
    nepali_speak = by_province_lookup({k: v / 100 for k, v in NEPALI_SHARE_BY_PROV.items()})
    child_marriage = by_province_lookup({k: v / 100 for k, v in CHILD_MARRIAGE_BY_PROV.items()})
    remittance  = by_province_lookup({k: v / 100 for k, v in REMITTANCE_HH_BY_PROV.items()})
    sex_ratio   = by_province_lookup(SEX_RATIO_BY_PROV)
    dalit       = by_province_lookup({k: v / 100 for k, v in DALIT_SHARE_BY_PROV.items()})
    newar       = by_province_lookup({k: v / 100 for k, v in NEWAR_SHARE_BY_PROV.items()})

    # Climate zone per hex from ETOPO elevation band: 1 Terai (<700m), 2 hill (700-2500m),
    # 3 mountain (>2500m). A 3-class categorical lens.
    climate = [None] * size
    for i in range(size):
        if owner[i] < 0:
            continue
        e = elev_cells[i]
        climate[i] = 1 if e < 700 else 2 if e < 2500 else 3

    lenses = [
        {
            "id": "elevation", "group": "land", "name": "Elevation", "icon": "l-land", "emoji": "⛰️",
            "unit": "m", "format": "int", "scale": "linear",
            "domain": domain(elev_values), "ramp": RAMP_EARTH, "higher_is": "neutral",
            "source": "etopo",
            "description": "Mean elevation of the hex's ETOPO1 land samples. Nepal climbs from the Terai lowlands (<300 m) to the High Himalaya (>8000 m) in under 200 km north-south.",
            "values": elev_values,
            "note": "From ETOPO1 (~3.7 km sampling).",
        },
        {
            "id": "density", "group": "people", "name": "Population density", "icon": "l-people", "emoji": "👥",
            "unit": "people / km²", "format": "float", "scale": "log",
            "domain": domain(density), "ramp": RAMP_PURPLE, "higher_is": "neutral",
            "source": "cbs_2021",
            "description": "District population (CBS 2021 census) divided by district land area. Kathmandu and Bhaktapur are the densest, Humla and Dolpa the sparsest.",
            "values": density,
            "note": "Per-district (77 districts of Nepal).",
        },
        {
            "id": "literacy", "group": "knowledge", "name": "Literacy", "icon": "l-knowledge", "emoji": "📖",
            "unit": "share of people 5+", "format": "pct", "scale": "linear",
            "domain": domain(literacy), "ramp": RAMP_GREEN, "higher_is": "good",
            "source": "cbs_2021",
            "description": "Literacy rate of the district population aged 5 and over (CBS 2021 census). Range: Kathmandu 92% to Humla 51%.",
            "values": literacy,
            "note": "Per-district.",
        },
        {
            "id": "poverty", "group": "prosperity", "name": "Multidim. poverty (MPI)", "icon": "l-prosperity", "emoji": "📉",
            "unit": "share of people", "format": "pct", "scale": "linear",
            "domain": domain(poverty), "ramp": RAMP_RED, "higher_is": "bad",
            "source": "npc_mpi_2021",
            "description": "Share of the district's population deprived in at least one third of the ten MPI indicators (nutrition, child mortality, years of schooling, school attendance, cooking fuel, sanitation, water, electricity, housing, assets). Nepal National MPI 2021, NPC/OPHI.",
            "values": poverty,
            "note": "Per-district. Highest in Humla 59% and Kalikot 47%; lowest in Kathmandu 2% and Bhaktapur 3%.",
        },
        {
            "id": "population", "group": "people", "name": "District population", "icon": "l-people", "emoji": "🧑",
            "unit": "people", "format": "int", "scale": "log",
            "domain": domain(pop_absolute), "ramp": RAMP_COOL_WARM, "higher_is": "neutral",
            "source": "cbs_2021",
            "description": "Total 2021 population of the district the hex belongs to.",
            "values": pop_absolute,
            "note": "Per-district.",
        },
        {
            "id": "gpp_per_capita", "group": "prosperity", "name": "GDP per capita", "icon": "l-prosperity", "emoji": "💰",
            "unit": "USD / person", "format": "usd", "scale": "log",
            "domain": domain(gpp_per_cap), "ramp": RAMP_COOL_WARM, "higher_is": "good",
            "source": "nso_gpp",
            "description": "Provincial Gross Value Added at current prices, FY 2024/25 preliminary (NSO Regional National Accounts 2081/82 BS), converted at 132.5 NPR/USD and divided by province population. Bagmati leads at about $2,440; Karnali trails at about $1,000.",
            "values": gpp_per_cap,
            "note": "Per-province.",
        },
        {
            "id": "electricity", "group": "life", "name": "Electrification", "icon": "l-life", "emoji": "💡",
            "unit": "share of households", "format": "pct", "scale": "linear",
            "domain": domain(electricity), "ramp": RAMP_GREEN, "higher_is": "good",
            "source": "ndhs_2022",
            "description": "Share of households with access to electricity, by province (NDHS 2022). Near-universal in Bagmati; Karnali trails at 85%.",
            "values": electricity,
            "note": "Per-province.",
        },
        {
            "id": "piped_water", "group": "life", "name": "Piped water on premises", "icon": "l-life", "emoji": "🚰",
            "unit": "share of households", "format": "pct", "scale": "linear",
            "domain": domain(piped_water), "ramp": RAMP_TEAL, "higher_is": "good",
            "source": "ndhs_2022",
            "description": "Share of households with a piped-water connection on the premises, by province (NDHS 2022). Lowest in Madhesh 23%.",
            "values": piped_water,
            "note": "Per-province.",
        },
        {
            "id": "internet", "group": "knowledge", "name": "Households with internet", "icon": "l-knowledge", "emoji": "📶",
            "unit": "share of households", "format": "pct", "scale": "linear",
            "domain": domain(internet_hh), "ramp": RAMP_PURPLE, "higher_is": "good",
            "source": "nso_census_2021",
            "description": "Share of households reporting a fixed or mobile internet connection in the 2021 census (Hhld10). Kathmandu 78%, Humla 4%.",
            "values": internet_hh,
            "note": "Per-district.",
        },
        {
            "id": "mobile_phone", "group": "knowledge", "name": "Households with a mobile phone", "icon": "l-knowledge", "emoji": "📱",
            "unit": "share of households", "format": "pct", "scale": "linear",
            "domain": domain(mobile_hh), "ramp": RAMP_TEAL, "higher_is": "good",
            "source": "nso_census_2021",
            "description": "Share of households with at least one mobile phone (NSO 2021 Hhld10).",
            "values": mobile_hh,
            "note": "Per-district.",
        },
        {
            "id": "computer_hh", "group": "knowledge", "name": "Households with a computer", "icon": "l-knowledge", "emoji": "💻",
            "unit": "share of households", "format": "pct", "scale": "linear",
            "domain": domain(computer_hh), "ramp": RAMP_COOL_WARM, "higher_is": "good",
            "source": "nso_census_2021",
            "description": "Share of households with a desktop or laptop (NSO 2021 Hhld10).",
            "values": computer_hh,
            "note": "Per-district.",
        },
        {
            "id": "refrigerator", "group": "life", "name": "Households with a refrigerator", "icon": "l-life", "emoji": "🧊",
            "unit": "share of households", "format": "pct", "scale": "linear",
            "domain": domain(refrigerator_hh), "ramp": RAMP_TEAL, "higher_is": "good",
            "source": "nso_census_2021",
            "description": "Fridge ownership — a steady proxy for grid reliability + buying power (NSO 2021 Hhld10).",
            "values": refrigerator_hh,
            "note": "Per-district.",
        },
        {
            "id": "motorcycle", "group": "life", "name": "Households with a motorcycle", "icon": "l-life", "emoji": "🛵",
            "unit": "share of households", "format": "pct", "scale": "linear",
            "domain": domain(motorcycle_hh), "ramp": RAMP_RED, "higher_is": "neutral",
            "source": "nso_census_2021",
            "description": "Motorcycle / scooter ownership — the main private vehicle in Nepal (NSO 2021 Hhld10).",
            "values": motorcycle_hh,
            "note": "Per-district.",
        },
        {
            "id": "lpg_cook", "group": "life", "name": "Cooking with LPG", "icon": "l-life", "emoji": "🔥",
            "unit": "share of households", "format": "pct", "scale": "linear",
            "domain": domain(lpg_share), "ramp": RAMP_COOL_WARM, "higher_is": "good",
            "source": "nso_census_2021",
            "description": "Share of households using LPG cylinders as the main cooking fuel (NSO 2021 Hhld07). Urban Terai and Kathmandu Valley lead; the high mountains still cook with wood.",
            "values": lpg_share,
            "note": "Per-district.",
        },
        {
            "id": "wood_cook", "group": "life", "name": "Cooking with firewood", "icon": "l-life", "emoji": "🪵",
            "unit": "share of households", "format": "pct", "scale": "linear",
            "domain": domain(wood_share), "ramp": RAMP_EARTH, "higher_is": "bad",
            "source": "nso_census_2021",
            "description": "Share of households whose main cooking fuel is firewood — a strong marker of forest pressure and indoor air pollution (NSO 2021 Hhld07).",
            "values": wood_share,
            "note": "Per-district. Humla 98%, Kathmandu 2%.",
        },
        {
            "id": "flush_toilet", "group": "life", "name": "Flush toilet", "icon": "l-life", "emoji": "🚽",
            "unit": "share of households", "format": "pct", "scale": "linear",
            "domain": domain(flush_toilet), "ramp": RAMP_TEAL, "higher_is": "good",
            "source": "nso_census_2021",
            "description": "Share of households with a flush toilet (connected to a septic tank or sewer) — NSO 2021 Hhld09.",
            "values": flush_toilet,
            "note": "Per-district.",
        },
        {
            "id": "no_toilet", "group": "life", "name": "No toilet", "icon": "l-life", "emoji": "🚻",
            "unit": "share of households", "format": "pct", "scale": "linear",
            "domain": domain(no_toilet), "ramp": RAMP_RED, "higher_is": "bad",
            "source": "nso_census_2021",
            "description": "Share of households with no toilet of any kind — practising open defecation (NSO 2021 Hhld09). Nepal declared itself open-defecation-free in 2019, but residual cases remain in the far-western hills.",
            "values": no_toilet,
            "note": "Per-district.",
        },
        {
            "id": "tap_water", "group": "life", "name": "Piped tap water", "icon": "l-life", "emoji": "🚰",
            "unit": "share of households", "format": "pct", "scale": "linear",
            "domain": domain(tap_water), "ramp": RAMP_TEAL, "higher_is": "good",
            "source": "nso_census_2021",
            "description": "Share of households whose main drinking-water source is a piped tap, private or shared (NSO 2021 Hhld06).",
            "values": tap_water,
            "note": "Per-district.",
        },
        {
            "id": "abroad", "group": "people", "name": "Working abroad", "icon": "l-people", "emoji": "✈️",
            "unit": "share of population", "format": "pct", "scale": "linear",
            "domain": domain(abroad_share), "ramp": RAMP_PURPLE, "higher_is": "neutral",
            "source": "nso_census_2021",
            "description": "People counted as absent abroad on census night, as a share of the district's reported population (NSO 2021 Hhld19). Gulf states and Malaysia dominate; Kathmandu also sends students to the US, UK and Australia.",
            "values": abroad_share,
            "note": "Per-district.",
        },
        {
            "id": "growth", "group": "people", "name": "Population growth 2011–21", "icon": "l-people", "emoji": "📈",
            "unit": "annualised %", "format": "float", "scale": "linear",
            "domain": domain(growth_rate), "ramp": RAMP_COOL_WARM, "higher_is": "neutral",
            "source": "nso_census_2021",
            "description": "Annual population growth between the 2011 and 2021 censuses, computed by NSO. Urban districts (Rupandehi, Kathmandu, Bhaktapur) expand; mountain districts (Manang, Mustang, Dolpa, Humla) shrink.",
            "values": growth_rate,
            "note": "Per-district.",
        },
        {
            "id": "hhsize", "group": "life", "name": "Average household size", "icon": "l-life", "emoji": "👨‍👩‍👧",
            "unit": "people / household", "format": "float", "scale": "linear",
            "domain": domain(hhsize), "ramp": RAMP_GREEN, "higher_is": "neutral",
            "source": "nso_census_2021",
            "description": "Average number of people per household (NSO 2021 Indv01). Kathmandu 3.8; Madhesh 5.1 — large joint families persist in the Terai.",
            "values": hhsize,
            "note": "Per-district.",
        },
        {
            "id": "agri_share", "group": "prosperity", "name": "Agricultural employment", "icon": "l-land", "emoji": "🌾",
            "unit": "share of employed", "format": "pct", "scale": "linear",
            "domain": domain(agri_share), "ramp": RAMP_GREEN, "higher_is": "neutral",
            "source": "nlfs_2017_18",
            "description": "Share of a province's workforce in agriculture, forestry and fisheries (NLFS 2017/18).",
            "values": agri_share,
            "note": "Per-province. Madhesh, Karnali and Sudurpashchim 70–76%; Bagmati 39%.",
        },
        {
            "id": "svc_share", "group": "prosperity", "name": "Services employment", "icon": "l-knowledge", "emoji": "🏛️",
            "unit": "share of employed", "format": "pct", "scale": "linear",
            "domain": domain(svc_share), "ramp": RAMP_TEAL, "higher_is": "neutral",
            "source": "nlfs_2017_18",
            "description": "Share of a province's workforce in education, health, public administration and professional services (NLFS 2017/18).",
            "values": svc_share,
            "note": "Per-province.",
        },
        {
            "id": "trade_share", "group": "prosperity", "name": "Trade & hospitality", "icon": "l-prosperity", "emoji": "🏪",
            "unit": "share of employed", "format": "pct", "scale": "linear",
            "domain": domain(trade_share), "ramp": RAMP_RED, "higher_is": "neutral",
            "source": "nlfs_2017_18",
            "description": "Share of a province's workforce in wholesale, retail, accommodation, food and transport (NLFS 2017/18).",
            "values": trade_share,
            "note": "Per-province.",
        },
        {
            "id": "hindu", "group": "people", "name": "Hindu share", "icon": "l-people", "emoji": "🕉️",
            "unit": "share of population", "format": "pct", "scale": "linear",
            "domain": domain(hindu), "ramp": RAMP_RED, "higher_is": "neutral",
            "source": "cbs_2021",
            "description": "Share of the province's population recorded as Hindu in the CBS 2021 census (Nepal is the only Hindu-majority state in the world; Karnali has the highest share at 96%).",
            "values": hindu,
            "note": "Per-province.",
        },
        {
            "id": "buddhist", "group": "people", "name": "Buddhist share", "icon": "l-people", "emoji": "☸️",
            "unit": "share of population", "format": "pct", "scale": "linear",
            "domain": domain(buddhist), "ramp": RAMP_PURPLE, "higher_is": "neutral",
            "source": "cbs_2021",
            "description": "Share of the province's population recorded as Buddhist (CBS 2021). Concentrated in Bagmati (Newar / Tamang communities) and Koshi (Kirat).",
            "values": buddhist,
            "note": "Per-province.",
        },
        {
            "id": "muslim", "group": "people", "name": "Muslim share", "icon": "l-people", "emoji": "☪️",
            "unit": "share of population", "format": "pct", "scale": "linear",
            "domain": domain(muslim), "ramp": RAMP_TEAL, "higher_is": "neutral",
            "source": "cbs_2021",
            "description": "Share of the province's population recorded as Muslim (CBS 2021). Concentrated in the Terai: Madhesh 12%, Lumbini 7%.",
            "values": muslim,
            "note": "Per-province.",
        },
        {
            "id": "nepali_speakers", "group": "people", "name": "Nepali as mother tongue", "icon": "l-people", "emoji": "🗣️",
            "unit": "share of speakers", "format": "pct", "scale": "linear",
            "domain": domain(nepali_speak), "ramp": RAMP_COOL_WARM, "higher_is": "neutral",
            "source": "cbs_2021",
            "description": "Share whose first language is Nepali (CBS 2021). Karnali 97% at the top; Madhesh only 8% (Maithili, Bhojpuri, Awadhi and Urdu dominate there).",
            "values": nepali_speak,
            "note": "Per-province.",
        },
        {
            "id": "child_marriage", "group": "life", "name": "Child marriage", "icon": "l-life", "emoji": "👧",
            "unit": "women 20-24, married by 18", "format": "pct", "scale": "linear",
            "domain": domain(child_marriage), "ramp": RAMP_RED, "higher_is": "bad",
            "source": "ndhs_2022",
            "description": "Share of women aged 20-24 who were married before age 18 (NDHS 2022). Highest in Madhesh 43% and Koshi 31%; lowest in Bagmati 12%.",
            "values": child_marriage,
            "note": "Per-province.",
        },
        {
            "id": "remittance", "group": "prosperity", "name": "Households getting remittance", "icon": "l-prosperity", "emoji": "💸",
            "unit": "share of households", "format": "pct", "scale": "linear",
            "domain": domain(remittance), "ramp": RAMP_GREEN, "higher_is": "neutral",
            "source": "nlss_iv_2022",
            "description": "Share of households that received a cash or in-kind remittance in the past year (NLSS IV 2022/23). Gandaki tops the list at 48%; remittances equal ~22% of Nepal's GDP.",
            "values": remittance,
            "note": "Per-province.",
        },
        {
            "id": "sex_ratio", "group": "people", "name": "Sex ratio (males / 100 females)", "icon": "l-people", "emoji": "⚥",
            "unit": "males per 100 females", "format": "float", "scale": "linear",
            "domain": domain(sex_ratio), "ramp": RAMP_COOL_WARM, "higher_is": "neutral",
            "source": "cbs_2021",
            "description": "Males per 100 females (CBS 2021). Madhesh > 100 (migrant labour returning); Gandaki 83.8 (Gurkha emigration leaves women-majority villages).",
            "values": sex_ratio,
            "note": "Per-province.",
        },
        {
            "id": "dalit", "group": "people", "name": "Dalit population share", "icon": "l-people", "emoji": "🧑‍🤝‍🧑",
            "unit": "share of population", "format": "pct", "scale": "linear",
            "domain": domain(dalit), "ramp": RAMP_PURPLE, "higher_is": "neutral",
            "source": "cbs_2021",
            "description": "Share recorded as Dalit in CBS 2021. Highest in Karnali 25% and Sudurpashchim 18%.",
            "values": dalit,
            "note": "Per-province.",
        },
        {
            "id": "newar", "group": "people", "name": "Newar population share", "icon": "l-people", "emoji": "🏛️",
            "unit": "share of population", "format": "pct", "scale": "linear",
            "domain": domain(newar), "ramp": RAMP_RED, "higher_is": "neutral",
            "source": "cbs_2021",
            "description": "Share recorded as Newar in CBS 2021. Bagmati 16% (Kathmandu Valley indigenous people); negligible elsewhere.",
            "values": newar,
            "note": "Per-province.",
        },
        {
            "id": "climate", "group": "land", "name": "Climate zone", "icon": "l-land", "emoji": "🌦️",
            "unit": "zone (1 Terai, 2 Hill, 3 Mountain)", "format": "int", "scale": "linear",
            "domain": [1, 3], "ramp": RAMP_EARTH, "higher_is": "neutral",
            "source": "etopo",
            "description": "Nepal's three ecological belts from ETOPO1 elevation: 1 Terai (<700 m), 2 Hill (700–2500 m), 3 Mountain (>2500 m). Government statistics and crops map consistently onto these.",
            "values": climate,
            "note": "Per-hex.",
        },
    ]

    write_web("lenses.json", {
        "vintage": "NSO Census 2021; NSO RNA 2024/25; NLFS 2017/18; NDHS 2022; NPC MPI 2021; ETOPO1",
        "groups": GROUPS,
        "lenses": lenses,
    })
    print(f"    {len(lenses)} lenses "
          f"({sum(1 for l in lenses if 'Per-district' in (l.get('note') or ''))} per-district, "
          f"{sum(1 for l in lenses if 'Per-province' in (l.get('note') or ''))} per-province)")
