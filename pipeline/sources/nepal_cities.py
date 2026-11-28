"""Populated places in Nepal from the GeoNames country file (public domain, no API key).

GeoNames distributes per-country dumps of every gazetteer record it holds. The Nepal file
(NP.zip) contains ~17,000 features; we keep populated places (feature_class == "P")
with a population above a threshold so the map's "cities" list stays a few hundred at most.
Population is reported where known, zero or missing otherwise.
"""

from __future__ import annotations

import zipfile

from ..core.source import Source, SourceInfo

URL = "https://download.geonames.org/export/dump/NP.zip"
FILE = "NP.zip"
MIN_POPULATION = 12_000
# GeoNames feature codes we accept as cities / towns (P = populated places).
CITY_CODES = {
    "PPL", "PPLA", "PPLA2", "PPLA3", "PPLA4", "PPLC",   # capital, admin seats
    "PPLX",  # section of populated place (sometimes used for the urban core)
}


class NepalCities(Source):
    info = SourceInfo(
        id="nepal_cities",
        title="GeoNames populated places (Nepal)",
        publisher="GeoNames",
        homepage="https://www.geonames.org/export/",
        license="CC BY 4.0",
        description=f"All populated places in Nepal with a known population of at least "
        f"{MIN_POPULATION:,}, from the GeoNames NP.zip country dump. Used to place city banners and compute "
        "the national population used on the top bar.",
        used_for=["City banners on the map", "Nation population"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        """Extract and parse NP.txt: tab-separated, columns per GeoNames readme.txt."""
        rows = []
        with zipfile.ZipFile(self.raw_dir / FILE) as z:
            with z.open("NP.txt") as f:
                for raw in f:
                    cols = raw.decode("utf-8").rstrip("\n").split("\t")
                    if len(cols) < 15:
                        continue
                    (geoname_id, name, asciiname, _alt, lat, lon, fclass, fcode,
                     _country, _cc2, adm1, adm2, _adm3, _adm4, population, *_rest) = cols[:15]
                    if fclass != "P" or fcode not in CITY_CODES:
                        continue
                    try:
                        pop = int(population) if population else 0
                        latf = float(lat)
                        lonf = float(lon)
                    except ValueError:
                        continue
                    if pop < MIN_POPULATION:
                        continue
                    rows.append({
                        "id": geoname_id,
                        "name": asciiname or name,
                        "native_name": name,
                        "lat": latf,
                        "lon": lonf,
                        "fcode": fcode,
                        "province_code": adm1 or None,
                        "district_code": adm2 or None,
                        "population": pop,
                    })
        rows.sort(key=lambda r: -r["population"])
        return {
            "vintage": "GeoNames NP dump",
            "_files": [FILE],
            "cities": rows,
        }
