"""resources.json: tile resources — hydropower sites + major agricultural crops.

Nepal's two biggest natural-resource stories are hydropower and tea/cardamom
cultivation, with rice and sugarcane dominating the Terai. All sites are
hardcoded from public listings (WRI GPP, NTCDB, MoALD district briefs).
"""

from __future__ import annotations

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web

REQUIRES = ["_world", "nepal_ocha_boundaries"]
PRODUCES = ["resources.json"]

TYPES = [
    {"id": "hydro",       "name": "Hydropower",     "icon": "r-hydro",   "color": "#3a80b0", "category": "energy",  "unit": "MW",
     "threshold": 10,
     "description": "Hydroelectric generating stations above 10 MW (WRI Global Power Plant DB 1.3.0, Nepal rows)."},
    {"id": "tea",         "name": "Tea",            "icon": "r-tea",     "color": "#4f7a35", "category": "agri",    "unit": "tonnes/yr",
     "threshold": 0,
     "description": "Districts growing orthodox and CTC tea at commercial scale (NTCDB Nepal Tea Board figures, 2021)."},
    {"id": "cardamom",    "name": "Large cardamom", "icon": "r-herb",    "color": "#8a6ca0", "category": "agri",    "unit": "tonnes/yr",
     "threshold": 0,
     "description": "Large cardamom (alainchi) producing districts (MoALD 2021; Nepal supplies most of the global large-cardamom crop)."},
    {"id": "rice",        "name": "Rice",           "icon": "r-grain",   "color": "#c2b84e", "category": "agri",    "unit": "tonnes/yr",
     "threshold": 50000,
     "description": "Major rice-producing districts in the Terai and inner Terai (MoALD 2021)."},
    {"id": "sugarcane",   "name": "Sugarcane",      "icon": "r-cane",    "color": "#b4d04e", "category": "agri",    "unit": "tonnes/yr",
     "threshold": 50000,
     "description": "Districts with large sugarcane crops, feeding Nepal's sugar mills (MoALD 2021)."},
]

# Hydropower plants (WRI GPP DB 1.3.0; same as the infrastructure layer uses).
HYDRO = [
    ("Upper Tamakoshi",   86.1844, 27.6500, 456),
    ("Kaligandaki A",     83.6117, 27.8667, 144),
    ("Likhu A",           86.4500, 27.5000,  51),
    ("Lower Solu",        86.4830, 27.3500,  82),
    ("Middle Marsyangdi", 84.3800, 28.3600,  70),
    ("Marsyangdi",        84.4000, 27.9833,  69),
    ("Kulekhani I",       85.1667, 27.5833,  60),
    ("Khimti I",          86.2170, 27.6000,  60),
    ("Upper Bhote Koshi", 85.9833, 27.9167,  45),
    ("Bhotekoshi",        85.9830, 27.9170,  36),
    ("Kulekhani II",      85.1667, 27.5500,  32),
    ("Trishuli",          85.1500, 27.9167,  24),
    ("Chilime",           85.3030, 28.1500,  22),
    ("Modi",              83.7310, 28.3810,  14),
    ("Devighat",          85.1667, 27.9000,  14),
]

# Agricultural resources: (name_of_district, approx_lon, approx_lat, annual_tonnes)
TEA = [
    ("Ilam",       87.9336, 26.9091, 14_200),
    ("Panchthar",  87.7483, 27.1500,  6_800),
    ("Jhapa",      88.0796, 26.5708, 18_500),
    ("Dhankuta",   87.3428, 26.9833,  3_100),
    ("Terhathum",  87.5550, 27.1400,  1_500),
    ("Sindhupalchok", 85.7000, 27.9500,   900),
    ("Kaski",      84.0000, 28.2000,   450),
]

CARDAMOM = [
    ("Taplejung",     87.6694, 27.3500, 5_200),
    ("Panchthar",     87.7483, 27.1500, 4_000),
    ("Sankhuwasabha", 87.3000, 27.3500, 3_300),
    ("Ilam",          87.9336, 26.9091, 2_100),
    ("Terhathum",     87.5550, 27.1400, 1_100),
    ("Bhojpur",       87.0450, 27.1700,   900),
]

RICE = [
    # District, lon, lat, tonnes/year (approx MoALD 2020/21)
    ("Jhapa",     88.0796, 26.5708, 290_000),
    ("Morang",    87.4800, 26.6600, 340_000),
    ("Sunsari",   87.2800, 26.6500, 220_000),
    ("Saptari",   86.9500, 26.6000, 220_000),
    ("Siraha",    86.2000, 26.6500, 190_000),
    ("Dhanusa",   85.9225, 26.7088, 180_000),
    ("Mahottari", 85.7970, 26.8680, 160_000),
    ("Sarlahi",   85.5520, 26.9800, 220_000),
    ("Rautahat",  85.3200, 26.9800, 160_000),
    ("Bara",      85.0200, 27.0400, 180_000),
    ("Parsa",     84.8800, 27.0040, 130_000),
    ("Chitawan",  84.4294, 27.6781, 190_000),
    ("Rupandehi", 83.4165, 27.5058, 230_000),
    ("Kapilbastu",83.0580, 27.5540, 190_000),
    ("Kailali",   81.0000, 28.6800, 290_000),
    ("Bardiya",   81.4100, 28.3100, 220_000),
    ("Banke",     81.6670, 28.1036, 140_000),
    ("Dang",      82.3000, 28.0100, 170_000),
    ("Kanchanpur",80.1800, 28.8300, 140_000),
]

SUGARCANE = [
    ("Sarlahi",   85.5520, 26.9800,  600_000),
    ("Mahottari", 85.7970, 26.8680,  280_000),
    ("Rautahat",  85.3200, 26.9800,  580_000),
    ("Bara",      85.0200, 27.0400,  300_000),
    ("Parsa",     84.8800, 27.0040,  180_000),
    ("Dhanusa",   85.9225, 26.7088,  170_000),
    ("Kailali",   81.0000, 28.6800,  210_000),
    ("Banke",     81.6670, 28.1036,  120_000),
]


def snap(grid: HexGrid, owner, proj, lon, lat):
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
    province_codes = world["states"]  # list of 7 codes in province index order
    ABBR = {"1": "KO", "2": "MD", "3": "BA", "4": "GA", "5": "LU", "6": "KA", "7": "SW"}

    def prov_abbr(cell_idx: int) -> str | None:
        """Province abbreviation for a land cell, else None."""
        if cell_idx < 0 or owner[cell_idx] < 0:
            return None
        return ABBR.get(province_codes[owner[cell_idx]])

    items = []
    for name, lon, lat, mw in HYDRO:
        c, x, y = snap(grid, owner, proj, lon, lat)
        if c < 0:
            continue
        items.append({"type": "hydro", "name": name, "value": mw, "cell": c, "x": x, "y": y,
                      "state": prov_abbr(c)})
    for src, tname in [(TEA, "tea"), (CARDAMOM, "cardamom"), (RICE, "rice"), (SUGARCANE, "sugarcane")]:
        for name, lon, lat, val in src:
            c, x, y = snap(grid, owner, proj, lon, lat)
            if c < 0:
                continue
            items.append({"type": tname, "name": name, "value": val, "cell": c, "x": x, "y": y,
                          "state": prov_abbr(c)})

    # Build summary.national = per-type {value, count} that the Energy advisor consumes.
    national = {}
    by_type = {}
    for it in items:
        by_type[it["type"]] = by_type.get(it["type"], 0) + 1
        rec = national.setdefault(it["type"], {"value": 0, "count": 0})
        rec["value"] += it.get("value") or 0
        rec["count"] += 1
    for t in national.values():
        t["value"] = round(t["value"])

    print(f"    {len(items)} resource sites: " + ", ".join(f"{k} {v}" for k, v in by_type.items()))
    write_web("resources.json", {
        "vintage": "WRI GPP 1.3.0; NTCDB 2021; MoALD 2020/21",
        "types": TYPES,
        "items": items,
        "summary": {
            "national": national,
            "note": "Totals of the mapped sites only. Hydropower sum excludes plants below 10 MW.",
        },
    })
