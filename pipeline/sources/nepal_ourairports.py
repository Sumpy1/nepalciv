"""Nepal airports from the OurAirports open database.

OurAirports is a crowdsourced global registry of every airfield with an ICAO or
IATA code. Public domain. The CSV is 12.8 MB with ~80k rows; we filter to iso_country = NP.
"""

from __future__ import annotations

import csv

from ..core.source import Source, SourceInfo

URL = "https://davidmegginson.github.io/ourairports-data/airports.csv"
FILE = "ourairports_airports.csv"


class NepalOurAirports(Source):
    info = SourceInfo(
        id="nepal_ourairports",
        title="Nepal airports (OurAirports)",
        publisher="OurAirports",
        homepage="https://ourairports.com/",
        license="Public domain.",
        description="Every airfield in Nepal with an ICAO or IATA code (OurAirports dataset).",
        used_for=["Airport layer with authoritative codes + coordinates"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        airports = []
        path = self.raw_dir / FILE
        with open(path, encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                if (row.get("iso_country") or "").strip() != "NP":
                    continue
                try:
                    lat = float(row.get("latitude_deg"))
                    lon = float(row.get("longitude_deg"))
                except (TypeError, ValueError):
                    continue
                airports.append({
                    "ident": row.get("ident"),
                    "iata": row.get("iata_code"),
                    "icao": row.get("gps_code") or row.get("ident"),
                    "name": row.get("name"),
                    "kind": row.get("type"),
                    "lon": lon, "lat": lat,
                    "elevation_ft": int(float(row["elevation_ft"]))
                        if row.get("elevation_ft") else None,
                    "municipality": row.get("municipality") or "",
                    "scheduled": (row.get("scheduled_service") or "no").lower() == "yes",
                })
        return {
            "vintage": "OurAirports (snapshot)",
            "_files": [FILE],
            "airports": airports,
        }
