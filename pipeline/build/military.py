"""military.json — minimal stub. Nepal Army public installations list is not reliably
published in a machine-readable form; this file keeps the eager loader happy and
leaves the military map layer off by default.

A later pass can populate `installations` with the 8 Nepal Army division HQs
(Shree Naath Battalion sites) and the Birtamod and Kakarbhitta formations.
"""

from __future__ import annotations

from ..core.store import write_web

REQUIRES = ["_world"]
PRODUCES = ["military.json"]


def build() -> None:
    write_web("military.json", {
        "vintage": "Nepal Army — public listings pending",
        "installations": [],
        "ranges": [],
        "rules": {
            "tier": "Nepal Army division and brigade headquarters (follow-up).",
        },
    })
    print("    military layer is a stub until the Nepal Army sites table is wired in")
