"""Yields definition for Nepal (schema-compatible with the US build).

Gold is Gross Domestic Product (USD, World Bank). Food, Production, Science and Culture are
share-of-workforce proxies: agriculture, industry, education and services/tourism, from
Nepal Labour Force Survey 2017/18 published shares. The walking skeleton uses national
totals and splits them to provinces by population share — a later pass replaces this with
real CBS Nepal 2021 and NSO data.
"""

from __future__ import annotations

YIELDS = [
    {"key": "food", "icon": "y-food", "emoji": "🌾", "label": "Food", "color": "#7fbf3f",
     "unit": "workers",
     "description": "Workers in agriculture, forestry and fisheries (Nepal Labour Force Survey)."},
    {"key": "production", "icon": "y-prod", "emoji": "⚙️", "label": "Production", "color": "#c98b3f",
     "unit": "workers",
     "description": "Workers in manufacturing, construction and extraction."},
    {"key": "gold", "icon": "y-gold", "emoji": "💰", "label": "Gold", "color": "#d4b35a",
     "unit": "usd",
     "description": "Gross Domestic Product at current prices, USD (World Bank, latest year)."},
    {"key": "science", "icon": "y-sci", "emoji": "🔬", "label": "Science", "color": "#5aa8d4",
     "unit": "workers",
     "description": "Workers in education and professional services (Nepal Labour Force Survey)."},
    {"key": "culture", "icon": "y-cul", "emoji": "🏛️", "label": "Culture", "color": "#b45ad4",
     "unit": "workers",
     "description": "Workers in tourism, accommodation, food, arts and entertainment (Nepal Labour Force Survey)."},
]

# Nepal national totals used by the walking skeleton. Populations are 2021 Census; GDP is
# World Bank 2023 current-USD; employment shares are NLFS 2017/18 broad categories.
NATION = {
    "population": 29_164_578,
    "employed": 7_086_000,   # ~24% of population, NLFS employed persons 15+
    "gdp": 40_830_000_000,   # USD, 2023, World Bank
    "gdp_year": 2023,
    "shares": {
        "food":       0.603,  # Agriculture
        "production": 0.120,  # Industry / construction
        "science":    0.035,  # Education + professional
        "culture":    0.094,  # Tourism, services
    },
}

# Industry labels for nation.json (short reader-friendly names).
INDUSTRIES = {
    "agriculture": "Agriculture, forestry & fishing",
    "industry": "Industry & construction",
    "services": "Services, trade & tourism",
    "government": "Public administration & education",
}

GDP_INDUSTRIES = list(INDUSTRIES)


def province_yields(population: int) -> dict:
    """Workforce proxies and GDP split for a province, proportional to its population."""
    share = population / NATION["population"] if NATION["population"] else 0
    emp = NATION["employed"] * share
    return {
        "food":       round(emp * NATION["shares"]["food"]),
        "production": round(emp * NATION["shares"]["production"]),
        "gold":       round(NATION["gdp"] * share),
        "science":    round(emp * NATION["shares"]["science"]),
        "culture":    round(emp * NATION["shares"]["culture"]),
    }


def nation_yields() -> dict:
    emp = NATION["employed"]
    return {
        "food":       round(emp * NATION["shares"]["food"]),
        "production": round(emp * NATION["shares"]["production"]),
        "gold":       NATION["gdp"],
        "science":    round(emp * NATION["shares"]["science"]),
        "culture":    round(emp * NATION["shares"]["culture"]),
    }
