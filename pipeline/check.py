"""Minimal data-quality check for the Nepal walking-skeleton build.

A later pass should re-add the deep lens / yield / population consistency checks that the
original US build had. For now this just validates that the four required web/data files
exist and have the expected top-level shape.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from .core.paths import WEB_DATA

PASS, NOTE, WARN, FAIL = "PASS", "NOTE", "WARN", "FAIL"


class Report:
    def __init__(self) -> None:
        self.lines: list[tuple[str, str]] = []

    def add(self, level: str, msg: str) -> None:
        self.lines.append((level, msg))

    def pass_(self, m: str) -> None: self.add(PASS, m)
    def note(self, m: str) -> None: self.add(NOTE, m)
    def warn(self, m: str) -> None: self.add(WARN, m)
    def fail(self, m: str) -> None: self.add(FAIL, m)


def _load(path: Path):
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except Exception as e:
        return e


def check_world(r: Report, p: Path) -> dict | None:
    w = _load(p)
    if w is None:
        r.fail(f"{p.name}: missing")
        return None
    if isinstance(w, Exception):
        r.fail(f"{p.name}: parse error {w}")
        return None
    need = {"grid", "width", "height", "margin", "owner", "county", "elev", "water", "relief", "cover", "states", "counties", "rivers", "tables"}
    miss = need - set(w)
    if miss:
        r.fail(f"world.json missing keys: {sorted(miss)}")
    size = w["grid"]["cols"] * w["grid"]["rows"]
    for k in ("owner", "county", "elev", "water", "relief", "cover"):
        if k in w and len(w[k]) != size:
            r.fail(f"world.json {k}: length {len(w[k])} != grid size {size}")
    r.pass_(f"world.json: {w['grid']['cols']}×{w['grid']['rows']} hexes of {w['grid']['radius']} km; "
            f"{sum(1 for o in w['owner'] if o >= 0)} land, {len(w['states'])} provinces, {len(w['counties'])} districts, {len(w['rivers'])} rivers")
    return w


def check_cities(r: Report, p: Path, world: dict | None) -> list[dict] | None:
    c = _load(p)
    if c is None:
        r.fail(f"{p.name}: missing")
        return None
    if isinstance(c, Exception):
        r.fail(f"{p.name}: parse error {c}")
        return None
    if not isinstance(c, list):
        r.fail("cities.json: not a list")
        return None
    bad = [x for x in c if "id" not in x or "name" not in x or "x" not in x or "y" not in x]
    if bad:
        r.fail(f"cities.json: {len(bad)} rows missing id/name/x/y")
    cap = [x for x in c if x.get("capital")]
    r.pass_(f"cities.json: {len(c)} cities; capital: {', '.join(x['name'] for x in cap) or 'none'}")
    if world:
        size = world["grid"]["cols"] * world["grid"]["rows"]
        off = [x for x in c if not (0 <= x.get("cell", -1) < size)]
        if off:
            r.warn(f"cities.json: {len(off)} cities with a cell index outside the grid")
    return c


def check_nation(r: Report, p: Path) -> None:
    n = _load(p)
    if n is None:
        r.fail(f"{p.name}: missing")
        return
    if isinstance(n, Exception):
        r.fail(f"{p.name}: parse error {n}")
        return
    for k in ("nation", "yields", "industries"):
        if k not in n:
            r.fail(f"nation.json missing key {k!r}")
    yl = n.get("yields", [])
    r.pass_(f"nation.json: vintage {n.get('vintage')!r}, {len(yl)} yields, {len(n.get('industries', {}))} industry labels")


def check_states(r: Report, p: Path, world: dict | None) -> None:
    s = _load(p)
    if s is None:
        r.note("states.json: missing (optional)")
        return
    if isinstance(s, Exception):
        r.fail(f"states.json: parse error {s}")
        return
    if not isinstance(s, list):
        r.fail("states.json: not a list")
        return
    r.pass_(f"states.json: {len(s)} provinces")
    if world and len(s) != len(world.get("states", [])):
        r.warn(f"states.json has {len(s)} rows but world.json has {len(world.get('states', []))} provinces")


def main() -> int:
    r = Report()
    w = check_world(r, WEB_DATA / "world.json")
    check_cities(r, WEB_DATA / "cities.json", w)
    check_nation(r, WEB_DATA / "nation.json")
    check_states(r, WEB_DATA / "states.json", w)
    failed = 0
    for level, msg in r.lines:
        print(f"  [{level}] {msg}")
        if level == FAIL:
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
