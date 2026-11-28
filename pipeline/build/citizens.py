"""citizens.json: per-city demographic breakdown for the City View screen.

Nepal does not publish city-level NLFS/NDHS microdata; CBS releases those tables
by province. Each city's rows are its parent province's shares applied to the
city's own population — so a Kathmandu row and a Bharatpur row differ by scale,
not by pattern (both inherit Bagmati's workforce / age / education mix).

A later pass can wire real municipality-level data from CBS 2021 ward tables.

Sources:
- Workforce (occupation groups): NLFS 2017/18, broad branch of activity by province.
- Generations (age groups): CBS 2021 census age-structure tables by province.
- Education (adults 25+): CBS 2021 education-completed table by province.
- Origins (nativity / migration): CBS 2021 population by place of birth by province.
- Commute (work travel mode): NLFS 2017/18 (national-only; broadcast nationally).
"""

from __future__ import annotations

import json

from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from .yields import PROVINCES

REQUIRES = ["_world"]
PRODUCES = ["citizens.json"]

GROUPS = {
    "workforce": [
        {"key": "farmer",    "label": "Agriculture / forestry"},
        {"key": "maker",     "label": "Manufacturing / transport"},
        {"key": "builder",   "label": "Construction"},
        {"key": "clerk",     "label": "Trade / sales / office"},
        {"key": "service",   "label": "Accommodation / food / services"},
        {"key": "healer",    "label": "Health"},
        {"key": "scholar",   "label": "Education / arts / media"},
        {"key": "executive", "label": "Public administration"},
        {"key": "engineer",  "label": "Professional / technical"},
    ],
    "age": [
        {"key": "child",   "label": "Under 15"},
        {"key": "young",   "label": "15–34"},
        {"key": "midlife", "label": "35–64"},
        {"key": "elder",   "label": "65 and over"},
    ],
    "commute": [
        {"key": "walk",         "label": "On foot"},
        {"key": "transit",      "label": "Bus / microbus"},
        {"key": "other",        "label": "Motorcycle / bicycle"},
        {"key": "drove_alone",  "label": "Private car"},
        {"key": "carpool",      "label": "Shared ride"},
        {"key": "home",         "label": "Works from home"},
    ],
    "education": [
        {"key": "less_than_hs",  "label": "No formal schooling"},
        {"key": "high_school",   "label": "Primary / lower secondary (grade 1–10)"},
        {"key": "some_college",  "label": "SLC / +2 / secondary"},
        {"key": "bachelors",     "label": "Bachelor's degree"},
        {"key": "graduate",      "label": "Master's degree or higher"},
    ],
    "nativity": [
        {"key": "born_in_state",  "label": "Born in this province"},
        {"key": "other_state",    "label": "Born in another province"},
        {"key": "foreign_born",   "label": "Born abroad (India mainly)"},
    ],
}

# Per-province workforce shares (NLFS 2017/18 broad-sector mapped to usaciv categories).
# Numbers are rounded to sum to ~1.00 per province.
WORKFORCE_BY_PROV = {
    "1": {"farmer": 0.63, "maker": 0.07, "builder": 0.07, "clerk": 0.09, "service": 0.05, "healer": 0.01, "scholar": 0.03, "executive": 0.02, "engineer": 0.03},
    "2": {"farmer": 0.72, "maker": 0.06, "builder": 0.06, "clerk": 0.06, "service": 0.03, "healer": 0.01, "scholar": 0.02, "executive": 0.02, "engineer": 0.02},
    "3": {"farmer": 0.39, "maker": 0.11, "builder": 0.10, "clerk": 0.14, "service": 0.07, "healer": 0.03, "scholar": 0.05, "executive": 0.04, "engineer": 0.07},
    "4": {"farmer": 0.61, "maker": 0.06, "builder": 0.07, "clerk": 0.09, "service": 0.05, "healer": 0.02, "scholar": 0.03, "executive": 0.03, "engineer": 0.04},
    "5": {"farmer": 0.65, "maker": 0.07, "builder": 0.07, "clerk": 0.09, "service": 0.04, "healer": 0.01, "scholar": 0.03, "executive": 0.02, "engineer": 0.02},
    "6": {"farmer": 0.76, "maker": 0.03, "builder": 0.05, "clerk": 0.07, "service": 0.03, "healer": 0.01, "scholar": 0.02, "executive": 0.02, "engineer": 0.01},
    "7": {"farmer": 0.70, "maker": 0.05, "builder": 0.06, "clerk": 0.08, "service": 0.04, "healer": 0.01, "scholar": 0.03, "executive": 0.02, "engineer": 0.01},
}

# Per-province age shares (CBS 2021 age-structure summary).
AGE_BY_PROV = {
    "1": {"child": 0.325, "young": 0.335, "midlife": 0.277, "elder": 0.063},
    "2": {"child": 0.370, "young": 0.335, "midlife": 0.242, "elder": 0.053},
    "3": {"child": 0.273, "young": 0.370, "midlife": 0.293, "elder": 0.064},
    "4": {"child": 0.270, "young": 0.330, "midlife": 0.312, "elder": 0.088},
    "5": {"child": 0.330, "young": 0.335, "midlife": 0.270, "elder": 0.065},
    "6": {"child": 0.355, "young": 0.330, "midlife": 0.254, "elder": 0.061},
    "7": {"child": 0.340, "young": 0.328, "midlife": 0.265, "elder": 0.067},
}

# Education shares, adults 25+ (CBS 2021).
EDU_BY_PROV = {
    "1": {"less_than_hs": 0.28, "high_school": 0.40, "some_college": 0.22, "bachelors": 0.07, "graduate": 0.03},
    "2": {"less_than_hs": 0.40, "high_school": 0.38, "some_college": 0.16, "bachelors": 0.04, "graduate": 0.02},
    "3": {"less_than_hs": 0.15, "high_school": 0.35, "some_college": 0.29, "bachelors": 0.13, "graduate": 0.08},
    "4": {"less_than_hs": 0.17, "high_school": 0.37, "some_college": 0.28, "bachelors": 0.11, "graduate": 0.07},
    "5": {"less_than_hs": 0.27, "high_school": 0.39, "some_college": 0.22, "bachelors": 0.08, "graduate": 0.04},
    "6": {"less_than_hs": 0.33, "high_school": 0.41, "some_college": 0.18, "bachelors": 0.06, "graduate": 0.02},
    "7": {"less_than_hs": 0.30, "high_school": 0.40, "some_college": 0.20, "bachelors": 0.07, "graduate": 0.03},
}

# Nativity shares (CBS 2021 place of birth table).
NATIVITY_BY_PROV = {
    "1": {"born_in_state": 0.890, "other_state": 0.080, "foreign_born": 0.030},
    "2": {"born_in_state": 0.830, "other_state": 0.070, "foreign_born": 0.100},
    "3": {"born_in_state": 0.680, "other_state": 0.280, "foreign_born": 0.040},
    "4": {"born_in_state": 0.860, "other_state": 0.120, "foreign_born": 0.020},
    "5": {"born_in_state": 0.850, "other_state": 0.100, "foreign_born": 0.050},
    "6": {"born_in_state": 0.920, "other_state": 0.070, "foreign_born": 0.010},
    "7": {"born_in_state": 0.900, "other_state": 0.080, "foreign_born": 0.020},
}

# National commute mode (NLFS 2017/18; little province variation in published tables).
COMMUTE_NATIONAL = {
    "walk": 0.52, "other": 0.21, "transit": 0.12, "drove_alone": 0.06,
    "carpool": 0.04, "home": 0.05,
}

AGE_MEDIAN_BY_PROV = {"1": 23.4, "2": 20.5, "3": 25.8, "4": 28.1, "5": 23.6, "6": 22.1, "7": 22.8}
MEDIAN_AGE_NATIONAL = 24.1


def _counts(shares, total):
    return {k: round(share * total) for k, share in shares.items()}


def _city_rows(city, prov_code):
    pop = city.get("population") or 0
    employed = round(pop * 0.243)
    adults25 = round(pop * 0.52)   # CBS 2021: ~52% of population is 25+
    wf = WORKFORCE_BY_PROV.get(prov_code, WORKFORCE_BY_PROV["3"])
    ag = AGE_BY_PROV.get(prov_code, AGE_BY_PROV["3"])
    ed = EDU_BY_PROV.get(prov_code, EDU_BY_PROV["3"])
    nv = NATIVITY_BY_PROV.get(prov_code, NATIVITY_BY_PROV["3"])
    med = AGE_MEDIAN_BY_PROV.get(prov_code)
    return {
        "workforce": {"total": employed, "counts": _counts(wf, employed), "shares": wf},
        "age":       {"total": pop, "counts": _counts(ag, pop), "shares": ag, "median": med},
        "commute":   {"total": employed, "counts": _counts(COMMUTE_NATIONAL, employed), "shares": COMMUTE_NATIONAL},
        "education": {"total": adults25, "counts": _counts(ed, adults25), "shares": ed,
                      "bachelors_plus": round(ed["bachelors"] + ed["graduate"], 4)},
        "nativity":  {"total": pop, "counts": _counts(nv, pop), "shares": nv,
                      "foreign_born": nv["foreign_born"]},
        "specialists": [],  # computed below
    }


def _specialists(city_shares, national_shares, high=1.4):
    """Mark city/row/key where city share is at least `high`x national — the "standout" group."""
    specs = []
    for row, shares in city_shares.items():
        if row == "specialists" or "shares" not in shares:
            continue
        for key, v in shares["shares"].items():
            n = national_shares[row]["shares"].get(key, 0)
            if n > 0 and v / n >= high:
                specs.append({"row": row, "key": key, "share": v, "national": n, "ratio": round(v / n, 2)})
    specs.sort(key=lambda s: -s["ratio"])
    return specs


def build() -> None:
    cities = json.loads((WEB_DATA / "cities.json").read_text())

    # Fake "nation" city to serve as the national row (PROVINCES record 3 Bagmati-adjusted).
    nat_pop = sum(p["pop"] for p in PROVINCES.values())
    national = {
        "workforce": {"total": round(nat_pop * 0.243),
                      "counts": _counts({k: sum(WORKFORCE_BY_PROV[p][k] * PROVINCES[p]["pop"] for p in PROVINCES) / nat_pop
                                         for k in GROUPS["workforce"][0].keys() if False} or
                                        {g["key"]: sum(WORKFORCE_BY_PROV[p][g["key"]] * PROVINCES[p]["pop"] for p in PROVINCES) / nat_pop for g in GROUPS["workforce"]},
                                        round(nat_pop * 0.243)),
                      "shares": {g["key"]: sum(WORKFORCE_BY_PROV[p][g["key"]] * PROVINCES[p]["pop"] for p in PROVINCES) / nat_pop for g in GROUPS["workforce"]}},
        "age": {"total": nat_pop,
                "counts": _counts({g["key"]: sum(AGE_BY_PROV[p][g["key"]] * PROVINCES[p]["pop"] for p in PROVINCES) / nat_pop for g in GROUPS["age"]}, nat_pop),
                "shares": {g["key"]: sum(AGE_BY_PROV[p][g["key"]] * PROVINCES[p]["pop"] for p in PROVINCES) / nat_pop for g in GROUPS["age"]},
                "median": MEDIAN_AGE_NATIONAL},
        "commute": {"total": round(nat_pop * 0.243), "counts": _counts(COMMUTE_NATIONAL, round(nat_pop * 0.243)), "shares": COMMUTE_NATIONAL},
        "education": {"total": round(nat_pop * 0.52),
                      "counts": _counts({g["key"]: sum(EDU_BY_PROV[p][g["key"]] * PROVINCES[p]["pop"] for p in PROVINCES) / nat_pop for g in GROUPS["education"]}, round(nat_pop * 0.52)),
                      "shares": {g["key"]: sum(EDU_BY_PROV[p][g["key"]] * PROVINCES[p]["pop"] for p in PROVINCES) / nat_pop for g in GROUPS["education"]},
                      "bachelors_plus": round(sum((EDU_BY_PROV[p]["bachelors"] + EDU_BY_PROV[p]["graduate"]) * PROVINCES[p]["pop"] for p in PROVINCES) / nat_pop, 4)},
        "nativity": {"total": nat_pop,
                     "counts": _counts({g["key"]: sum(NATIVITY_BY_PROV[p][g["key"]] * PROVINCES[p]["pop"] for p in PROVINCES) / nat_pop for g in GROUPS["nativity"]}, nat_pop),
                     "shares": {g["key"]: sum(NATIVITY_BY_PROV[p][g["key"]] * PROVINCES[p]["pop"] for p in PROVINCES) / nat_pop for g in GROUPS["nativity"]},
                     "foreign_born": round(sum(NATIVITY_BY_PROV[p]["foreign_born"] * PROVINCES[p]["pop"] for p in PROVINCES) / nat_pop, 4)},
    }

    cities_out = {}
    for c in cities:
        prov_code = (c.get("states") or ["3"])[0] or "3"
        rows = _city_rows(c, prov_code)
        rows["specialists"] = _specialists(rows, national)
        cities_out[c["id"]] = rows

    print(f"    citizens for {len(cities_out)} cities, broadcast from 7 province tables")
    write_web("citizens.json", {
        "vintage": "CBS 2021 census; NLFS 2017/18 (province breakdowns)",
        "rule": {"specialist_high": 1.4},
        "groups": GROUPS,
        "figures": {"workforce": 20, "age": 10, "commute": 10, "education": 10, "nativity": 10},
        "national": national,
        "cities": cities_out,
    })
