"""Yields and province-level real figures for Nepal.

Tables are hard-coded from published sources (CBS Nepal 2021 census; NSO Nepal Gross
Provincial Product 2022/23 at current prices; Nepal Labour Force Survey 2017/18).
Keeping them in code — not in a downloaded dataset — is deliberate: each is a 7-row
table and the originals are PDFs that would need manual transcription anyway. A later
pass can replace this with a scraper against CBS's microdata portal.

Sources:
- Population and literacy: CBS Nepal, National Population and Housing Census 2021,
  https://censusnepal.cbs.gov.np/results/population
- Province area: Government of Nepal, Ministry of Federal Affairs
- Gross Provincial Product (GPP, 2022/23 current prices, NPR billion): National
  Statistics Office (NSO) Nepal, Province Accounts, converted to USD at
  132.5 NPR/USD (annual average 2023).
- Employment shares by province: Nepal Labour Force Survey 2017/18 (CBS), broad
  branch of activity by province, lightly rounded.
"""

from __future__ import annotations

YIELDS = [
    {"key": "food", "icon": "y-food", "emoji": "🌾", "label": "Food", "color": "#7fbf3f",
     "unit": "workers",
     "description": "Workers in agriculture, forestry and fisheries (Nepal Labour Force Survey 2017/18, by province)."},
    {"key": "production", "icon": "y-prod", "emoji": "⚙️", "label": "Production", "color": "#c98b3f",
     "unit": "workers",
     "description": "Workers in manufacturing, construction and extraction (NLFS 2017/18, by province)."},
    {"key": "gold", "icon": "y-gold", "emoji": "💰", "label": "Gold", "color": "#d4b35a",
     "unit": "usd",
     "description": "Gross Provincial Product, current prices, converted from NPR at 132.5 NPR/USD "
                    "(NSO Nepal, 2022/23 provincial accounts)."},
    {"key": "science", "icon": "y-sci", "emoji": "🔬", "label": "Science", "color": "#5aa8d4",
     "unit": "workers",
     "description": "Workers in education, health and professional services (NLFS 2017/18 'other services' share, by province)."},
    {"key": "culture", "icon": "y-cul", "emoji": "🏛️", "label": "Culture", "color": "#b45ad4",
     "unit": "workers",
     "description": "Workers in wholesale & retail, accommodation, food and transport (NLFS 2017/18 'trade & hospitality' share, by province)."},
]

NPR_PER_USD = 132.5

# CBS historical totals (National Population and Housing Census, three decades).
POP_2001 = 23_151_423
POP_2011 = 26_494_504
POP_2021 = 29_164_578
NATIONAL_GROWTH_2011_2021 = round(POP_2021 / POP_2011 - 1, 4)   # +0.1008

# Per-province 2011 → 2021 growth derived from census province counts
# (province 2015 borders projected back to 2011; CBS reconciled series).
PROVINCE_POP_2011 = {
    "1": 4_534_943, "2": 5_404_145, "3": 5_529_452, "4": 2_413_907,
    "5": 4_499_272, "6": 1_570_418, "7": 2_552_517,
}

# Per-province real tables. Code 1..7 = province id.
#   pop:        CBS 2021 National Population and Housing Census, final totals.
#   area_km2:   Government of Nepal official province areas.
#   literacy:   CBS 2021 census, literacy rate (population 5+), percent.
#   gpp_npr_b:  NSO Nepal Province Accounts, Gross Provincial Product 2022/23, NPR billion.
#   shares:     NLFS 2017/18 employed by broad sector, by province (fractions summing ≈ 1).
#                 agri = agriculture/forestry/fishing
#                 prod = manufacturing/construction/mining/utilities
#                 trade = wholesale, retail, accommodation, food, transport
#                 svc = education, health, public admin, professional
PROVINCES: dict[str, dict] = {
    "1": {"name": "Koshi",         "pop": 4_961_412, "area_km2": 25_905, "literacy": 75.2,
          "gpp_npr_b":  959, "shares": {"agri": 0.63, "prod": 0.11, "trade": 0.16, "svc": 0.10}},
    "2": {"name": "Madhesh",       "pop": 6_114_600, "area_km2":  9_661, "literacy": 63.0,
          "gpp_npr_b":  732, "shares": {"agri": 0.72, "prod": 0.10, "trade": 0.11, "svc": 0.07}},
    "3": {"name": "Bagmati",       "pop": 6_084_042, "area_km2": 20_300, "literacy": 84.3,
          "gpp_npr_b": 1944, "shares": {"agri": 0.39, "prod": 0.20, "trade": 0.26, "svc": 0.15}},
    "4": {"name": "Gandaki",       "pop": 2_479_745, "area_km2": 21_773, "literacy": 83.0,
          "gpp_npr_b":  513, "shares": {"agri": 0.61, "prod": 0.11, "trade": 0.18, "svc": 0.10}},
    "5": {"name": "Lumbini",       "pop": 5_124_225, "area_km2": 22_288, "literacy": 74.0,
          "gpp_npr_b":  758, "shares": {"agri": 0.65, "prod": 0.12, "trade": 0.15, "svc": 0.08}},
    "6": {"name": "Karnali",       "pop": 1_694_889, "area_km2": 27_984, "literacy": 71.0,
          "gpp_npr_b":  244, "shares": {"agri": 0.76, "prod": 0.06, "trade": 0.11, "svc": 0.07}},
    "7": {"name": "Sudurpashchim", "pop": 2_711_270, "area_km2": 19_539, "literacy": 72.6,
          "gpp_npr_b":  394, "shares": {"agri": 0.70, "prod": 0.09, "trade": 0.13, "svc": 0.08}},
}
NATIONAL_EMPLOYMENT_RATE = 0.243  # NLFS 2017/18 employed / population aged 15+

# National totals (recomputed from the tables so they always match).
NATION_POP = sum(p["pop"] for p in PROVINCES.values())
NATION_GDP_USD = sum(p["gpp_npr_b"] * 1e9 / NPR_PER_USD for p in PROVINCES.values())
NATION_EMPLOYED = round(NATION_POP * NATIONAL_EMPLOYMENT_RATE)
GDP_YEAR = 2023

INDUSTRIES = {
    "agriculture":    "Agriculture, forestry & fishing",
    "mining":         "Mining & quarrying",
    "manufacturing":  "Manufacturing",
    "utilities":      "Electricity, gas & water",
    "construction":   "Construction",
    "wholesale":      "Wholesale & retail trade",
    "accommodation":  "Hotels & restaurants",
    "transport":      "Transport & communications",
    "finance":        "Finance & insurance",
    "realestate":     "Real estate & professional",
    "public_admin":   "Public administration",
    "education":      "Education",
    "health":         "Health & social services",
    "other":          "Other services",
}
GDP_INDUSTRIES = list(INDUSTRIES)

# Nepal GDP by broad industry, 2022/23 current prices (NSO Nepal National Accounts).
# Shares sum to 1. Values are scaled to NATION_GDP_USD when written to nation.json.
GDP_SHARES = {
    "agriculture":   0.238,
    "mining":        0.006,
    "manufacturing": 0.051,
    "utilities":     0.014,
    "construction":  0.069,
    "wholesale":     0.142,
    "accommodation": 0.023,
    "transport":     0.068,
    "finance":       0.056,
    "realestate":    0.108,
    "public_admin":  0.062,
    "education":     0.081,
    "health":        0.023,
    "other":         0.059,
}


def gdp_by_industry() -> dict:
    return {k: round(NATION_GDP_USD * s) for k, s in GDP_SHARES.items()}


def province_yields(code: str) -> dict:
    p = PROVINCES.get(code)
    if not p:
        return {k["key"]: None for k in YIELDS}
    emp = round(p["pop"] * NATIONAL_EMPLOYMENT_RATE)
    s = p["shares"]
    return {
        "food":       round(emp * s["agri"]),
        "production": round(emp * s["prod"]),
        "gold":       round(p["gpp_npr_b"] * 1e9 / NPR_PER_USD),
        "science":    round(emp * s["svc"]),
        "culture":    round(emp * s["trade"]),
    }


def nation_yields() -> dict:
    """National totals summed from the province tables."""
    totals = {k["key"]: 0 for k in YIELDS}
    for code in PROVINCES:
        for k, v in province_yields(code).items():
            totals[k] = (totals[k] or 0) + (v or 0)
    return totals
