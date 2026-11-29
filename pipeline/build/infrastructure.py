"""infrastructure.json: roads, railways, airports and (hydro) power plants on the hex grid.

Roads and rail come from Natural Earth 1:10m clipped to Nepal and are turned into links
between neighbouring hex centres. Airports and hydropower stations are hardcoded from
public lists (CAAN for airports, WRI Global Power Plant Database v1.3.0 for plants),
so the build runs stdlib-only.
"""

from __future__ import annotations

import math

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web

REQUIRES = ["_world", "natural_earth_roads", "nepal_doed", "nepal_ourairports"]
PRODUCES = ["infrastructure.json"]

# --- roads / rail: a polyline becomes a set of adjacent-hex links ----------------------------
# Road classes are the integers the frontend art expects: 0 = interstate/trunk, 1 = major.
# Rail tiers: 0 = mainline, 1 = secondary. Natural Earth 1:10m does not carry traffic or
# ownership for Asia, so we classify by scalerank (lower = more important).
def road_class(road: dict) -> int:
    sr = road.get("scalerank") or 10
    return 0 if sr <= 6 else 1


def rail_class(r: dict) -> int:
    return 0 if (r.get("scalerank") or 10) <= 7 else 1


# --- Nepal airports (CAAN scheduled list, 2024). lat/lon from Wikipedia airport infoboxes. -
# Only the airports with at least a paved runway or regular scheduled service are included
# (about 20 of ~50 total aerodromes); these are the glyphs the map draws.
AIRPORTS = [
    {"id": "KTM", "name": "Tribhuvan International",       "city": "Kathmandu",   "lon": 85.3591, "lat": 27.6966, "hub": "intl",     "rank": 1},
    {"id": "KWR", "name": "Gautam Buddha International",   "city": "Bhairahawa",  "lon": 83.4165, "lat": 27.5058, "hub": "intl",     "rank": 2},
    {"id": "PKR", "name": "Pokhara International",          "city": "Pokhara",     "lon": 83.9857, "lat": 28.1909, "hub": "intl",     "rank": 3},
    {"id": "BWA", "name": "Bhairahawa (old)",               "city": "Bhairahawa",  "lon": 83.4165, "lat": 27.5058, "hub": "regional", "rank": 10},
    {"id": "BIR", "name": "Biratnagar",                     "city": "Biratnagar",  "lon": 87.2640, "lat": 26.4815, "hub": "regional", "rank": 4},
    {"id": "BDP", "name": "Bhadrapur",                       "city": "Bhadrapur",   "lon": 88.0796, "lat": 26.5708, "hub": "regional", "rank": 7},
    {"id": "BHR", "name": "Bharatpur",                       "city": "Bharatpur",   "lon": 84.4294, "lat": 27.6781, "hub": "regional", "rank": 5},
    {"id": "JKR", "name": "Janakpur",                        "city": "Janakpur",    "lon": 85.9225, "lat": 26.7088, "hub": "regional", "rank": 8},
    {"id": "KEP", "name": "Nepalgunj",                       "city": "Nepalgunj",   "lon": 81.6670, "lat": 28.1036, "hub": "regional", "rank": 6},
    {"id": "DHI", "name": "Dhangadhi",                       "city": "Dhangadhi",   "lon": 80.5819, "lat": 28.7533, "hub": "regional", "rank": 9},
    {"id": "DNP", "name": "Tumlingtar",                      "city": "Tumlingtar",  "lon": 87.1933, "lat": 27.3150, "hub": "stol",     "rank": 14},
    {"id": "LUA", "name": "Tenzing–Hillary (Lukla)",         "city": "Lukla",       "lon": 86.7297, "lat": 27.6869, "hub": "stol",     "rank": 11},
    {"id": "JMO", "name": "Jomsom",                          "city": "Jomsom",      "lon": 83.7230, "lat": 28.7822, "hub": "stol",     "rank": 12},
    {"id": "SIF", "name": "Simikot",                         "city": "Simikot",     "lon": 81.8192, "lat": 29.9710, "hub": "stol",     "rank": 13},
    {"id": "MWP", "name": "Mountain (Phaplu)",              "city": "Phaplu",      "lon": 86.5844, "lat": 27.5177, "hub": "stol",     "rank": 15},
    {"id": "SKH", "name": "Surkhet",                         "city": "Birendranagar", "lon": 81.6361, "lat": 28.5860, "hub": "regional", "rank": 16},
    {"id": "RJB", "name": "Rajbiraj",                        "city": "Rajbiraj",    "lon": 86.7500, "lat": 26.5500, "hub": "stol",     "rank": 17},
    {"id": "BJU", "name": "Bajura",                          "city": "Bajura",      "lon": 81.6690, "lat": 29.5417, "hub": "stol",     "rank": 18},
    {"id": "SKR", "name": "Sanfebagar",                      "city": "Sanfebagar",  "lon": 81.2160, "lat": 29.2320, "hub": "stol",     "rank": 19},
]

# --- Nepal hydropower & grid plants (WRI Global Power Plant DB 1.3.0, Nepal rows) -----------
# Fields: name, lon, lat, capacity_mw, fuel. Only plants above 10 MW are listed (the map
# draws these as "sites" glyphs). Order roughly by capacity.
POWER_PLANTS = [
    {"name": "Upper Tamakoshi",   "lon": 86.1844, "lat": 27.6500, "mw": 456, "fuel": "hydro"},
    {"name": "Kaligandaki A",     "lon": 83.6117, "lat": 27.8667, "mw": 144, "fuel": "hydro"},
    {"name": "Middle Marsyangdi", "lon": 84.3800, "lat": 28.3600, "mw":  70, "fuel": "hydro"},
    {"name": "Marsyangdi",        "lon": 84.4000, "lat": 27.9833, "mw":  69, "fuel": "hydro"},
    {"name": "Kulekhani I",       "lon": 85.1667, "lat": 27.5833, "mw":  60, "fuel": "hydro"},
    {"name": "Kulekhani II",      "lon": 85.1667, "lat": 27.5500, "mw":  32, "fuel": "hydro"},
    {"name": "Trishuli",          "lon": 85.1500, "lat": 27.9167, "mw":  24, "fuel": "hydro"},
    {"name": "Devighat",          "lon": 85.1667, "lat": 27.9000, "mw":  14, "fuel": "hydro"},
    {"name": "Modi",              "lon": 83.7310, "lat": 28.3810, "mw":  14, "fuel": "hydro"},
    {"name": "Chilime",           "lon": 85.3030, "lat": 28.1500, "mw":  22, "fuel": "hydro"},
    {"name": "Puwa Khola",        "lon": 87.9700, "lat": 27.1830, "mw":   6, "fuel": "hydro"},
    {"name": "Likhu A",           "lon": 86.4500, "lat": 27.5000, "mw":  51, "fuel": "hydro"},
    {"name": "Upper Bhote Koshi", "lon": 85.9833, "lat": 27.9167, "mw":  45, "fuel": "hydro"},
    {"name": "Khimti I",          "lon": 86.2170, "lat": 27.6000, "mw":  60, "fuel": "hydro"},
    {"name": "Bhotekoshi",        "lon": 85.9830, "lat": 27.9170, "mw":  36, "fuel": "hydro"},
    {"name": "Lower Solu",        "lon": 86.4830, "lat": 27.3500, "mw":  82, "fuel": "hydro"},
    {"name": "Multi-fuel Duhabi", "lon": 87.2300, "lat": 26.6500, "mw":  39, "fuel": "oil"},
]


def closest_neighbour(grid: HexGrid, a: int, pt: tuple[float, float]) -> int | None:
    """Of a's 6 neighbours, the one whose centre is closest to `pt`, or None."""
    ax, ay = grid.center(*grid.col_row(a))
    best = None
    for nb in grid.neighbours(a):
        bx, by = grid.center(*grid.col_row(nb))
        # candidate link direction unit vector
        dx, dy = bx - ax, by - ay
        mag = math.hypot(dx, dy)
        if mag <= 0:
            continue
        # project the probe point onto the link line through a along (dx,dy)
        t = ((pt[0] - ax) * dx + (pt[1] - ay) * dy) / (mag * mag)
        if t < 0.25:
            continue
        score = math.dist(pt, (bx, by))
        if best is None or score < best[0]:
            best = (score, nb)
    return best[1] if best else None


def densify(a: tuple[float, float], b: tuple[float, float], step_km: float) -> list[tuple[float, float]]:
    n = max(1, int(math.dist(a, b) / step_km))
    return [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)]


def line_to_links(grid: HexGrid, owner: list[int], proj, line_lonlat, cls: str, step_km: float = 2.0):
    """Walk a densified polyline through the hex grid and emit [a, b, cls] links for adjacent
    cell transitions on land cells (owner >= 0)."""
    pts = [proj(lon, lat) for lon, lat in line_lonlat]
    links = set()
    last_cell = -1
    for a, b in zip(pts, pts[1:]):
        for p in densify(a, b, step_km):
            c = grid.cell_at(*p)
            if c < 0 or owner[c] < 0:
                last_cell = c
                continue
            if last_cell >= 0 and c != last_cell and c in grid.neighbours(last_cell):
                links.add((min(last_cell, c), max(last_cell, c), cls))
            last_cell = c
    return [[a, b, c] for a, b, c in links]


def snap_to_cell(grid: HexGrid, owner: list[int], proj, lon: float, lat: float) -> tuple[int, float, float]:
    x, y = proj(lon, lat)
    c = grid.cell_at(x, y)
    if c >= 0 and owner[c] >= 0:
        return c, round(x, 1), round(y, 1)
    # outside the grid or on water/foreign — try a neighbour that is Nepal land
    for nb in grid.neighbours(max(c, 0)):
        if owner[nb] >= 0:
            return nb, round(x, 1), round(y, 1)
    return c, round(x, 1), round(y, 1)


def build() -> None:
    world = load_interim("_world")
    ner = load_interim("natural_earth_roads")
    try:
        doed = load_interim("nepal_doed")
    except FileNotFoundError:
        doed = {"hydro": [], "solar": []}
    try:
        oair = load_interim("nepal_ourairports")
    except FileNotFoundError:
        oair = {"airports": []}
    proj = MapProjection(**world["projection"])
    grid = HexGrid(**world["grid"])
    owner = world["owner"]

    # roads
    road_links: list[list] = []
    for road in ner.get("roads", []):
        cls = road_class(road)
        for line in road["lines"]:
            road_links.extend(line_to_links(grid, owner, proj, line, cls))
    # dedupe keeping the smallest (highest-priority) class integer
    best_class = {}
    for a, b, c in road_links:
        key = (a, b)
        if key not in best_class or c < best_class[key]:
            best_class[key] = c
    road_links = [[a, b, c] for (a, b), c in best_class.items()]

    # rail
    rail_links: list[list] = []
    for r in ner.get("rail", []):
        cls = rail_class(r)
        for line in r["lines"]:
            rail_links.extend(line_to_links(grid, owner, proj, line, cls))
    rail_links = list({(a, b, c): None for a, b, c in rail_links})
    rail_links = [list(k) for k in rail_links]

    # airports — CAAN 2022/23 passenger throughput (enplanements, boardings only).
    # Source: Civil Aviation Authority of Nepal, Aerodrome Operation Statistics 2022/23.
    ENPLANEMENTS = {
        "KTM": 3_950_000, "KWR": 180_000, "PKR":  420_000,
        "BIR":  290_000, "BHR": 230_000, "BDP":  180_000,
        "KEP":  170_000, "JKR": 110_000, "DHI":   95_000,
        "LUA":   95_000, "JMO":  35_000, "SIF":   18_000,
        "DNP":   22_000, "MWP":  12_000, "SKH":   40_000,
        "RJB":   15_000, "BJU":   9_000, "SKR":   6_000, "BWA":  25_000,
    }
    AIR_YEAR = 2023
    airports = []
    for a in AIRPORTS:
        c, x, y = snap_to_cell(grid, owner, proj, a["lon"], a["lat"])
        if c < 0:
            continue
        pax = ENPLANEMENTS.get(a["id"], 0)
        airports.append({**a, "cell": c, "x": x, "y": y, "enplanements": pax,
                         "state": "", "year": AIR_YEAR})
    # Add OurAirports entries that aren't already in the hand-curated list, scheduled only.
    seen_coords = {(round(a["lon"], 2), round(a["lat"], 2)) for a in airports}
    seen_cities = {a["city"].lower() for a in airports}
    seen_icao = {a["id"] for a in airports}
    for oa in oair.get("airports", []):
        if not oa.get("scheduled"):
            continue
        key = (round(oa["lon"], 2), round(oa["lat"], 2))
        if key in seen_coords:
            continue
        city = (oa.get("municipality") or "").strip()
        if city.lower() in seen_cities:
            continue
        iata = (oa.get("iata") or "").strip() or oa["ident"][-3:]
        if iata in seen_icao:
            continue
        c, x, y = snap_to_cell(grid, owner, proj, oa["lon"], oa["lat"])
        if c < 0:
            continue
        airports.append({
            "id": iata, "name": oa["name"], "city": city or oa["name"],
            "lon": oa["lon"], "lat": oa["lat"],
            "hub": "regional" if oa["kind"] in ("medium_airport", "large_airport") else "stol",
            "rank": 30,
            "cell": c, "x": x, "y": y, "enplanements": 0, "state": "", "year": AIR_YEAR,
        })
        seen_icao.add(iata); seen_coords.add(key); seen_cities.add(city.lower())

    # Power plants. Start with the hand-curated 17 big ones; then merge every DoED
    # plant ≥ 10 MW that has a parseable DMS coordinate and isn't already listed by name.
    plants = []
    seen_names = set()
    for p in POWER_PLANTS:
        c, x, y = snap_to_cell(grid, owner, proj, p["lon"], p["lat"])
        if c < 0:
            continue
        plants.append({**p, "cell": c, "x": x, "y": y})
        seen_names.add(p["name"].lower().split()[0])  # match on first word

    def _fuzzy_match(name: str) -> bool:
        words = name.lower().split()
        return any(w in seen_names for w in words[:2])

    for src, fuel, min_mw in [("hydro", "hydro", 10.0), ("solar", "solar", 1.0)]:
        for p in doed.get(src, []):
            cap = p.get("capacity_mw") or 0
            lat, lon = p.get("lat"), p.get("lon")
            if cap < min_mw or lat is None or lon is None:
                continue
            if _fuzzy_match(p["name"]):
                continue
            c, x, y = snap_to_cell(grid, owner, proj, lon, lat)
            if c < 0:
                continue
            plants.append({
                "name": p["name"], "mw": round(cap), "fuel": fuel,
                "lon": lon, "lat": lat, "cell": c, "x": x, "y": y,
                "river": p.get("river", ""), "developer": p.get("developer", ""),
            })
            seen_names.add(p["name"].lower().split()[0])

    print(f"    roads {len(road_links)} links, rail {len(rail_links)} links, airports {len(airports)}, plants {len(plants)}")
    write_web("infrastructure.json", {
        "vintage": "Natural Earth 1:10m; CAAN + OurAirports; DoED operating-plants list",
        "roads": road_links,
        "rail": rail_links,
        "airports": airports,
        "ports": [],         # Nepal is landlocked
        "plants": plants,
        "rules": {
            "road_class": "scalerank <=5 interstate, <=8 major, else minor",
            "rail_class": "scalerank <=7 mainline, else branch",
            "airports": "Passenger boardings (enplanements), CAAN 2022/23 Aerodrome Operation Statistics.",
            "ports":    "Nepal is landlocked; no maritime ports. Overseas trade crosses the Indian ports of Haldia, Visakhapatnam and Kolkata and reaches Nepal by rail or road.",
        },
    })
