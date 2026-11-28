import csv

from ..core.source import Source, SourceInfo

# ETOPO1 (1 arc-minute) via NOAA ERDDAP, sampled every other point (~3.7 km) across Nepal.
# Nepal spans ~26.3°N–30.5°N and ~80.0°E–88.2°E; the window adds a small margin for the map rectangle.
STRIDE = 2  # ERDDAP throttles stride=1 for this window; stride=2 (~3.7 km) ships in seconds
LAT, LON = (26, 31), (80, 89)
URL = (
    "https://coastwatch.pfeg.noaa.gov/erddap/griddap/etopo180.csv"
    f"?altitude%5B({LAT[0]}):{STRIDE}:({LAT[1]})%5D%5B({LON[0]}):{STRIDE}:({LON[1]})%5D"
)
FILE = f"etopo_lat{LAT[0]}_{LAT[1]}_lon{LON[0]}_{LON[1]}_stride{STRIDE}.csv"


class Etopo(Source):
    info = SourceInfo(
        id="etopo",
        title="ETOPO1 global relief model (Nepal window)",
        publisher="NOAA National Centers for Environmental Information (via ERDDAP)",
        homepage="https://www.ncei.noaa.gov/products/etopo-global-relief-model",
        license="Public domain (U.S. Government work)",
        description="Land elevation, sampled every ~3.7 km across Nepal and its margin. Each hex's relief "
        "(flat, hills, mountains, peaks) and its biome come from the mean and roughness of the land samples inside it.",
        used_for=["Relief (hills, mountains, Himalayan peaks)", "Hill-shading", "Synthetic land cover"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        lat, lon, alt = [], [], []
        with open(self.raw_dir / FILE, newline="") as f:
            rows = csv.reader(f)
            next(rows), next(rows)  # header + units
            for la, lo, al in rows:
                if al == "NaN":
                    continue
                lat.append(round(float(la), 4))
                lon.append(round(float(lo), 4))
                alt.append(int(float(al)))
        return {
            "vintage": "ETOPO1, 1 arc-minute, sampled every ~3.7 km",
            "_files": [FILE],
            "lat": lat,
            "lon": lon,
            "alt": alt,
        }
