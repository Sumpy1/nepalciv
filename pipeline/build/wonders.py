"""wonders.json: UNESCO World Heritage sites, national parks and signature peaks.

All hardcoded from public lists. No fetch step. The frontend draws each row at its hex,
sized by rank. For protected areas with cells[], the hex art tints the whole set.
"""

from __future__ import annotations

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web

REQUIRES = ["_world"]
PRODUCES = ["wonders.json"]

# UNESCO World Heritage Sites in Nepal (4, all inscribed before 1997).
UNESCO = [
    {"id": "whs-ktm-durbar",  "name": "Kathmandu Durbar Square", "lon": 85.3078, "lat": 27.7042, "kind": "cultural", "rank": 1,
     "description": "The old royal palace of the Kathmandu Kingdom; part of the Kathmandu Valley UNESCO inscription of 1979."},
    {"id": "whs-patan-durbar","name": "Patan Durbar Square",    "lon": 85.3251, "lat": 27.6727, "kind": "cultural", "rank": 1,
     "description": "The royal palace of the Patan (Lalitpur) Kingdom; Newar architecture at its densest."},
    {"id": "whs-bkt-durbar",  "name": "Bhaktapur Durbar Square","lon": 85.4280, "lat": 27.6722, "kind": "cultural", "rank": 1,
     "description": "The best-preserved of the three medieval Newar royal squares (Kathmandu Valley WHS)."},
    {"id": "whs-pashupati",   "name": "Pashupatinath Temple",    "lon": 85.3486, "lat": 27.7106, "kind": "cultural", "rank": 1,
     "description": "The riverside temple complex sacred to Shiva on the Bagmati (Kathmandu Valley WHS)."},
    {"id": "whs-boudha",      "name": "Boudhanath Stupa",        "lon": 85.3620, "lat": 27.7215, "kind": "cultural", "rank": 1,
     "description": "The great Mahayana stupa east of Kathmandu, sacred to Tibetan and Himalayan Buddhists."},
    {"id": "whs-swayambhu",   "name": "Swayambhunath",           "lon": 85.2904, "lat": 27.7149, "kind": "cultural", "rank": 1,
     "description": "The hilltop 'Monkey Temple' overlooking Kathmandu, one of the oldest Buddhist monuments in the valley."},
    {"id": "whs-changu",      "name": "Changu Narayan",          "lon": 85.4290, "lat": 27.7156, "kind": "cultural", "rank": 1,
     "description": "The oldest Hindu temple still in use in Nepal (5th-century Licchavi stonework)."},
    {"id": "whs-lumbini",     "name": "Lumbini",                 "lon": 83.2767, "lat": 27.4833, "kind": "cultural", "rank": 1,
     "description": "The birthplace of the Buddha, inscribed 1997 as the Sacred Garden around the Ashoka pillar."},
    {"id": "whs-sagarmatha",  "name": "Sagarmatha National Park","lon": 86.8500, "lat": 27.9881, "kind": "natural",  "rank": 1,
     "description": "The Khumbu valley, Mount Everest and surrounding peaks; inscribed 1979."},
    {"id": "whs-chitwan",     "name": "Chitwan National Park",   "lon": 84.3333, "lat": 27.5333, "kind": "natural",  "rank": 1,
     "description": "The last subtropical lowland forest of the inner Terai; one-horned rhino and Bengal tiger. Inscribed 1984."},
]

# Twelve national parks (DNPWC), approximate HQ coordinates.
NATIONAL_PARKS = [
    {"id": "np-chitwan",         "name": "Chitwan NP",               "lon": 84.33, "lat": 27.53, "rank": 2},
    {"id": "np-bardiya",         "name": "Bardiya NP",               "lon": 81.37, "lat": 28.42, "rank": 3},
    {"id": "np-sagarmatha",      "name": "Sagarmatha NP",            "lon": 86.85, "lat": 27.98, "rank": 2},
    {"id": "np-langtang",        "name": "Langtang NP",              "lon": 85.52, "lat": 28.19, "rank": 3},
    {"id": "np-rara",            "name": "Rara NP",                  "lon": 82.07, "lat": 29.52, "rank": 4},
    {"id": "np-shey-phoksundo",  "name": "Shey Phoksundo NP",        "lon": 82.95, "lat": 29.19, "rank": 3},
    {"id": "np-khaptad",         "name": "Khaptad NP",               "lon": 81.17, "lat": 29.33, "rank": 5},
    {"id": "np-makalu-barun",    "name": "Makalu Barun NP",          "lon": 87.09, "lat": 27.85, "rank": 3},
    {"id": "np-shivapuri",       "name": "Shivapuri Nagarjun NP",    "lon": 85.37, "lat": 27.80, "rank": 5},
    {"id": "np-banke",           "name": "Banke NP",                 "lon": 81.90, "lat": 28.17, "rank": 5},
    {"id": "np-shuklaphanta",    "name": "Shuklaphanta NP",          "lon": 80.17, "lat": 28.83, "rank": 4},
    {"id": "np-parsa",           "name": "Parsa NP",                 "lon": 84.73, "lat": 27.33, "rank": 5},
]

# Eight-thousanders (peaks above 8,000 m) in Nepal, all treated as landmark wonders.
EIGHT_THOUSANDERS = [
    {"id": "pk-everest",       "name": "Sagarmatha (Mount Everest)", "lon": 86.9253, "lat": 27.9881, "elev_m": 8849, "rank": 1},
    {"id": "pk-kangchenjunga", "name": "Kangchenjunga",              "lon": 88.1475, "lat": 27.7025, "elev_m": 8586, "rank": 2},
    {"id": "pk-lhotse",        "name": "Lhotse",                     "lon": 86.9330, "lat": 27.9617, "elev_m": 8516, "rank": 3},
    {"id": "pk-makalu",        "name": "Makalu",                     "lon": 87.0881, "lat": 27.8897, "elev_m": 8485, "rank": 4},
    {"id": "pk-chooyu",        "name": "Cho Oyu",                    "lon": 86.6608, "lat": 28.0942, "elev_m": 8188, "rank": 5},
    {"id": "pk-dhaulagiri",    "name": "Dhaulagiri",                 "lon": 83.4931, "lat": 28.6983, "elev_m": 8167, "rank": 6},
    {"id": "pk-manaslu",       "name": "Manaslu",                    "lon": 84.5600, "lat": 28.5500, "elev_m": 8163, "rank": 7},
    {"id": "pk-annapurna",     "name": "Annapurna I",                "lon": 83.8203, "lat": 28.5956, "elev_m": 8091, "rank": 8},
]

RULES = [
    {"id": "unesco",  "name": "UNESCO World Heritage Site", "description": "Inscribed by UNESCO on its World Heritage List."},
    {"id": "park",    "name": "National park",              "description": "National park gazetted by the Government of Nepal (DNPWC)."},
    {"id": "peak",    "name": "Eight-thousander",           "description": "Peak whose summit is above 8,000 m above sea level."},
]


def snap(grid: HexGrid, owner, proj, lon, lat):
    x, y = proj(lon, lat)
    c = grid.cell_at(x, y)
    if c < 0:
        return c, round(x, 1), round(y, 1)
    if owner[c] >= 0:
        return c, round(x, 1), round(y, 1)
    # a peak that falls on a hex marked foreign (border): accept the nearest Nepal neighbour
    for nb in grid.neighbours(c):
        if owner[nb] >= 0:
            return nb, round(x, 1), round(y, 1)
    return c, round(x, 1), round(y, 1)


def build() -> None:
    world = load_interim("_world")
    proj = MapProjection(**world["projection"])
    grid = HexGrid(**world["grid"])
    owner = world["owner"]

    wonders = []
    for w in UNESCO:
        c, x, y = snap(grid, owner, proj, w["lon"], w["lat"])
        if c < 0:
            continue
        wonders.append({**w, "rule": "unesco", "cell": c, "x": x, "y": y})
    for p in NATIONAL_PARKS:
        c, x, y = snap(grid, owner, proj, p["lon"], p["lat"])
        if c < 0:
            continue
        wonders.append({**p, "kind": "natural", "rule": "park", "cell": c, "x": x, "y": y})
    for pk in EIGHT_THOUSANDERS:
        c, x, y = snap(grid, owner, proj, pk["lon"], pk["lat"])
        if c < 0:
            continue
        wonders.append({**pk, "kind": "landmark", "rule": "peak", "cell": c, "x": x, "y": y})

    # dedupe cells so two wonders don't share a hex (keep the one with better rank)
    seen = {}
    for w in sorted(wonders, key=lambda w: w.get("rank", 99)):
        if w["cell"] in seen:
            continue
        seen[w["cell"]] = w
    wonders = list(seen.values())

    print(f"    {len(wonders)} wonders ({sum(1 for x in wonders if x['rule']=='unesco')} UNESCO, "
          f"{sum(1 for x in wonders if x['rule']=='park')} parks, "
          f"{sum(1 for x in wonders if x['rule']=='peak')} 8k peaks)")
    write_web("wonders.json", {
        "vintage": "UNESCO WHL; DNPWC national park list; Nepal Himalayan survey",
        "rules": RULES,
        "wonders": wonders,
    })
