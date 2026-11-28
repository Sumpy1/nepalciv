# nepalciv: Nepal as a strategy game, built from real data

Source: [github.com/Sumpy1/nepalciv](https://github.com/Sumpy1/nepalciv)

![Hero: Nepal drawn as a 4X strategy map with painted hex terrain, provinces labelled and the Kathmandu banner](docs/images/hero-nepal.jpg)

A visualizer (not a game) that draws the real Federal Democratic Republic of Nepal like a turn-based
strategy map. Hex terrain comes from ETOPO1 elevation. Provinces and districts come from the
2015 constitution via geoBoundaries. Cities, yields, lenses, airports, hydropower plants, UNESCO
sites, national parks and eight-thousander peaks are built from public datasets. Every number is
cited in the in-app Almanac.

This is a port of Andrej Karpathy's [usaciv](https://github.com/karpathy/usaciv). The rendering
engine, hex grid, Almanac, lenses dock and extension API are reused unchanged; the data pipeline,
projection and thresholds are rewritten for Nepal.

<table>
  <tr>
    <td><img src="docs/images/annapurna-nepal.jpg" alt="Annapurna massif at mid zoom: snow-capped peaks with Dhaulagiri, Annapurna I and Manaslu nameplates, Pokhara city banner"></td>
    <td><img src="docs/images/lens-gdp-nepal.jpg" alt="GDP per capita lens: Bagmati coloured red (above $2000/person), Karnali coloured blue (around $900/person)"></td>
  </tr>
  <tr>
    <td><img src="docs/images/lens-density-nepal.jpg" alt="Population density lens: Madhesh in the Terai darkest purple (densest), Karnali palest (sparsest)"></td>
    <td></td>
  </tr>
</table>

## What's in it

- **The map.** Painted hex terrain across the Terai lowlands, Siwalik and middle hills, and the
  High Himalaya, synthesised from ETOPO1 elevation bands (snow and ice above 5,500 m, bare rock
  4,500–5,500 m, alpine 3,000–4,500 m, mixed forest 1,500–3,000 m, subtropical forest 300–1,500 m,
  Terai forest below). 103 × 73 hexes of 5 km radius, Albers equal-area conic centred on 84°E.
  Province borders, rivers (Koshi, Gandaki, Karnali and the Ganges) and the home of the capital,
  Kathmandu.
- **Yields.** Top bar and city banners carry Food, Production, Gold, Science and Culture.
  Gold is **Gross Provincial Product** (NSO Nepal 2022/23, converted at 132.5 NPR/USD). The other
  four are workforce estimates by sector from Nepal Labour Force Survey 2017/18 broken down by
  province.
- **Lenses.** Colour every hex by elevation, population density, literacy rate, GDP per capita,
  agricultural employment share, or services employment share. Legend shows a histogram of the
  distribution and cites the source.
- **Tile improvements.** Highways and railways from Natural Earth 1:10m, 19 airports from the
  CAAN scheduled list (Tribhuvan International, Pokhara International, Gautam Buddha, Lukla,
  Jomsom, Simikot…), and 17 hydropower plants from the WRI Global Power Plant Database
  (Upper Tamakoshi, Kaligandaki A, Middle Marsyangdi…).
- **Wonders.** Nepal's 4 UNESCO World Heritage Sites (Kathmandu Valley, Lumbini, Sagarmatha
  National Park, Chitwan National Park), the 12 national parks gazetted by DNPWC and the 8
  eight-thousanders (Everest, Kangchenjunga, Lhotse, Makalu, Cho Oyu, Dhaulagiri, Manaslu,
  Annapurna I).
- **Provinces and districts.** The 7 provinces created by the 2015 constitution and the 75
  districts covered by geoBoundaries' current release. Province labels sit at the pole of
  inaccessibility of each province's hex footprint.
- **Sharing and navigation.** Every view has a link in the address bar. Search with `/`, press
  `?` for keyboard help, works on phones. Share rendered as a PNG in-browser.

## Quick start

Needs [uv](https://docs.astral.sh/uv/) (it fetches a suitable Python ≥ 3.11). Nothing else to
install.

```bash
uv run python -m pipeline serve        # http://127.0.0.1:8765
```

The generated data (`web/data/`, about 800 kB) is tracked in the repo, so that's all it takes to
run it. `web/` is a self-contained static site that uploads to any static host (Netlify, S3,
GitHub Pages, Cloudflare Pages).

To rebuild the data from the publishers:

```bash
uv run python -m pipeline all          # download (cached) → process → build web/data/*.json → check
```

A full first run downloads about 100 MB of raw data into `data/raw/` (mostly Natural Earth 1:10m
roads and rail), which are then cached. Later runs reuse the cache. The pipeline is Python
standard library only — no numpy, no gdal, no npm.

## How it works

```
pipeline/
  core/        shared plumbing: cached downloads with a provenance manifest (fetch.py),
               the Source base class, projection (geo.py), hex grid (hexgrid.py), atomic JSON IO
  sources/    one module per data source: fetch() raw files, process() → data/interim/<id>.json
  build/      builders that put the sources onto the hex map → web/data/*.json
  check.py    validates web/data/*.json and prints a summary
tests/       unittest suite (standard library only)
web/
  js/          main.js (app shell), camera, hex grid, render/ (map layers, banners, art),
               ui/ (panels, lenses, Almanac, minimap), app/ (API, search, sharing, URL state),
               ext/ (extensions: City View, map layers)
  data/        the generated JSON the browser loads
```

The flow is always **source → interim → builder → web/data**:

- **Sources** download raw files from publishers and turn them into tidy interim JSON.
- **Builders** read interim files and lay their data onto the shared 5 km hex grid. They declare
  `REQUIRES` and `PRODUCES` and run in dependency order.
- **catalog** writes `sources.json` from the source registry and the download manifests, so the
  Almanac's bibliography stays accurate automatically.

### Commands

```bash
uv run python -m pipeline list                        # sources and builders
uv run python -m pipeline fetch [source …]            # download raw files (cached; --force re-downloads)
uv run python -m pipeline process [source …]          # raw → data/interim/<source>.json
uv run python -m pipeline build [builder …]           # interim → web/data; up-to-date builders are skipped
uv run python -m pipeline check                       # validate web/data (exit 1 on FAIL)
uv run python -m pipeline all [--offline]             # fetch + process + build + check
uv run python -m pipeline serve [--port 8765]         # serve web/
uv run python -m unittest discover -s tests           # tests
```

`--offline` never touches the network and uses the newest complete cached release of each source.

## Data sources

All public and none needs an API key. Per-source citations with URLs, SHA-256 checksums and the
exact files used live in the Almanac (open from the top bar).

| Source | Publisher | Used for |
|---|---|---|
| ETOPO1 global relief model | NOAA NCEI (via ERDDAP) | Relief (hills / mountains / peaks), hill-shading, synthetic land cover |
| Natural Earth 1:50m (countries, lakes, rivers) | Natural Earth | Foreign land (India, China), lakes, rivers |
| Natural Earth 1:10m (roads, railroads) | Natural Earth | Highways and railways on the map |
| geoBoundaries gbOpen (NPL ADM1, ADM2) | geoBoundaries (UCSB / wmgeolab) | Province and district borders |
| GeoNames NP country dump | GeoNames | Nepal populated places with known population ≥ 20,000 |

Embedded (non-fetched) tables, each cited inline in the code:

| Table | Original source |
|---|---|
| Province population, area and literacy | CBS Nepal National Population and Housing Census 2021 |
| Gross Provincial Product 2022/23 | NSO Nepal Province Accounts (converted at 132.5 NPR/USD) |
| Employment shares by province | Nepal Labour Force Survey 2017/18 (CBS) |
| Nepal airports | CAAN scheduled list, 2024 (coordinates from Wikipedia infoboxes) |
| Hydropower plants | WRI Global Power Plant Database 1.3.0 (Nepal rows) |
| UNESCO WHS, national parks, eight-thousanders | UNESCO WHL, DNPWC, Nepal Himalayan survey |

### Reading the map honestly

- **Land cover is synthesised.** Instead of a global land-cover raster, hex biomes come from
  ETOPO1 elevation bands (walking-skeleton choice). A follow-up pass can wire in ESA WorldCover
  10 m or Copernicus Global Land Cover 100 m.
- **Lenses are at province resolution.** CBS Nepal publishes per-district data only as PDF; the
  five non-elevation lenses broadcast the province value to every hex of the province.
- **75 districts, not 77.** geoBoundaries' Nepal release holds 75 polygons; two districts are
  missing. A follow-up pass can reconcile against HDX's shapefile.
- **1:10m road linework** does not carry traffic data for Asia and holds older alignments. The
  Mahendra Highway along the Terai is visible; local connectors are not.

### Credits and terms

Code is MIT-licensed, see [LICENSE](LICENSE). The licence covers the code only, not the data.

Data credits:
- Natural Earth, GeoNames and ETOPO1 are open (public domain or CC BY).
- geoBoundaries gbOpen is CC BY 3.0 IGO; the attribution is kept in the Almanac.
- CBS Nepal census and NSO Province Accounts are Government of Nepal publications.
- WRI Global Power Plant Database is CC BY 4.0.
- UNESCO World Heritage List is UNESCO.

This project is not affiliated with or endorsed by any government, statistical office or game
publisher. The strategy-game look is inspired by turn-based 4X games, but every glyph, icon and
texture is drawn in code and originates in Andrej Karpathy's usaciv.

## Ideas

- A real land-cover raster (ESA WorldCover or Copernicus GLC 100 m) instead of the elevation-band
  synthesis.
- Per-district lenses from CBS Nepal 2021 district tables (literacy, dependency ratio, housing,
  access to electricity and piped water).
- Remittance income lens (Nepal Rastra Bank publishes remittance inflows by district of origin).
- Trade routes from Nepal customs export/import flows with India and China.
- Agricultural resource sites (tea in Ilam, cardamom in Taplejung, rice in the Terai).
- Rebuild the `check` module with deep lens / yield / population consistency checks (the US build
  had a 1,000-line `check.py` the Nepal walking skeleton replaced with a 100-line shape checker).

Forks and experiments are welcome.
