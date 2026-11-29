"""Data-quality checks for the Nepal build.

Validates every web/data/*.json against docs/DATA_CONTRACTS.md and the real-world
sanity of the Nepal numbers. Exit 1 on any FAIL; WARN and NOTE go to stdout.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from .core.paths import WEB_DATA

PASS, NOTE, WARN, FAIL = "PASS", "NOTE", "WARN", "FAIL"

# Province codes (Nepal has 7 under the 2015 constitution).
PROVINCES_EXPECTED = {"1", "2", "3", "4", "5", "6", "7"}
PROVINCE_NAMES = {"1": "Koshi", "2": "Madhesh", "3": "Bagmati", "4": "Gandaki",
                  "5": "Lumbini", "6": "Karnali", "7": "Sudur"}
PROVINCE_POP_2021 = {"1": 4_961_412, "2": 6_114_600, "3": 6_084_042, "4": 2_479_745,
                     "5": 5_124_225, "6": 1_694_889, "7": 2_711_270}
POP_TOTAL = sum(PROVINCE_POP_2021.values())


class Report:
    def __init__(self):
        self.lines: list[tuple[str, str, str]] = []

    def _add(self, level, section, msg):
        self.lines.append((level, section, msg))

    def pass_(self, section, m): self._add(PASS, section, m)
    def note(self, section, m): self._add(NOTE, section, m)
    def warn(self, section, m): self._add(WARN, section, m)
    def fail(self, section, m): self._add(FAIL, section, m)


def _load(path: Path):
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except Exception as e:
        return e


def check_world(r: Report, w) -> dict | None:
    if w is None:
        r.fail("world", "world.json: missing")
        return None
    if isinstance(w, Exception):
        r.fail("world", f"world.json: parse error {w}")
        return None
    need = {"grid", "width", "height", "margin", "owner", "county", "elev", "water", "relief", "cover", "states", "counties", "rivers", "tables"}
    miss = need - set(w)
    if miss:
        r.fail("world", f"world.json missing keys: {sorted(miss)}")
    size = w["grid"]["cols"] * w["grid"]["rows"]
    for k in ("owner", "county", "elev", "water", "relief", "cover"):
        if k in w and len(w[k]) != size:
            r.fail("world", f"{k}: length {len(w[k])} != grid size {size}")

    # Province check
    prov_codes = {s["fips"] for s in w["states"]}
    if prov_codes != PROVINCES_EXPECTED:
        r.fail("world", f"provinces in world.json are {prov_codes}, expected {PROVINCES_EXPECTED}")
    # Owner range
    bad_owners = [o for o in w["owner"] if o < -2 or o >= len(w["states"])]
    if bad_owners:
        r.fail("world", f"{len(bad_owners)} owner values outside -2..{len(w['states'])-1}")
    # Land cells make sense
    land = sum(1 for o in w["owner"] if o >= 0)
    if not (1500 <= land <= 5000):
        r.warn("world", f"land hex count {land} outside expected 1500..5000 for Nepal")
    # Elevation sanity: no cell above 10km, no land cell below -500m
    max_e = max(w["elev"])
    if max_e > 10000:
        r.fail("world", f"elev max {max_e} > 10km")
    land_below = [e for e, o in zip(w["elev"], w["owner"]) if o >= 0 and e < -200]
    if land_below:
        r.warn("world", f"{len(land_below)} land hexes below -200 m")
    # Cover values valid (0..13 — WorldCover-derived set)
    bad_cover = {c for c in w["cover"] if c not in (0, 1, 2, 3, 4, 5, 7, 9, 10, 11, 12, 13)}
    if bad_cover:
        r.warn("world", f"unexpected cover ids: {bad_cover}")

    r.pass_("world", f"{w['grid']['cols']}×{w['grid']['rows']} hexes of {w['grid']['radius']} km; "
            f"{land} land, {len(w['states'])} provinces, {len(w['counties'])} districts, {len(w['rivers'])} rivers")
    return w


def check_states(r: Report, s):
    if s is None:
        r.note("states", "states.json: missing (optional)")
        return
    if isinstance(s, Exception):
        r.fail("states", f"states.json: parse error {s}")
        return
    if len(s) != 7:
        r.fail("states", f"expected 7 provinces, found {len(s)}")
        return
    sum_pop = sum((row.get("population") or 0) for row in s)
    if abs(sum_pop - POP_TOTAL) > 1000:
        r.warn("states", f"province population sum {sum_pop:,} differs from CBS 2021 total {POP_TOTAL:,}")
    for row in s:
        code = row.get("fips")
        if code not in PROVINCES_EXPECTED:
            r.fail("states", f"unknown province fips {code!r}")
        if row.get("yields", {}).get("gold") is None:
            r.fail("states", f"{row['name']} has no gold (GDP) yield")
        if row.get("literacy") is None:
            r.warn("states", f"{row['name']} has no literacy figure")
        if not row.get("label"):
            r.warn("states", f"{row['name']} has no label anchor")
    bagmati = next((x for x in s if x["fips"] == "3"), None)
    if bagmati and bagmati["yields"]["gold"] is not None:
        max_gdp = max(x["yields"]["gold"] for x in s if x["yields"]["gold"] is not None)
        if bagmati["yields"]["gold"] != max_gdp:
            r.fail("states", f"Bagmati should have the largest GDP; found {bagmati['yields']['gold']:,} vs max {max_gdp:,}")
    r.pass_("states", f"7 provinces, population sum {sum_pop:,}, GDP sum ${sum(x['yields']['gold'] or 0 for x in s)/1e9:.1f}B")


def check_cities(r: Report, c, world):
    if c is None:
        r.fail("cities", "cities.json: missing")
        return
    if not isinstance(c, list):
        r.fail("cities", "cities.json not a list")
        return
    if len(c) < 10:
        r.warn("cities", f"only {len(c)} cities")
    cap = [x for x in c if x.get("capital")]
    if not cap:
        r.fail("cities", "no capital flagged")
    elif len(cap) > 1:
        r.warn("cities", f"{len(cap)} capitals flagged (should be 1)")
    elif cap[0]["name"] != "Kathmandu":
        r.fail("cities", f"capital is {cap[0]['name']!r}, expected Kathmandu")
    size = world["grid"]["cols"] * world["grid"]["rows"] if world else None
    if size:
        off = [x for x in c if not (0 <= x.get("cell", -1) < size)]
        if off:
            r.warn("cities", f"{len(off)} cities with cell index outside grid")
    dup = {}
    for x in c:
        dup.setdefault(x["id"], 0)
        dup[x["id"]] += 1
    dups = [k for k, v in dup.items() if v > 1]
    if dups:
        r.fail("cities", f"duplicate ids: {dups[:5]}")
    r.pass_("cities", f"{len(c)} cities; capital: {cap[0]['name'] if cap else '—'}; "
            f"biggest: {c[0]['name']} ({c[0]['population']:,})")


def check_nation(r: Report, n):
    if n is None:
        r.fail("nation", "nation.json: missing")
        return
    for k in ("nation", "yields", "industries"):
        if k not in n:
            r.fail("nation", f"missing key {k!r}")
    nat = n.get("nation", {})
    if abs((nat.get("population") or 0) - POP_TOTAL) > 1000:
        r.warn("nation", f"nation population {nat.get('population'):,} != CBS 2021 total {POP_TOTAL:,}")
    gdp = nat.get("gdp") or 0
    if not (25e9 <= gdp <= 80e9):
        r.warn("nation", f"nation GDP ${gdp/1e9:.1f}B outside expected $25-80B")
    yl = n.get("yields", [])
    if len(yl) < 5:
        r.fail("nation", f"only {len(yl)} yields")
    r.pass_("nation", f"vintage {n.get('vintage')!r}, pop {nat.get('population'):,}, GDP ${gdp/1e9:.1f}B, "
            f"{len(yl)} yields")


def check_lenses(r: Report, lf, world):
    if lf is None:
        r.note("lenses", "lenses.json: missing (optional)")
        return
    lenses = lf.get("lenses", [])
    if not lenses:
        r.fail("lenses", "no lenses in lenses.json")
        return
    size = world["grid"]["cols"] * world["grid"]["rows"] if world else None
    bad = []
    for l in lenses:
        if size and len(l.get("values", [])) != size:
            bad.append(f"{l['id']} length {len(l.get('values', []))} != {size}")
        non_null = sum(1 for v in l.get("values", []) if v is not None)
        if non_null < 50:
            bad.append(f"{l['id']} only {non_null} non-null values")
    if bad:
        r.warn("lenses", "; ".join(bad))
    r.pass_("lenses", f"{len(lenses)} lenses: " +
            ", ".join(l["id"] for l in lenses[:6]) + (" …" if len(lenses) > 6 else ""))


def check_counties(r: Report, cnt, world):
    if cnt is None:
        r.note("counties", "counties.json: missing (optional)")
        return
    rows = cnt.get("rows", [])
    if len(rows) < 60:
        r.warn("counties", f"only {len(rows)} district rows (expected ~75)")
    cols = cnt.get("columns", [])
    pop_ix = cols.index("population") if "population" in cols else -1
    pops = [row[pop_ix] for row in rows if pop_ix >= 0 and row[pop_ix] is not None]
    if pops:
        total = sum(pops)
        if abs(total - POP_TOTAL) > POP_TOTAL * 0.15:
            r.warn("counties", f"sum of district populations {total:,} is >15% off CBS total {POP_TOTAL:,} "
                   f"(several districts not matched to CBS table)")
    r.pass_("counties", f"{len(rows)} districts, {len(pops)} with CBS 2021 population")


def check_resources(r: Report, res):
    if res is None:
        r.note("resources", "resources.json: missing (optional)")
        return
    items = res.get("items", [])
    types = res.get("types", [])
    by_type = {}
    for it in items:
        by_type[it["type"]] = by_type.get(it["type"], 0) + 1
    r.pass_("resources", f"{len(items)} items across {len(types)} types: " +
            ", ".join(f"{k} {v}" for k, v in by_type.items()))


def check_infra(r: Report, inf):
    if inf is None:
        r.note("infrastructure", "infrastructure.json: missing (optional)")
        return
    airports = inf.get("airports", []) or []
    plants = inf.get("plants", []) or []
    ktm = next((a for a in airports if a.get("id") == "KTM"), None)
    if not ktm:
        r.warn("infrastructure", "Tribhuvan International (KTM) missing from airports")
    r.pass_("infrastructure", f"roads {len(inf.get('roads') or [])} links, "
            f"airports {len(airports)}, plants {len(plants)}")


def check_wonders(r: Report, won):
    if won is None:
        r.note("wonders", "wonders.json: missing (optional)")
        return
    ws = won.get("wonders", [])
    unesco = [w for w in ws if w.get("rule") == "unesco"]
    peaks = [w for w in ws if w.get("rule") == "peak"]
    if len(unesco) < 2:
        r.warn("wonders", f"only {len(unesco)} UNESCO sites (Nepal has 4)")
    everest = next((w for w in peaks if "Everest" in w.get("name", "")), None)
    if not everest:
        r.warn("wonders", "Everest not among listed peaks")
    r.pass_("wonders", f"{len(ws)} wonders ({len(unesco)} UNESCO, "
            f"{sum(1 for w in ws if w.get('rule')=='park')} parks, "
            f"{len(peaks)} 8k peaks)")


def check_military(r: Report, mil):
    if mil is None:
        r.note("military", "military.json: missing (optional)")
        return
    inst = mil.get("installations", []) or []
    r.pass_("military", f"{len(inst)} Nepal Army installations")


def check_trade(r: Report, tr):
    if tr is None:
        r.note("trade", "trade.json: missing (optional)")
        return
    routes = tr.get("routes", []) or []
    zones = tr.get("zones", []) or []
    n = tr.get("national_musd") or {}
    gw = [r_ for r_ in routes if r_.get("gateway")]
    total_b = sum(r_.get("value_musd") or 0 for r_ in routes) / 1000
    r.pass_("trade", f"{len(routes)} routes across {len(zones)} zones, {len(gw)} border gateways, "
            f"${total_b:.1f}B total; NRB: imp ${n.get('import',0)/1000:.1f}B, exp ${n.get('export',0)/1000:.1f}B")


def main() -> int:
    r = Report()
    w = check_world(r, _load(WEB_DATA / "world.json"))
    check_states(r, _load(WEB_DATA / "states.json"))
    check_cities(r, _load(WEB_DATA / "cities.json"), w)
    check_nation(r, _load(WEB_DATA / "nation.json"))
    check_lenses(r, _load(WEB_DATA / "lenses.json"), w)
    check_counties(r, _load(WEB_DATA / "counties.json"), w)
    check_resources(r, _load(WEB_DATA / "resources.json"))
    check_infra(r, _load(WEB_DATA / "infrastructure.json"))
    check_wonders(r, _load(WEB_DATA / "wonders.json"))
    check_military(r, _load(WEB_DATA / "military.json"))
    check_trade(r, _load(WEB_DATA / "trade.json"))

    failed = 0
    for level, section, msg in r.lines:
        print(f"  [{level}] {section}: {msg}")
        if level == FAIL:
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
