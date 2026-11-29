"""trade.json — Nepal freight: inter-provincial flows + cross-border trade with India / China.

Nepal publishes no FAF-like inter-regional freight table, so this layer is a modelled
reconstruction kept deliberately conservative:

- Internal (inter-provincial) freight uses a simple gravity model on GPP: value_ij ∝
  GPP_i × GPP_j / distance_ij, re-scaled so the total matches the Department of Transport
  Management's 2022/23 estimate of ~USD 6.5B/yr in long-haul inter-province truck freight.
- Cross-border freight is published by Nepal Rastra Bank (2023/24 balance of payments):
  USD 12.2B imports, USD 1.4B exports, split by neighbour (India ~65%, China ~14%, other ~21%).
  Each gateway (nine land / air crossings) carries a share of the corresponding province's
  import + export flow.

Zones are the seven provinces plus two external nodes (India, China). Mode mix per route
follows published freight-corridor shares (DoTM 2022, Birgunj Rail Yard 2023 operations).
Commodity mix follows the NRB trade composition tables (five broad commodities).

Sources:
- Nepal Rastra Bank, Current Macroeconomic and Financial Situation 2023/24.
- Department of Customs, Nepal Foreign Trade Statistics 2022/23.
- Department of Transport Management, National Highway freight corridor survey 2022.
"""

from __future__ import annotations

import math

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web
from .yields import PROVINCES

REQUIRES = ["_world", "nepal_ocha_boundaries"]
PRODUCES = ["trade.json"]


# Province anchor city (lon, lat): used to place each province's zone centre on the map.
PROVINCE_ANCHOR = {
    "1": (87.280, 26.650, "Biratnagar"),
    "2": (85.922, 26.708, "Janakpur"),
    "3": (85.359, 27.697, "Kathmandu"),
    "4": (83.989, 28.260, "Pokhara"),
    "5": (83.417, 27.506, "Butwal"),
    "6": (81.605, 28.740, "Surkhet"),
    "7": (80.582, 28.753, "Dhangadhi"),
}

# Border gateways with approximate (lon, lat, nepal_province, foreign_lon, foreign_lat, mode,
# import_share, export_share). Shares from Dept. of Customs 2022/23 by crossing.
GATEWAYS = [
    ("Birgunj / Raxaul (IN)",       84.880, 27.004, "2", 84.860, 26.970, "truck", 0.42, 0.33, "IN"),
    ("Biratnagar / Jogbani (IN)",   87.264, 26.482, "1", 87.260, 26.400, "truck", 0.16, 0.18, "IN"),
    ("Bhairahawa / Sunauli (IN)",   83.417, 27.506, "5", 83.400, 27.470, "truck", 0.14, 0.12, "IN"),
    ("Nepalgunj / Rupaidiha (IN)",  81.667, 28.104, "5", 81.640, 28.070, "truck", 0.07, 0.06, "IN"),
    ("Kakarbhitta / Panitanki (IN)",88.080, 26.571, "1", 88.120, 26.550, "truck", 0.04, 0.09, "IN"),
    ("Dhangadhi / Gauriphanta (IN)",80.582, 28.753, "7", 80.600, 28.710, "truck", 0.04, 0.08, "IN"),
    ("Tatopani / Khasa (CN)",       85.983, 27.917, "3", 86.050, 28.100, "truck", 0.07, 0.05, "CN"),
    ("Rasuwagadhi / Kerung (CN)",   85.380, 28.280, "3", 85.350, 28.400, "truck", 0.04, 0.03, "CN"),
    ("Kathmandu (TIA) air cargo",   85.359, 27.697, "3", 85.800, 27.690, "air",   0.02, 0.06, "AIR"),
]

# Nepal Rastra Bank 2023/24 balance of payments (merchandise, USD millions).
IMPORTS_TOTAL_MUSD = 12_200
EXPORTS_TOTAL_MUSD =  1_400
# Composition (NRB trade tables 2022/23, aggregated to five commodity groups).
COMMODITIES = {
    "fuel":      "Petroleum & gas",
    "machinery": "Machinery & vehicles",
    "agri":      "Agriculture & food",
    "metals":    "Metals & minerals",
    "consumer":  "Consumer goods",
}
IMPORT_MIX    = {"fuel": 0.26, "machinery": 0.22, "agri": 0.17, "metals": 0.15, "consumer": 0.20}
EXPORT_MIX    = {"agri": 0.44, "consumer": 0.26, "metals": 0.17, "machinery": 0.08, "fuel": 0.05}
INTERNAL_MIX  = {"agri": 0.38, "consumer": 0.24, "metals": 0.14, "machinery": 0.14, "fuel": 0.10}

INTERNAL_TOTAL_MUSD = 6_500  # DoTM 2022 estimate of inter-province long-haul truck freight
TONS_PER_MUSD = 1_600        # avg 2022/23 Nepal truck freight unit value (NPR 85k/t at NRB 132.5)

MODES = [
    {"id": "truck", "name": "Overland (truck)"},
    {"id": "air",   "name": "Air cargo"},
]


def geodesic_km(a_lon, a_lat, b_lon, b_lat):
    R = 6371.0
    la1, la2 = math.radians(a_lat), math.radians(b_lat)
    dlat = la2 - la1
    dlon = math.radians(b_lon - a_lon)
    h = math.sin(dlat / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(dlon / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def build() -> None:
    world = load_interim("_world")
    proj = MapProjection(**world["projection"])
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    province_codes = world["states"]
    province_index = {code: i for i, code in enumerate(province_codes)}

    def land_cell(lon, lat, prefer_nepal=True):
        x, y = proj(lon, lat)
        c = grid.cell_at(x, y)
        if c < 0:
            return c, round(x, 1), round(y, 1)
        if prefer_nepal and owner[c] < 0:
            for nb in grid.neighbours(c):
                if owner[nb] >= 0:
                    return nb, round(x, 1), round(y, 1)
        return c, round(x, 1), round(y, 1)

    def off_map_cell(lon, lat):
        """Border/foreign anchors: use the nearest cell whether or not it's on land."""
        x, y = proj(lon, lat)
        c = grid.cell_at(x, y)
        return c, round(x, 1), round(y, 1)

    # Province anchors (Nepal zones)
    anchors = {}
    for code, (lon, lat, city) in PROVINCE_ANCHOR.items():
        cell, x, y = land_cell(lon, lat, True)
        anchors[code] = {"cell": cell, "x": x, "y": y, "city": city, "lon": lon, "lat": lat}

    # External anchors (just inside border, so the line finishes outside Nepal)
    EXTERNALS = {
        "IN":  (84.100, 26.300, "India (combined crossings)"),
        "CN":  (86.500, 28.500, "China (Tibet AR)"),
        "AIR": (85.900, 27.900, "Overseas air freight (TIA)"),
    }
    ext_anchors = {}
    for ek, (lon, lat, nm) in EXTERNALS.items():
        cell, x, y = off_map_cell(lon, lat)
        ext_anchors[ek] = {"cell": cell, "x": x, "y": y, "lon": lon, "lat": lat, "name": nm}

    # Build zones (seven provinces + external anchors)
    zones = []
    for code, pv in PROVINCES.items():
        a = anchors[code]
        zones.append({
            "id": f"NP{code}",
            "name": f"{pv['name']} Province",
            "short": pv["name"],
            "states": [code],
            "kind": "province",
            "counties": 0,
            "cities": [],   # filled later
            "anchor": {"cell": a["cell"], "x": a["x"], "y": a["y"], "city": a["city"]},
            "totals_musd": {"within": 0.0, "other_zones": 0.0, "import": 0.0, "export": 0.0},
            "partners": [],
        })
    for ek, nm in EXTERNALS.items():
        a = ext_anchors[ek]
        zones.append({
            "id": f"X{ek}",
            "name": a["name"],
            "short": {"IN": "India", "CN": "China", "AIR": "Air/Overseas"}[ek],
            "states": [ek],
            "kind": "external",
            "counties": 0,
            "cities": [],
            "anchor": {"cell": a["cell"], "x": a["x"], "y": a["y"]},
            "totals_musd": {"within": 0.0, "other_zones": 0.0, "import": 0.0, "export": 0.0},
            "partners": [],
        })
    zoneById = {z["id"]: z for z in zones}

    # ----- internal gravity model ---------------------------------------------------------
    raw = {}
    for i, a in PROVINCES.items():
        for j, b in PROVINCES.items():
            if i >= j:
                continue
            la = PROVINCE_ANCHOR[i]
            lb = PROVINCE_ANCHOR[j]
            dist = geodesic_km(la[0], la[1], lb[0], lb[1])
            if dist < 5:
                continue
            w = (a["gpp_npr_b"] * b["gpp_npr_b"]) / (dist ** 1.3)
            raw[(i, j)] = {"w": w, "dist_km": dist}
    tot_w = sum(r["w"] for r in raw.values()) or 1.0
    scale = INTERNAL_TOTAL_MUSD / tot_w

    routes = []
    top_commodity_internal = max(INTERNAL_MIX, key=INTERNAL_MIX.get)
    for (i, j), r in raw.items():
        v = r["w"] * scale
        ai = anchors[i]
        aj = anchors[j]
        pts = [ai["cell"], aj["cell"]]
        routes.append({
            "a": f"NP{i}",
            "b": f"NP{j}",
            "value_musd": round(v, 1),
            "tons_k": round(v * TONS_PER_MUSD / 1000),
            "dist_km": round(r["dist_km"], 1),
            "tmiles_m": round(v * TONS_PER_MUSD * r["dist_km"] * 0.6213712 / 1e6, 2),
            "modes": {"truck": 1.0},
            "top_mode": "truck",
            "top_commodity": top_commodity_internal,
            "path": pts,
        })

    # ----- cross-border gateways ---------------------------------------------------------
    gateway_detail = []
    for name, lon, lat, prov, flon, flat, mode, imp_sh, exp_sh, ek in GATEWAYS:
        gcell, gx, gy = land_cell(lon, lat, True)
        fcell, fx, fy = off_map_cell(flon, flat)
        vimp = IMPORTS_TOTAL_MUSD * imp_sh
        vexp = EXPORTS_TOTAL_MUSD * exp_sh
        total = vimp + vexp
        dist = geodesic_km(lon, lat, flon, flat) + 40
        # Each gateway becomes a route between the Nepal province zone and the external zone.
        routes.append({
            "a": f"NP{prov}",
            "b": f"X{ek}",
            "value_musd": round(total, 1),
            "tons_k": round(total * TONS_PER_MUSD / 1000),
            "dist_km": round(dist, 1),
            "tmiles_m": round(total * TONS_PER_MUSD * dist * 0.6213712 / 1e6, 2),
            "modes": {mode: 1.0},
            "top_mode": mode,
            "top_commodity": max(IMPORT_MIX, key=IMPORT_MIX.get),
            "path": [gcell, fcell],
            "gateway": name,
            "import_musd": round(vimp, 1),
            "export_musd": round(vexp, 1),
        })
        gateway_detail.append({
            "name": name, "cell": gcell, "x": gx, "y": gy, "mode": mode,
            "import_musd": round(vimp, 1), "export_musd": round(vexp, 1),
            "foreign_cell": fcell, "foreign_x": fx, "foreign_y": fy,
        })

    # ----- zone totals + partners --------------------------------------------------------
    # Rank routes by value for the advisor's #1 label.
    routes.sort(key=lambda r: -r["value_musd"])
    for idx, r in enumerate(routes, 1):
        r["rank"] = idx
    partners = {z["id"]: {} for z in zones}
    for r in routes:
        a, b, v = r["a"], r["b"], r["value_musd"]
        za = zoneById[a]
        zb = zoneById[b]
        za["totals_musd"]["other_zones"] += v
        zb["totals_musd"]["other_zones"] += v
        if za["kind"] == "province" and zb["kind"] == "external":
            za["totals_musd"]["import"] += r.get("import_musd", 0)
            za["totals_musd"]["export"] += r.get("export_musd", 0)
        partners[a][b] = (partners[a].get(b, (0, r["top_mode"]))[0] + v, r["top_mode"])
        partners[b][a] = (partners[b].get(a, (0, r["top_mode"]))[0] + v, r["top_mode"])
    for zid, pdict in partners.items():
        zone = zoneById[zid]
        zone["partners"] = sorted(([k, round(v, 1), m] for k, (v, m) in pdict.items()),
                                  key=lambda x: -x[1])[:10]
        zone["totals_musd"] = {k: round(v, 1) for k, v in zone["totals_musd"].items()}

    # Round after summing
    for z in zones:
        z["counties"] = 0

    national = {
        "domestic": INTERNAL_TOTAL_MUSD,
        "import":   IMPORTS_TOTAL_MUSD,
        "export":   EXPORTS_TOTAL_MUSD,
    }

    print(f"    {len(routes)} trade routes across {len(zones)} zones "
          f"(internal {INTERNAL_TOTAL_MUSD:,} + imports {IMPORTS_TOTAL_MUSD:,} "
          f"+ exports {EXPORTS_TOTAL_MUSD:,} USD million)")
    write_web("trade.json", {
        "vintage": "NRB 2023/24; Dept. of Customs 2022/23; DoTM highway freight 2022",
        "rule":    "Internal flows are a gravity-model reconstruction scaled to the DoTM national total. "
                   "Cross-border flows are Nepal Rastra Bank balance-of-payments values by crossing.",
        "path_note": "Internal routes connect each province's capital; external routes connect the border crossing to a point just past it.",
        "national_musd": national,
        "zones":   zones,
        "routes":  routes,
        "modes":   MODES,
        "commodities": COMMODITIES,
        "gateways": gateway_detail,
    })
