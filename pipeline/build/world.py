"""The map itself: hex grid, land/water, relief, land cover, provinces, districts, rivers.

Also saves an interim "_world" (grid + projection + per-cell province/district/water/cover)
so the other builders can drop their data onto the same hexes.

Nepal is landlocked so OCEAN/COAST are never used; water hexes are lakes only.
Land cover comes from ESA WorldCover 2021 — we sample each hex's centre + six off-centre
points against the /32 overview of whichever Nepal tile overlaps, so every land hex
carries the real WorldCover classification.
"""

from __future__ import annotations

import math
from collections import Counter

from ..core.geo import Albers, MapProjection, Shape, ShapeIndex
from ..core.geotiff import sample as wc_sample
from ..core.hexgrid import SQRT3, HexGrid
from ..core.store import load_interim, save_interim, write_web

REQUIRES = ["nepal_ocha_boundaries", "natural_earth", "etopo",
            "nepal_worldcover", "nepal_osm_waterways"]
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
    (1, "forest_deciduous", "Sub-tropical forest", "#4f7a35", "ESA WorldCover 'tree cover' at elevations under 1500 m: sal and sub-tropical hill forest."),
    (3, "forest_mixed",     "Mid-hill forest",     "#436d36", "ESA WorldCover 'tree cover' above 1500 m: temperate broadleaf and conifer forest."),
    (4, "scrub",            "Shrubland",           "#9fae7a", "ESA WorldCover 'shrubland' and 'moss & lichen' — alpine scrub, rhododendron, dwarf vegetation."),
    (5, "grassland",        "Grassland",           "#a9b35a", "ESA WorldCover 'grassland' — high pasture (yak country) and lower meadows."),
    (7, "cropland",         "Cropland",            "#c2b84e", "ESA WorldCover 'cropland' — paddy, wheat, sugarcane across the Terai, plus terraced hill farms."),
    (9, "urban",            "Built-up",            "#8a8378", "ESA WorldCover 'built-up' — Kathmandu Valley, Pokhara, Terai towns, roads."),
    (10, "barren",          "Bare / rock",         "#bfae95", "ESA WorldCover 'bare / sparse vegetation' — rock, scree, moraine, high-altitude desert."),
    (11, "ice",             "Snow & ice",          "#e8eef2", "ESA WorldCover 'snow and ice' — permanent snowfields and glaciers."),
    (12, "water",           "Water",               "#4d7fa5", "ESA WorldCover 'permanent water bodies' — rivers, lakes, reservoirs."),
    (13, "wetland",         "Wetland",             "#6fa98a", "ESA WorldCover 'herbaceous wetland' — flooded grassland, marsh, Terai wetlands."),
]
COVER_NOTE = (
    "Land cover is sampled from ESA WorldCover 2021 (v200) — 10 m Sentinel-2/Sentinel-1 classification, read "
    "from each tile's /32 overview (~300 m per pixel). The 'tree cover' class is split into sub-tropical and "
    "mid-hill forest by ETOPO1 elevation (1500 m cutoff)."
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
    """Fallback cover for hexes where no WorldCover sample is available."""
    if mean is None:
        return 0
    if mean < 300:
        return 7
    if mean < 1500:
        return 1
    if mean < 3000:
        return 3
    if mean < 4000:
        return 4
    if mean < 4500:
        return 5
    if mean < 5500:
        return 10
    return 11


# ESA WorldCover (v200) class → our COVER id. Tree cover is split by elevation at build time.
WC_CLASS_TO_COVER = {
    20: 4, 30: 5, 40: 7, 50: 9,
    60: 10, 70: 11, 80: 12, 90: 13,
    95: 7, 100: 4,  # mangrove (absent in Nepal) → cropland; moss/lichen → shrub
}
# The pct bucket a WorldCover class contributes to, for the per-hex share chart.
WC_CLASS_TO_PCT = {
    10: "forest", 20: "shrub", 30: "grass", 40: "crop",
    50: "developed", 60: "barren", 70: "ice", 80: "water",
    90: "wetland", 95: "crop", 100: "shrub",
}


def wc_cover(cls: int, elev_m: float) -> int:
    """Map a WorldCover class + hex elevation to our 10-id cover enum."""
    if cls == 10:  # tree cover
        return 1 if elev_m < 1500 else 3
    return WC_CLASS_TO_COVER.get(cls, 0)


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
    # Load ESA WorldCover tiles once, decode base64 pixels, build a sampler.
    import base64
    wc = load_interim("nepal_worldcover")
    wc_tiles = wc["tiles"]
    for t in wc_tiles:
        if "pixels_b64" in t and "pixels" not in t:
            t["pixels"] = base64.b64decode(t["pixels_b64"])

    def _wc_at(lon: float, lat: float) -> int | None:
        for t in wc_tiles:
            if t["west"] <= lon < t["east"] and t["south"] < lat <= t["north"]:
                return wc_sample(t, lon, lat)
        return None

    # Per-hex sampling offsets (in map km). 1 centre + 6 points at ~70% of hex radius.
    r = HEX_RADIUS_KM * 0.7
    HEX_SAMPLES = [(0.0, 0.0)] + [
        (r * math.cos(a), r * math.sin(a))
        for a in (math.radians(d) for d in (30, 90, 150, 210, 270, 330))
    ]

    elev = [0] * grid.size
    relief = [FLAT] * grid.size
    elev_max = [0] * grid.size
    cover = [0] * grid.size
    wc_counts: list[Counter | None] = [None] * grid.size
    no_elev = 0
    wc_hit, wc_miss = 0, 0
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
                cx, cy = grid.center(*grid.col_row(i))
                classes = Counter()
                for dx, dy in HEX_SAMPLES:
                    lon, lat = proj.inverse(cx + dx, cy + dy)
                    cls = _wc_at(lon, lat)
                    if cls is not None and cls > 0:
                        classes[cls] += 1
                if classes:
                    wc_hit += 1
                    wc_counts[i] = classes
                    top = classes.most_common(1)[0][0]
                    cover[i] = wc_cover(top, max(m, 0.0))
                else:
                    wc_miss += 1
                    cover[i] = cover_from_elevation(max(m, 0.0))
        else:
            if m is None:
                no_elev += 1
                elev[i] = 0
            else:
                elev[i] = round(m)
    print(f"    {no_elev} hexes without elevation samples; "
          f"WorldCover {wc_hit} hit / {wc_miss} miss")

    # --- rivers ----------------------------------------------------------------------------------
    def on_land(pt):
        c = grid.cell_at(*pt)
        return c >= 0 and water[c] == LAND

    # OSM rivers (from the HOT waterways export). Already filtered to `waterway=river`
    # with a name and ≥ 25 km. Rank is derived from length so the frontend can draw a
    # thicker stroke for the trunks.
    osm_rivers = load_interim("nepal_osm_waterways")["rivers"]

    def _rank_from_km(km: float) -> int:
        if km >= 300: return 1
        if km >= 150: return 2
        if km >= 90:  return 3
        if km >= 60:  return 4
        if km >= 40:  return 5
        return 6

    by_river: dict[tuple, list] = {}
    for r in osm_rivers:
        line = [proj(lon, lat) for lon, lat in r["coords"]]
        parts = clip_polyline(line, width, height)
        rank = _rank_from_km(r["length_km"])
        by_river.setdefault((r["name"], rank), []).extend(parts)

    rivers = []
    for (name, rank), parts in by_river.items():
        for piece in join_lines(parts):
            if sum(math.dist(a, b) for a, b in zip(piece, piece[1:])) < 1.0:
                continue
            pts = simplify(piece, 1.5)
            if len(pts) >= 2:
                rivers.append({"name": name, "rank": rank,
                                "pts": [round(v, 1) for p in pts for v in p]})
    rivers.sort(key=lambda r: r["rank"])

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

    # --- per-cell land-cover percentages from ESA WorldCover samples --------------
    # For every land hex we multi-sampled the WorldCover overview; convert those class
    # counts into the pct buckets the frontend uses. Hexes outside every tile fall
    # back to the elevation-band synth (same scheme as the old build).
    pct = {k: [0] * grid.size for k in ("forest", "crop", "pasture", "grass",
                                          "shrub", "wetland", "developed", "barren",
                                          "ice", "water")}
    PCT_BUCKETS = set(pct)
    for i in range(grid.size):
        if owner[i] < 0:
            continue
        classes = wc_counts[i]
        if classes:
            total = sum(classes.values())
            buckets: dict[str, float] = {}
            for cls, n in classes.items():
                bucket = WC_CLASS_TO_PCT.get(cls)
                if bucket:
                    buckets[bucket] = buckets.get(bucket, 0.0) + 100.0 * n / total
            for k, v in buckets.items():
                if k in PCT_BUCKETS:
                    pct[k][i] = round(v)
            continue
        # Fallback — no WorldCover samples for this hex (edge or missing tile).
        cv = cover[i]
        if cv == 7:
            pct["crop"][i] = 62; pct["forest"][i] = 22; pct["developed"][i] = 10; pct["grass"][i] = 6
        elif cv == 1:
            pct["forest"][i] = 65; pct["crop"][i] = 20; pct["pasture"][i] = 10
        elif cv == 3:
            pct["forest"][i] = 72; pct["pasture"][i] = 15; pct["crop"][i] = 10
        elif cv == 4:
            pct["shrub"][i] = 60; pct["pasture"][i] = 25; pct["grass"][i] = 10
        elif cv == 5:
            pct["pasture"][i] = 55; pct["grass"][i] = 30; pct["shrub"][i] = 10
        elif cv == 10:
            pct["barren"][i] = 95; pct["grass"][i] = 5
        elif cv == 11:
            pct["ice"][i] = 98; pct["grass"][i] = 2
        elif cv == 9:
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
