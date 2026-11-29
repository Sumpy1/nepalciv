"""The map itself: hex grid, land/water, relief, land cover, provinces, districts, rivers.

Also saves an interim "_world" (grid + projection + per-cell province/district/water/cover)
so the other builders can drop their data onto the same hexes.

Nepal is landlocked so OCEAN/COAST are never used; water hexes are lakes only.
Land cover is synthesised from elevation (Terai → forest, mid-hills → mixed forest,
high hills → scrub / barren, >5500 m → ice) because stdlib-only Python cannot read the
relevant raster datasets (ESA WorldCover, Copernicus Global Land Cover).
"""

from __future__ import annotations

import math
from collections import Counter

from ..core.geo import Albers, MapProjection, Shape, ShapeIndex
from ..core.hexgrid import SQRT3, HexGrid
from ..core.store import load_interim, save_interim, write_web

REQUIRES = ["nepal_ocha_boundaries", "natural_earth", "etopo"]
PRODUCES = ["_world", "world.json"]

HEX_RADIUS_KM = 5.0
MARGIN_KM = 40.0

# Cell owner codes (besides province index >= 0)
WATER, FOREIGN = -1, -2

# --- tables (written to world.json so the frontend and Almanac read one definition) ---------

LAND, OCEAN, COAST, LAKE = range(4)
LAKE_SHARE = 0.5  # share of a hex's lattice points that must fall in a lake polygon to count as lake
WATER_TABLE = [
    {"id": LAND, "name": "Land", "rule": "The hex centre falls inside a Nepal province, or the centre sits in foreign land (India, China) and is treated as land for drawing."},
    {"id": OCEAN, "name": "Ocean", "color": "#1b4266", "rule": "Nepal is landlocked; this class is never used but kept for frontend compatibility."},
    {"id": COAST, "name": "Coast", "color": "#2d6d97", "rule": "Nepal is landlocked; this class is never used but kept for frontend compatibility."},
    {"id": LAKE, "name": "Lake", "color": "#3a80b0", "rule": f"At least {int(LAKE_SHARE*100)}% of the hex's sample points fall inside a Natural Earth 1:50m lake polygon."},
]

WATER_NOTE = (
    "GADM Nepal outlines (ADM1 / ADM2) and Natural Earth 1:50m country and lake outlines don't meet exactly. "
    "A hex whose centre is inside a Nepal province is always land; a hex whose centre falls outside Nepal "
    "but inside a Natural Earth country (India, China, Bhutan, Bangladesh) is foreign land; everything else "
    "is treated as lake / sea."
)

FLAT, HILLS, MOUNTAINS, PEAKS = range(4)
RELIEF_TABLE = [
    {"id": FLAT, "name": "Flat", "rule": "Elevation standard deviation under 80 m and mean under 800 m (the Terai belt)."},
    {"id": HILLS, "name": "Hills", "rule": "Elevation standard deviation ≥ 80 m, or mean elevation 800–2500 m (Siwaliks and middle hills)."},
    {"id": MOUNTAINS, "name": "Mountains", "rule": "Elevation standard deviation ≥ 400 m, or mean elevation 2500–4500 m (higher hills and the lower Himalaya)."},
    {"id": PEAKS, "name": "Peaks", "rule": "Mean elevation ≥ 4500 m (the alpine and the High Himalaya)."},
]
RELIEF_NOTE = (
    "From ETOPO1 samples (~3.7 km apart, about 5-10 per hex). Water hexes are always flat."
)

# Cover ids are fixed by docs/DATA_CONTRACTS.md; we reuse the same ids for the frontend art.
#   id, key, name, colour, rule.
# Nepal rules synthesise land cover from mean elevation (metres above sea level), because
# we don't ship a parsed landcover raster in this walking skeleton.
COVER = [
    (1, "forest_deciduous", "Siwalik sal forest", "#4f7a35", "Mean elevation 300–1500 m (Siwaliks, outer hills): sal and sub-tropical hill forest."),
    (3, "forest_mixed",     "Mid-hill forest",    "#436d36", "Mean elevation 1500–3000 m (middle hills): temperate broadleaf and conifer forest."),
    (4, "scrub",            "Alpine scrub",       "#9fae7a", "Mean elevation 3000–4000 m: rhododendron scrub and alpine meadow."),
    (5, "grassland",        "High pasture",       "#a9b35a", "Mean elevation 4000–4500 m: high pasture (yak country)."),
    (7, "cropland",         "Terai cropland",     "#c2b84e", "Mean elevation under 300 m (Terai lowlands): paddy, sugarcane and the East-West agricultural belt."),
    (9, "urban",            "Urban",              "#8a8378", "Hex overlapping one of Nepal's 15 largest cities (Kathmandu Valley, Pokhara, Terai cities)."),
    (10, "barren",          "Barren",             "#bfae95", "Mean elevation 4500–5500 m: rock, scree and glacial moraine."),
    (11, "ice",             "Snow & ice",         "#e8eef2", "Mean elevation above 5500 m: permanent snow and ice."),
]
COVER_NOTE = (
    "Land cover is synthesised from ETOPO1 elevation bands rather than a land-cover raster: this is a walking "
    "skeleton. Urban hexes (NLCD id 9) are added by the cities builder on top of the elevation band."
)

NLCD_STEP_KM = 2.0  # unused (kept for compat with any utilities that still reference it)


def classify_relief(mean: float, std: float) -> int:
    if mean >= 4500:
        return PEAKS
    if std >= 400 or mean >= 2500:
        return MOUNTAINS
    if std >= 80 or mean >= 800:
        return HILLS
    return FLAT


def cover_from_elevation(mean: float | None) -> int:
    if mean is None:
        return 0
    if mean < 300:
        return 7  # Terai cropland
    if mean < 1500:
        return 1  # Siwalik sal / subtropical forest
    if mean < 3000:
        return 3  # middle hill mixed forest
    if mean < 4000:
        return 4  # alpine scrub
    if mean < 4500:
        return 5  # high pasture
    if mean < 5500:
        return 10  # barren
    return 11  # snow & ice


def simplify(points: list[tuple[float, float]], min_km: float) -> list[tuple[float, float]]:
    out = [points[0]]
    for p in points[1:-1]:
        if math.dist(p, out[-1]) >= min_km:
            out.append(p)
    out.append(points[-1])
    return out


def clip_segment(p, q, w, h):
    """Liang–Barsky: the part of segment p→q inside [0,w]×[0,h], or None."""
    (x0, y0), (x1, y1) = p, q
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for pk, qk in ((-dx, x0), (dx, w - x0), (-dy, y0), (dy, h - y0)):
        if pk == 0:
            if qk < 0:
                return None
            continue
        t = qk / pk
        if pk < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    return (x0 + t0 * dx, y0 + t0 * dy), (x0 + t1 * dx, y0 + t1 * dy)


def clip_polyline(pts, w, h) -> list[list[tuple[float, float]]]:
    pieces, cur = [], []
    for p, q in zip(pts, pts[1:]):
        seg = clip_segment(p, q, w, h)
        if seg is None:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = []
            continue
        a, b = seg
        if cur and math.dist(cur[-1], a) < 1e-9:
            cur.append(b)
        else:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = [a, b]
        if b != q:
            pieces.append(cur)
            cur = []
    if len(cur) >= 2:
        pieces.append(cur)
    return pieces


def join_lines(lines: list[list[tuple[float, float]]], tol: float = 0.5) -> list[list[tuple[float, float]]]:
    lines = [list(l) for l in lines]
    joined = True
    while joined:
        joined = False
        for a in range(len(lines)):
            for b in range(len(lines)):
                if a == b or not lines[a] or not lines[b]:
                    continue
                la, lb = lines[a], lines[b]
                for la2, lb2 in ((la, lb), (la, lb[::-1]), (la[::-1], lb), (la[::-1], lb[::-1])):
                    if math.dist(la2[-1], lb2[0]) <= tol:
                        lines[a] = la2 + lb2[1:]
                        lines[b] = []
                        joined = True
                        break
        lines = [l for l in lines if l]
    return lines


def majority(values: list, centre) -> object:
    counts = Counter(values)
    top = max(counts.values())
    tied = [v for v in counts if counts[v] == top]
    return centre if centre in tied else tied[0]


def build() -> None:
    bounds = load_interim("nepal_ocha_boundaries")
    ne = load_interim("natural_earth")
    etopo = load_interim("etopo")

    provinces = sorted(bounds["provinces"], key=lambda p: int(p["code"]) if p["code"].isdigit() else 99)
    districts = sorted(bounds["districts"], key=lambda d: (d["province_code"], d["name"]))

    # Projection: fit Nepal with a margin.
    probe = MapProjection(0, 0, 0)
    xs, ys = [], []
    for s in provinces:
        for ring in s["rings"]:
            for lon, lat in ring:
                x, y = probe._albers(lon, lat)
                xs.append(x)
                ys.append(y)
    proj = MapProjection(min(xs), max(ys), MARGIN_KM)
    width = max(xs) - min(xs) + 2 * MARGIN_KM
    height = max(ys) - min(ys) + 2 * MARGIN_KM
    grid = HexGrid.covering(width, height, HEX_RADIUS_KM)
    print(f"    grid {grid.cols}×{grid.rows} = {grid.size} hexes of {HEX_RADIUS_KM:g} km")

    def shape(rings):
        return Shape([[proj(lon, lat) for lon, lat in r] for r in rings])

    prov_idx = ShapeIndex([shape(p["rings"]) for p in provinces])
    dist_idx = ShapeIndex([shape(d["rings"]) for d in districts], cell_km=30)
    foreign_idx = ShapeIndex([shape(c["rings"]) for c in ne["countries"]], cell_km=100)
    lake_idx = ShapeIndex([shape(l["rings"]) for l in ne["lakes"]])

    # --- elevation statistics per hex (land samples only) ---------------------------------------
    stats_all = [[0, 0.0, 0.0] for _ in range(grid.size)]
    samples_land = [[] for _ in range(grid.size)]
    for lat, lon, alt in zip(etopo["lat"], etopo["lon"], etopo["alt"]):
        i = grid.cell_at(*proj(lon, lat))
        if i < 0:
            continue
        st = stats_all[i]
        st[0] += 1
        st[1] += alt
        st[2] += alt * alt
        if alt >= 0:
            samples_land[i].append(alt)

    def mean_std(st):
        n, s1, s2 = st
        if not n:
            return None, None
        m = s1 / n
        return m, math.sqrt(max(0.0, s2 / n - m * m))

    # --- ownership: 7-point majority -------------------------------------------------------------
    # centre + 6 inside the hex. Each point is lake, a province, foreign land, or outside everything.
    offsets = [(0.0, 0.0)] + [
        (0.6 * HEX_RADIUS_KM * math.cos(math.radians(60 * k - 30)), 0.6 * HEX_RADIUS_KM * math.sin(math.radians(60 * k - 30)))
        for k in range(6)
    ]
    owner = [WATER] * grid.size
    water = [LAND] * grid.size
    for i in range(grid.size):
        cx, cy = grid.center(*grid.col_row(i))
        kinds = []
        for dx, dy in offsets:
            x, y = cx + dx, cy + dy
            if lake_idx.locate(x, y) >= 0:
                kinds.append("lake")
            elif (s := prov_idx.locate(x, y)) >= 0:
                kinds.append(s)
            elif foreign_idx.locate(x, y) >= 0:
                kinds.append(FOREIGN)
            else:
                kinds.append("out")
        n_lake = sum(1 for k in kinds if k == "lake")
        provs = [k for k in kinds if isinstance(k, int) and k >= 0]
        if n_lake / len(kinds) >= LAKE_SHARE:
            water[i] = LAKE
            owner[i] = WATER
        elif provs:
            owner[i] = majority(provs, kinds[0] if isinstance(kinds[0], int) and kinds[0] >= 0 else provs[0])
            water[i] = LAND
        elif any(k == FOREIGN for k in kinds):
            owner[i] = FOREIGN
            water[i] = LAND
        else:
            owner[i] = WATER
            water[i] = OCEAN  # outside everything (shouldn't happen with the margin, but keep for compat)

    # --- districts for Nepal cells --------------------------------------------------------------
    district_of = [-1] * grid.size
    district_samples: list[list[int]] = [[] for _ in range(grid.size)]
    district_province = [d["province_code"] for d in districts]
    province_code = [p["code"] for p in provinces]
    for i in range(grid.size):
        if owner[i] < 0:
            continue
        cx, cy = grid.center(*grid.col_row(i))
        district_samples[i] = [dist_idx.locate(cx + dx, cy + dy) for dx, dy in offsets]
    borrowed = 0
    for i in range(grid.size):
        smp = district_samples[i]
        if smp and max(smp) < 0:
            nb = [k for j in grid.neighbours(i) if owner[j] == owner[i] for k in district_samples[j] if k >= 0]
            if nb:
                smp[0] = Counter(nb).most_common(1)[0][0]
                borrowed += 1
    off_prov = 0
    for i, smp in enumerate(district_samples):
        valid = [k for k in smp if k >= 0]
        if not valid:
            continue
        this_prov = province_code[owner[i]] if owner[i] >= 0 else None
        same = [k for k in valid if district_province[k] == this_prov] if this_prov else valid
        pool = same or valid
        district_of[i] = smp[0] if smp[0] in pool else Counter(pool).most_common(1)[0][0]
        off_prov += not same
    print(f"    {borrowed} land hexes borrowed a neighbour's district; {off_prov} have no district in their own province")

    # --- elevation, relief and cover -------------------------------------------------------------
    elev = [0] * grid.size
    relief = [FLAT] * grid.size
    elev_max = [0] * grid.size
    cover = [0] * grid.size
    no_elev = 0
    for i in range(grid.size):
        m, sd = mean_std(stats_all[i])
        if water[i] == LAND:
            if m is None:
                no_elev += 1
                continue
            elev[i] = round(max(m, 0.0))
            relief[i] = classify_relief(max(m, 0.0), sd or 0.0)
            if samples_land[i]:
                elev_max[i] = max(0, round(max(samples_land[i])))
            if owner[i] >= 0:
                cover[i] = cover_from_elevation(max(m, 0.0))
        else:
            if m is None:
                no_elev += 1
                elev[i] = 0
            else:
                elev[i] = round(m)
    print(f"    {no_elev} hexes without elevation samples")

    # --- rivers ----------------------------------------------------------------------------------
    def on_land(pt):
        c = grid.cell_at(*pt)
        return c >= 0 and water[c] == LAND

    # Nepal's major rivers (Koshi/Gandaki/Karnali/Bagmati/Mahakali and tributaries) traced by
    # key waypoints from headwaters to where they cross into India. Natural Earth 1:50m does
    # not carry these clearly inside Nepal; hardcoding the trunks gives the map a legible
    # hydrology layer. Coordinates from Wikipedia river maps + OSM major-river polylines.
    NEPAL_RIVERS = [
        ("Mahakali",  3, [(80.17,30.10), (80.28,29.60), (80.32,29.20), (80.35,28.90), (80.45,28.70), (80.55,28.55), (80.72,28.37)]),
        ("Karnali",   2, [(81.50,30.00), (81.55,29.70), (81.60,29.40), (81.72,29.10), (81.85,28.85), (81.90,28.60), (81.80,28.40), (81.65,28.20)]),
        ("Bheri",     4, [(82.80,29.30), (82.45,28.90), (82.10,28.60), (81.75,28.30)]),
        ("West Rapti",5, [(82.30,28.40), (82.15,28.30), (81.90,28.20), (81.75,28.15), (81.50,28.10)]),
        ("Kaligandaki",2,[(83.72,28.95), (83.68,28.70), (83.60,28.45), (83.65,28.20), (83.80,27.95), (84.10,27.70), (84.30,27.55)]),
        ("Marsyangdi",4, [(84.20,28.55), (84.35,28.25), (84.40,28.05), (84.40,27.90)]),
        ("Trishuli",  4, [(85.37,28.10), (85.20,27.95), (85.10,27.75), (84.90,27.60), (84.50,27.55)]),
        ("Narayani",  2, [(84.50,27.55), (84.45,27.35), (84.42,27.15), (84.42,27.00)]),
        ("Bagmati",   5, [(85.37,27.75), (85.30,27.60), (85.25,27.40), (85.35,27.15), (85.60,27.00), (85.80,26.80), (85.95,26.60)]),
        ("Sun Koshi", 4, [(86.00,28.00), (85.85,27.85), (85.75,27.70), (85.90,27.50), (86.15,27.35), (86.50,27.20), (86.80,26.90)]),
        ("Arun",      4, [(87.30,28.10), (87.25,27.85), (87.20,27.60), (87.15,27.35), (87.10,27.05)]),
        ("Tamor",     4, [(87.95,27.50), (87.75,27.35), (87.55,27.15), (87.30,26.90)]),
        ("Saptakoshi",2, [(87.10,27.05), (87.00,26.90), (86.95,26.75), (86.95,26.55)]),
        ("Mechi",     5, [(88.15,27.00), (88.10,26.75), (88.05,26.55), (88.00,26.40)]),
    ]

    by_river: dict[tuple, list] = {}
    for r in ne["rivers"]:
        # Nepal's rivers are mostly tributaries in the Ganges basin; keep down to rank 10.
        if r["rank"] > 10:
            continue
        line = [proj(lon, lat) for lon, lat in r["line"]]
        parts = clip_polyline(line, width, height)
        by_river.setdefault((r["name"], r["rank"]), []).extend(parts)
    # Densify each hardcoded river so a bezier-ish curve sits inside the grid, not a straight
    # line between widely-spaced waypoints that may jump across hills.
    def densify_lonlat(pts, step_km=3.0):
        out = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            x1, y1 = proj(*a)
            x2, y2 = proj(*b)
            n = max(1, int(math.dist((x1, y1), (x2, y2)) / step_km))
            for i in range(1, n + 1):
                t = i / n
                out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
        return out

    for name, rank, waypoints in NEPAL_RIVERS:
        dense = densify_lonlat(waypoints, step_km=3.0)
        line = [proj(lon, lat) for lon, lat in dense]
        parts = clip_polyline(line, width, height)
        by_river.setdefault((name, rank), []).extend(parts)
    rivers = []
    for (name, rank), parts in by_river.items():
        for piece in join_lines(parts):
            if sum(math.dist(a, b) for a, b in zip(piece, piece[1:])) < 1.0:
                continue
            pts = simplify(piece, 2.0)
            if len(pts) >= 2:
                rivers.append({"name": name, "rank": rank, "pts": [round(v, 1) for p in pts for v in p]})

    # --- urban cells: Nepal's major cities (2021 pop > 150k) ----------------------
    URBAN_CITIES = [
        ("Kathmandu",     85.3591, 27.6966),
        ("Pokhara",       83.9857, 28.1909),
        ("Bharatpur",     84.4294, 27.6781),
        ("Lalitpur",      85.3251, 27.6727),
        ("Biratnagar",    87.2640, 26.4815),
        ("Birgunj",       84.8800, 27.0040),
        ("Butwal",        83.4480, 27.7000),
        ("Nepalgunj",     81.6670, 28.1036),
        ("Dharan",        87.2775, 26.8143),
        ("Janakpur",      85.9225, 26.7088),
        ("Hetauda",       85.0444, 27.4287),
        ("Bhaktapur",     85.4280, 27.6722),
        ("Dhangadhi",     80.5819, 28.7533),
        ("Ghorahi",       82.4891, 28.0372),
        ("Itahari",       87.2800, 26.6600),
    ]
    for _, lon, lat in URBAN_CITIES:
        x, y = proj(lon, lat)
        c = grid.cell_at(x, y)
        if c >= 0 and owner[c] >= 0:
            cover[c] = 9  # urban

    # --- synthetic per-cell land-cover percentages --------------------------------
    # Derived from the elevation band (same rule as `cover`) so the art picks the right texture
    # patches: Terai cells are heavily cropped, middle-hill cells are mostly forest, alpine cells
    # are mostly barren, high Himalaya is snow. Urban cells (set below from cities.json) get a
    # high `developed` share.
    pct = {k: [0] * grid.size for k in ("forest", "crop", "pasture", "grass", "shrub", "wetland", "developed")}
    for i in range(grid.size):
        if owner[i] < 0:
            continue
        cv = cover[i]
        if cv == 7:   # Terai cropland
            pct["crop"][i] = 62; pct["forest"][i] = 22; pct["developed"][i] = 10; pct["grass"][i] = 6
        elif cv == 1:  # Siwalik sal / subtropical hill forest
            pct["forest"][i] = 65; pct["crop"][i] = 20; pct["pasture"][i] = 10
        elif cv == 3:  # Mid-hill mixed forest
            pct["forest"][i] = 72; pct["pasture"][i] = 15; pct["crop"][i] = 10
        elif cv == 4:  # Alpine scrub
            pct["shrub"][i] = 60; pct["pasture"][i] = 25; pct["grass"][i] = 10
        elif cv == 5:  # High pasture
            pct["pasture"][i] = 55; pct["grass"][i] = 30; pct["shrub"][i] = 10
        elif cv == 10:  # Barren
            pct["grass"][i] = 5
        elif cv == 11:  # Snow / ice
            pct["grass"][i] = 2
        elif cv == 9:   # Urban
            pct["developed"][i] = 72; pct["crop"][i] = 12; pct["forest"][i] = 10

    cover_table = [{"id": 0, "key": "none", "name": "None", "rule": "Water, foreign land or no elevation samples."}] + [
        {"id": cid, "key": key, "name": name, "color": color, "rule": rule}
        for cid, key, name, color, rule in COVER
    ]
    tables = {
        "water": WATER_TABLE,
        "relief": RELIEF_TABLE,
        "cover": cover_table,
        "notes": {"water": WATER_NOTE, "relief": RELIEF_NOTE, "cover": COVER_NOTE},
    }
    # The frontend code reads "states" and "counties" keys. We populate them from provinces
    # and districts so the UI shell loads unchanged; later the UI is relabelled.
    # Attach CBS district population to each world.counties entry where we have it, so
    # the frontend's hex tooltip can show the district's population.
    from .census import districts_by_name, match as match_district
    cbs = districts_by_name()
    ABBR = {"1": "KO", "2": "MD", "3": "BA", "4": "GA", "5": "LU", "6": "KA", "7": "SW"}
    states_out = [{"fips": p["code"], "abbr": ABBR.get(p["code"], p["code"]), "name": p["name"], "gid": p["gid"]} for p in provinces]
    counties_out = []
    for d in districts:
        rec = match_district(d["name"], cbs)
        counties_out.append({
            "geoid": d["gid"],
            "name": d["name"],
            "state_fips": d["province_code"],
            "population": rec["pop"] if rec else None,
            "literacy": rec["literacy"] if rec else None,
            "mpi": rec.get("mpi") if rec else None,
        })
    write_web(
        "world.json",
        {
            "version": 2,
            "grid": grid.to_dict(),
            "width": round(width, 1),
            "height": round(height, 1),
            "margin": MARGIN_KM,
            "owner": owner,
            "county": district_of,
            "elev": elev,
            "elev_max": elev_max,
            "water": water,
            "relief": relief,
            "cover": cover,
            "pct": pct,
            "tables": tables,
            "states": states_out,
            "counties": [{"geoid": c["geoid"], "name": c["name"]} for c in counties_out],
            "rivers": rivers,
        },
    )
    save_interim(
        "_world",
        {
            "grid": grid.to_dict(),
            "projection": proj.to_dict(),
            "owner": owner,
            "county": district_of,
            "county_samples": district_samples,
            "states": [p["code"] for p in provinces],
            "counties": [d["gid"] for d in districts],
            "water": water,
            "cover": cover,
            "pct": pct,
        },
    )
