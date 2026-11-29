"""NSO Nepal Census 2021 long-form tables, by local level.

Seventeen CSVs from the National Statistics Office covering household facilities,
cooking fuel, water, lighting, toilets, absent population (international migration),
age structure, literacy, education, place of birth, economic activity, occupation and
industry. All are indexed by the 2017 local-level pcode (753 units); here we aggregate
them up to district and province.

Published by NSO under a published-statistics-with-attribution convention (no CC
reuse licence stated). Per-URL SHA checks feed the Almanac card.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

from ..core.source import Source, SourceInfo

BASE = "https://censusresults.nsonepal.gov.np/files/longform-dataset/"

# NSO uses parenthesised district names for Rukum and Nawalparasi; OCHA ships the
# plain East / West suffix. Normalise NSO → OCHA so builders join on a single key.
NSO_TO_OCHA = {
    "Rukum (East)": "Rukum East",
    "Rukum (West)": "Rukum West",
    "Nawalparasi (Bardaghat Susta East)": "Nawalparasi East",
    "Nawalparasi (Bardaghat Susta West)": "Nawalparasi West",
}

FILES = {
    "hh_ownership":     "Hhld01_OwnershipOfHouse.csv",
    "hh_water":         "Hhld06_SourceOfDrinkingWater.csv",
    "hh_cooking_fuel":  "Hhld07_TypeOfCookingFuel.csv",
    "hh_lighting":      "Hhld08_SourceOfLighting.csv",
    "hh_toilet":        "Hhld09_TypeOfToiletUsed.csv",
    "hh_facility":      "Hhld10_HouseholdFacility.csv",
    "hh_absent":        "Hhld17_AbsentHousehold.csv",
    "pop_abs_country":  "Hhld19_AbsentPopnByCountry.csv",
    "pop_abs_reason":   "Hhld20_AbsentPopnByReasonOfAbsence.csv",
    "pop_by_sex":       "Indv01_PopulationBySex.csv",
    "pop_by_age5":      "Indv04_PopulationByFiveYear.csv",
    "pop_literacy":     "Indv17_PopulationByLiteracyStatus.csv",
    "pop_education":    "Indv18_PopulationByEduLevel.csv",
    "pop_place_birth":  "Indv22_PopulationByPlaceOfBirth.csv",
    "pop_eco_activity": "Indv53_PopulationByEcoActivity.csv",
    "pop_occupation":   "Indv55_PopulationByOccupation.csv",
    "pop_industry":     "Indv56_PopulationByIndustry.csv",
}


def _read_csv(path: Path) -> tuple[list[str], list[list[str]]]:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        rows = list(reader)
    if not rows:
        return [], []
    return [c.strip() for c in rows[0]], [[c.strip() for c in r] for r in rows[1:]]


def _to_int(s: str) -> int:
    s = (s or "").replace(",", "").strip()
    if not s or s == "-":
        return 0
    try:
        return int(float(s))
    except ValueError:
        return 0


def _find_col(header: list[str], candidates: list[str]) -> int:
    low = [h.lower() for h in header]
    for c in candidates:
        c = c.lower()
        for i, h in enumerate(low):
            if c == h or c in h:
                return i
    return -1


class NepalCensusLong(Source):
    info = SourceInfo(
        id="nepal_census_long",
        title="Nepal Census 2021 long-form tables",
        publisher="National Statistics Office, Government of Nepal",
        homepage="https://censusresults.nsonepal.gov.np/",
        license="© NSO Nepal. Published statistics used with attribution.",
        description=(
            "Seventeen NSO long-form CSVs covering household facilities (cooking fuel, "
            "water, lighting, toilets, radio / TV / phone / internet / computer / "
            "vehicle), international migration (absent-population by destination and "
            "reason), age structure, literacy, education, place of birth, economic "
            "activity, occupation and industry — all by 2017 local level."
        ),
        used_for=[
            "Household-facility lenses",
            "Cooking-fuel lens",
            "International-migration lens",
            "Age-pyramid / dependency",
            "Literacy / education lenses",
            "Industry / occupation lenses",
        ],
    )

    def fetch(self, force=False):
        for key, name in FILES.items():
            self.download(BASE + name, name, force=force)

    def process(self):
        # NSO CSVs share a header layout: prov,dist,gapa,provname,dname,gapaname,
        # rowtotal, <per-category counts>. Each file carries three levels of aggregation
        # inline:
        #   - prov=0,dist=0,gapa=0: national total ("NEPAL")
        #   - prov≠0,dist=0,gapa=0: province total
        #   - prov≠0,dist≠0,gapa=0: district total ← what we want
        #   - prov≠0,dist≠0,gapa≠0: local-level detail
        # We pull the district-total row directly.
        def _district_sums(name: str, pick: dict[str, list[str]], num=_to_int,
                           extra_zero: list[str] | None = None) -> dict:
            """Return {district_name: {out_key: value}} taken from the district-total row.

            `pick` maps output key → list of raw-column name substrings to add together."""
            path = self.raw_dir / name
            header, rows = _read_csv(path)
            low = [h.lower() for h in header]

            def col(substr: str) -> int:
                s = substr.lower()
                for i, h in enumerate(low):
                    if s == h or s in h:
                        return i
                return -1

            dist_c, gapa_c = col("dist"), col("gapa")
            dname_c = col("dname")
            if dname_c < 0 or dist_c < 0 or gapa_c < 0:
                return {}
            extra_idx = [col(c) for c in (extra_zero or []) if col(c) >= 0]

            picks: dict[str, list[int]] = {}
            for out, parts in pick.items():
                idxs = [col(p) for p in parts]
                idxs = [i for i in idxs if i >= 0]
                if idxs:
                    picks[out] = idxs

            out: dict[str, dict] = {}
            for r in rows:
                # district-total row: dist != 0 AND gapa == 0
                if gapa_c >= len(r) or _to_int(r[gapa_c]) != 0:
                    continue
                if dist_c >= len(r) or _to_int(r[dist_c]) == 0:
                    continue
                if any(i >= len(r) or _to_int(r[i]) != 0 for i in extra_idx):
                    continue
                d = r[dname_c].strip() if dname_c < len(r) else ""
                if not d or d.upper() == "NEPAL":
                    continue
                # Normalise to title-case (NSO sends "KATHMANDU") and map NSO-specific
                # parenthesised names to OCHA's East/West suffix.
                d = d.title().replace("(East)", "(East)").replace("(West)", "(West)")
                d = NSO_TO_OCHA.get(d, d)
                bucket = {}
                for key, idxs in picks.items():
                    bucket[key] = sum(num(r[i]) for i in idxs if i < len(r))
                out[d] = bucket
            return out

        def _district_floats(name: str, pick: dict[str, list[str]]) -> dict:
            """Same as _district_sums but preserves float rates."""
            def to_float(s):
                s = (s or "").replace(",", "").strip()
                if not s or s == "-":
                    return 0.0
                try:
                    return float(s)
                except ValueError:
                    return 0.0
            return _district_sums(name, pick, num=to_float)

        # Cooking fuel: firewood, LPG, electricity, cowdung, biogas, kerosene, other
        cooking = _district_sums("Hhld07_TypeOfCookingFuel.csv", {
            "wood": ["firewood"], "lpg": ["lpgas"], "electric": ["electricity"],
            "biogas": ["biogas"], "cowdung": ["cowdung"], "kerosene": ["kerosene"],
            "other": ["others"], "total": ["rowtotal"],
        })

        # Toilet: flush, ordinary, public, no toilet
        toilet = _district_sums("Hhld09_TypeOfToiletUsed.csv", {
            "flush": ["flush"], "ordinary": ["ordinary", "pit"],
            "public": ["public"], "none": ["nottoilet", "nottoilets", "notoilet"],
            "total": ["rowtotal"],
        })

        # Lighting: electricity, solar, kerosene, biogas, other, none
        lighting = _district_sums("Hhld08_SourceOfLighting.csv", {
            "electric": ["electricity"], "solar": ["solar"],
            "kerosene": ["kerosene"], "biogas": ["biogas"],
            "other": ["others"], "none": ["notlight", "nolight"],
            "total": ["rowtotal"],
        })

        # Water: tap, tubewell, spout, covered well, uncovered well, river, other
        water = _district_sums("Hhld06_SourceOfDrinkingWater.csv", {
            "tap": ["tap"], "tubewell": ["tubewell", "handpump"],
            "spout": ["spout"], "well_covered": ["coveredwell"],
            "well_uncovered": ["uncoveredwell"], "river": ["river", "spring"],
            "other": ["others"], "total": ["rowtotal"],
        })

        # Facility: radio, TV, phone, mobile, internet, computer, vehicle, refrigerator, none
        facility = _district_sums("Hhld10_HouseholdFacility.csv", {
            "radio": ["radio"], "tv": ["b_tv", "television"],
            "landline": ["landlinephone"],
            "mobile": ["mobilephone1"], "mobile_multi": ["mobilephone2"],
            "computer": ["computer"], "internet": ["internet"],
            "car": ["carjeep"], "motorcycle": ["motorcycle"],
            "bicycle": ["bicycle"], "fan": ["electricfan"],
            "refrigerator": ["refrigerator"], "washer": ["washingmachine"],
            "ac": ["airconditionr", "airconditioner"],
            "none": ["nofacility"], "total": ["rowtotal"],
        })

        # Sex + demographic headline. Ratios (avg_hhsize, sex_ratio, growth_rate,
        # pop_density) only exist on the district-total row; we preserve the float.
        sex_counts = _district_sums("Indv01_PopulationBySex.csv", {
            "male": ["male"], "female": ["female"],
            "households": ["nhhld"], "total": ["total"],
        })
        sex_rates = _district_floats("Indv01_PopulationBySex.csv", {
            "avg_hhsize": ["avg_hhsize"], "sex_ratio": ["sex_ratio"],
            "growth_rate": ["growth_rate"], "pop_density": ["pop_density"],
        })
        sex = {d: {**sex_counts[d], **sex_rates.get(d, {})} for d in sex_counts}

        # International migration: Hhld19 has extra sex+agegrp dimensions. Pick the
        # all-sexes all-ages row for district totals.
        absent = _district_sums("Hhld19_AbsentPopnByCountry.csv", {
            "total": ["rowtotal"],
            "india": ["a_india"],
            "gulf": ["d_midleast"],
            "malaysia_etc": ["c_asean"],
            "europe": ["f_eucntry"],
            "americas": ["h_northamericn"],
            "oceania": ["l_oceania"],
        }, extra_zero=["sex", "agegrp"])

        return {
            "vintage": "NSO Nepal National Population and Housing Census 2021 (long-form)",
            "_files": list(FILES.values()),
            "cooking_fuel": cooking,
            "toilet": toilet,
            "lighting": lighting,
            "water": water,
            "facility": facility,
            "sex": sex,
            "absent_abroad": absent,
        }
