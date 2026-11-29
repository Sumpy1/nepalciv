"""Nepal landmarks: UNESCO World Heritage sites + Wikidata 8000 m peaks + protected areas.

UNESCO's open-data portal exposes a records API for the World Heritage List; we filter
to Nepal (iso_codes ~ "np"). Wikidata exposes SPARQL — two targeted queries pull peaks
above 8000 m located in Nepal and every Wikidata entry classed as a protected area
inside Nepal.
"""

from __future__ import annotations

import json

from ..core.source import Source, SourceInfo

UNESCO_URL = (
    "https://data.unesco.org/api/explore/v2.1/catalog/datasets/whc001/records"
    "?where=iso_codes%20like%20%22np%22&limit=50"
    "&select=id_no,name_en,category,date_inscribed,geo_point_2d,components_list,area_hectares"
)

PEAKS_URL = (
    "https://query.wikidata.org/sparql?format=json&query="
    "SELECT%20%3Fitem%20%3FitemLabel%20%28MAX%28%3Fe%29%20AS%20%3Felev%29%20"
    "%28SAMPLE%28%3Fc%29%20AS%20%3Fcoord%29%20%28SAMPLE%28%3Fp%29%20AS%20%3Fprominence%29%20"
    "WHERE%20%7B%0A%20%20%3Fitem%20wdt%3AP31%2Fwdt%3AP279%2A%20wd%3AQ8502%20%3B%20"
    "wdt%3AP17%20wd%3AQ837%20%3B%20wdt%3AP625%20%3Fc%20%3B%0A%20%20%20%20%20%20%20%20%20"
    "p%3AP2044%2Fpsn%3AP2044%2Fwikibase%3AquantityAmount%20%3Fe%20.%0A%20%20OPTIONAL%20"
    "%7B%20%3Fitem%20p%3AP2660%2Fpsn%3AP2660%2Fwikibase%3AquantityAmount%20%3Fp%20.%20%7D%0A"
    "%20%20FILTER%28%3Fe%20%3E%3D%208000%29%0A%20%20SERVICE%20wikibase%3Alabel%20%7B%20bd%3A"
    "serviceParam%20wikibase%3Alanguage%20%22en%22.%20%7D%0A%7D%20GROUP%20BY%20%3Fitem%20"
    "%3FitemLabel%20ORDER%20BY%20DESC%28%3Felev%29"
)

PROTECTED_URL = (
    "https://query.wikidata.org/sparql?format=json&query="
    "SELECT%20%3Fitem%20%3FitemLabel%20%28SAMPLE%28%3FtypeLabel%29%20AS%20%3Ftype%29%20"
    "%28SAMPLE%28%3Fc%29%20AS%20%3Fcoord%29%20%28SAMPLE%28%3Fa%29%20AS%20%3Farea_km2%29%20"
    "WHERE%20%7B%0A%20%20%3Fitem%20wdt%3AP31%20%3Ft%20%3B%20wdt%3AP17%20wd%3AQ837%20%3B%20"
    "wdt%3AP625%20%3Fc%20.%0A%20%20%3Ft%20wdt%3AP279%2A%20wd%3AQ473972%20.%0A%20%20OPTIONAL%20"
    "%7B%20%3Fitem%20p%3AP2046%2Fpsn%3AP2046%2Fwikibase%3AquantityAmount%20%3Fa1%20.%20"
    "BIND%28%3Fa1%2F1000000%20AS%20%3Fa%29%20%7D%0A%20%20%3Ft%20rdfs%3Alabel%20%3FtypeLabel%20."
    "%20FILTER%28LANG%28%3FtypeLabel%29%3D%22en%22%29%0A%20%20SERVICE%20wikibase%3Alabel%20%7B"
    "%20bd%3AserviceParam%20wikibase%3Alanguage%20%22en%22.%20%7D%0A%7D%20GROUP%20BY%20%3Fitem"
    "%20%3FitemLabel%20ORDER%20BY%20%3Ftype"
)


def _wkt_point(s: str) -> tuple[float, float] | None:
    """Wikidata returns coords as 'Point(lon lat)'; return (lon, lat)."""
    s = (s or "").strip()
    if not s.startswith("Point("):
        return None
    try:
        lon, lat = s[6:-1].split()
        return float(lon), float(lat)
    except ValueError:
        return None


class NepalLandmarks(Source):
    info = SourceInfo(
        id="nepal_landmarks",
        title="UNESCO sites + Wikidata peaks and protected areas (Nepal)",
        publisher="UNESCO WHC + Wikidata contributors",
        homepage="https://data.unesco.org/",
        license="UNESCO: CC BY-SA 3.0 IGO. Wikidata: CC0.",
        description=(
            "Nepal's four UNESCO World Heritage sites plus every Himalayan 8 km peak and "
            "every Wikidata-classified protected area that falls inside Nepal's borders."
        ),
        used_for=["Wonders overlay", "Peaks, parks, heritage sites on the map"],
    )

    def fetch(self, force=False):
        self.download(UNESCO_URL, "unesco_whc_nepal.json", force=force)
        # Wikidata SPARQL is sometimes rate-limited mid-outage; treat its two queries
        # as best-effort so UNESCO still ships even when SPARQL is down.
        for name, url in (("wikidata_peaks.json", PEAKS_URL),
                          ("wikidata_protected.json", PROTECTED_URL)):
            try:
                self.download(url, name, force=force,
                              headers={"Accept": "application/sparql-results+json"})
            except Exception as e:
                print(f"    ⚠ Wikidata {name} unavailable ({e}); skipping")

    def process(self):
        # ---- UNESCO ----
        unesco_raw = json.loads((self.raw_dir / "unesco_whc_nepal.json").read_text())
        unesco = []
        for r in unesco_raw.get("results", []):
            g = r.get("geo_point_2d") or {}
            lon, lat = g.get("lon"), g.get("lat")
            if lon is None or lat is None:
                continue
            unesco.append({
                "id_no": r.get("id_no"),
                "name": r.get("name_en"),
                "category": r.get("category"),
                "inscribed": r.get("date_inscribed"),
                "area_ha": r.get("area_hectares"),
                "lon": lon, "lat": lat,
            })

        # ---- Peaks (optional; may be missing if SPARQL was down at fetch time) ----
        peaks = []
        peaks_path = self.raw_dir / "wikidata_peaks.json"
        peaks_raw = json.loads(peaks_path.read_text()) if peaks_path.exists() else {}
        for b in peaks_raw.get("results", {}).get("bindings", []):
            label = (b.get("itemLabel") or {}).get("value", "")
            elev = (b.get("elev") or {}).get("value")
            prom = (b.get("prominence") or {}).get("value")
            coord = _wkt_point((b.get("coord") or {}).get("value", ""))
            if not coord:
                continue
            peaks.append({
                "name": label,
                "elevation_m": float(elev) if elev else None,
                "prominence_m": float(prom) if prom else None,
                "lon": coord[0], "lat": coord[1],
            })

        # ---- Protected areas (optional) ----
        protected = []
        prot_path = self.raw_dir / "wikidata_protected.json"
        prot_raw = json.loads(prot_path.read_text()) if prot_path.exists() else {}
        for b in prot_raw.get("results", {}).get("bindings", []):
            label = (b.get("itemLabel") or {}).get("value", "")
            kind = (b.get("type") or {}).get("value", "")
            area = (b.get("area_km2") or {}).get("value")
            coord = _wkt_point((b.get("coord") or {}).get("value", ""))
            if not coord:
                continue
            protected.append({
                "name": label,
                "type": kind,
                "area_km2": float(area) if area else None,
                "lon": coord[0], "lat": coord[1],
            })

        return {
            "vintage": "UNESCO WHC open data + Wikidata (snapshot)",
            "_files": ["unesco_whc_nepal.json", "wikidata_peaks.json",
                       "wikidata_protected.json"],
            "unesco": unesco,
            "peaks": peaks,
            "protected": protected,
        }
