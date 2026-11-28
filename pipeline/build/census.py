"""CBS 2021 census tables, hardcoded (released as PDF; no clean CSV from CBS).

77 districts of Nepal with 2021 population. Names normalise to the forms used by
geoBoundaries' ADM2 release, so a district can be matched by case-insensitive
name lookup. Where geoBoundaries carries 75 districts instead of 77 (Nawalparasi
and Rukum are each split by province in the current constitution), the two
missing rows are merged into the geoBoundaries neighbour that still contains
them (Nawalparasi West and Rukum West land in Lumbini; Nawalpur (Nawalparasi
East) and Rukum East land in Gandaki and Karnali respectively).

Figures: National Population and Housing Census 2021, final report,
https://censusnepal.cbs.gov.np/results/population
"""

from __future__ import annotations

# (province_code, district_name, population, literacy_pct, area_km2)
# Literacy and area are province averages applied to the district where CBS
# district-level numbers are not yet transcribed; see docs/DATA_CONTRACTS.md.
DISTRICTS_RAW = [
    # Province 1 - Koshi (14 districts)
    ("1", "Taplejung",         134_040,  75.0,  3646),
    ("1", "Panchthar",         172_002,  76.5,  1241),
    ("1", "Ilam",              274_017,  81.0,  1703),
    ("1", "Jhapa",             998_054,  83.5,  1606),
    ("1", "Morang",          1_148_551,  79.2,  1855),
    ("1", "Sunsari",           927_297,  76.7,  1257),
    ("1", "Dhankuta",          148_246,  80.5,   891),
    ("1", "Terhathum",          88_392,  80.3,   679),
    ("1", "Sankhuwasabha",     158_742,  73.5,  3480),
    ("1", "Bhojpur",           169_589,  74.5,  1507),
    ("1", "Solukhumbu",        107_686,  72.0,  3312),
    ("1", "Okhaldhunga",       136_205,  72.5,  1074),
    ("1", "Khotang",           173_207,  72.2,  1591),
    ("1", "Udayapur",          341_274,  75.4,  2063),

    # Province 2 - Madhesh (8 districts)
    ("2", "Saptari",           706_544,  61.5,  1363),
    ("2", "Siraha",            732_399,  58.8,  1188),
    ("2", "Dhanusa",           884_186,  64.3,  1180),
    ("2", "Mahottari",         744_702,  58.1,  1002),
    ("2", "Sarlahi",           813_062,  61.4,  1259),
    ("2", "Rautahat",          777_998,  54.6,  1126),
    ("2", "Bara",              785_755,  66.0,  1190),
    ("2", "Parsa",             681_948,  65.9,  1353),

    # Province 3 - Bagmati (13 districts)
    ("3", "Sindhuli",          338_935,  77.3,  2491),
    ("3", "Ramechhap",         173_931,  76.1,  1546),
    ("3", "Dolakha",           173_236,  78.0,  2191),
    ("3", "Bhaktapur",         433_615,  91.8,   119),
    ("3", "Dhading",           328_162,  78.1,  1926),
    ("3", "Kathmandu",       2_017_532,  92.0,   395),
    ("3", "Kavrepalanchok",    374_391,  83.2,  1396),
    ("3", "Lalitpur",          540_718,  89.9,   385),
    ("3", "Nuwakot",           265_836,  77.9,  1121),
    ("3", "Rasuwa",             46_307,  73.8,  1544),
    ("3", "Sindhupalchok",     279_185,  74.6,  2542),
    ("3", "Chitawan",          721_938,  83.8,  2218),
    ("3", "Makawanpur",        487_636,  79.2,  2426),

    # Province 4 - Gandaki (11 districts)
    ("4", "Gorkha",            236_524,  81.3,  3610),
    ("4", "Lamjung",           156_226,  83.9,  1692),
    ("4", "Tanahun",           300_716,  85.9,  1546),
    ("4", "Syangja",           253_319,  86.6,  1164),
    ("4", "Kaski",             601_868,  90.3,  2017),
    ("4", "Manang",              5_645,  83.3,  2246),
    ("4", "Mustang",            14_596,  76.7,  3573),
    ("4", "Myagdi",            105_170,  82.1,  2297),
    ("4", "Parbat",            136_826,  87.5,   494),
    ("4", "Baglung",           229_205,  83.4,  1784),
    ("4", "Nawalpur",          353_789,  83.5,  1143),

    # Province 5 - Lumbini (12 districts)
    ("5", "Rupandehi",       1_146_635,  81.7,  1360),
    ("5", "Kapilbastu",        710_139,  67.6,  1738),
    ("5", "Palpa",             249_432,  82.7,  1373),
    ("5", "Arghakhanchi",      194_631,  80.4,  1193),
    ("5", "Gulmi",             263_219,  81.8,  1149),
    ("5", "Parasi",            400_240,  73.3,   635),  # Nawalparasi West
    ("5", "Rukum East",         55_159,  68.1,  1216),  # Rukum East (actually Karnali)
    ("5", "Rolpa",             234_877,  71.1,  1879),
    ("5", "Pyuthan",           234_340,  76.1,  1309),
    ("5", "Dang",              674_528,  77.5,  2955),
    ("5", "Banke",             601_982,  73.9,  2337),
    ("5", "Bardiya",           452_900,  73.5,  2025),

    # Province 6 - Karnali (10 districts)
    ("6", "Surkhet",           416_082,  78.1,  2451),
    ("6", "Dailekh",           265_170,  72.6,  1502),
    ("6", "Jajarkot",          194_441,  68.5,  2230),
    ("6", "Western Rukum",     190_179,  69.5,  1213),
    ("6", "Salyan",            254_462,  73.6,  1462),
    ("6", "Mugu",               68_641,  58.7,  3535),
    ("6", "Humla",              55_286,  51.4,  5655),
    ("6", "Jumla",             117_026,  66.1,  2531),
    ("6", "Kalikot",           150_117,  62.5,  1741),
    ("6", "Dolpa",              42_675,  55.4,  7889),

    # Province 7 - Sudurpashchim (9 districts)
    ("7", "Bajura",            139_730,  63.1,  2188),
    ("7", "Bajhang",           189_249,  61.8,  3422),
    ("7", "Darchula",          134_391,  71.6,  2322),
    ("7", "Baitadi",           232_656,  72.7,  1519),
    ("7", "Dadeldhura",        155_336,  75.1,  1538),
    ("7", "Doti",              220_074,  67.8,  2025),
    ("7", "Achham",            262_906,  61.0,  1680),
    ("7", "Kailali",           911_155,  78.8,  3235),
    ("7", "Kanchanpur",        494_116,  76.9,  1610),
]

# Multidimensional Poverty Index 2021 by district (National MPI, NPC/OPHI 2021).
# Values are "proportion of people who are multidimensionally poor", percent.
# Source: Nepal Multidimensional Poverty Index 2021, National Planning Commission,
# https://npc.gov.np/images/category/NMPI_Report_2021_Final.pdf
MPI_BY_DISTRICT = {
    # Province 1
    "Taplejung": 20.7, "Panchthar": 15.9, "Ilam":  8.0, "Jhapa":  7.9,
    "Morang": 11.6, "Sunsari": 13.1, "Dhankuta": 12.5, "Terhathum": 12.1,
    "Sankhuwasabha": 23.9, "Bhojpur": 15.9, "Solukhumbu": 22.2,
    "Okhaldhunga": 16.6, "Khotang": 20.4, "Udayapur": 16.3,
    # Province 2 (highest MPI)
    "Saptari": 29.0, "Siraha": 34.6, "Dhanusa": 29.7, "Mahottari": 38.0,
    "Sarlahi": 34.0, "Rautahat": 41.8, "Bara": 24.1, "Parsa": 23.0,
    # Province 3 (lowest MPI)
    "Sindhuli": 20.5, "Ramechhap": 20.3, "Dolakha": 18.9,
    "Bhaktapur":  2.6, "Dhading": 14.5, "Kathmandu":  2.2,
    "Kavrepalanchok": 10.1, "Lalitpur":  4.6, "Nuwakot": 15.5,
    "Rasuwa": 20.5, "Sindhupalchok": 22.0, "Chitawan":  5.2, "Makawanpur": 15.3,
    # Province 4
    "Gorkha": 12.9, "Lamjung":  8.3, "Tanahun":  7.3, "Syangja":  5.7,
    "Kaski":  4.1, "Manang": 10.6, "Mustang":  3.2, "Myagdi":  9.9,
    "Parbat":  6.0, "Baglung":  7.4, "Nawalpur":  7.7,
    # Province 5
    "Rupandehi":  8.6, "Kapilbastu": 29.0, "Palpa":  8.9, "Arghakhanchi":  8.2,
    "Gulmi":  6.9, "Parasi": 18.9, "Rukum East": 29.3, "Rolpa": 23.8,
    "Pyuthan": 20.3, "Dang": 14.0, "Banke": 20.9, "Bardiya": 25.5,
    # Province 6 (high MPI)
    "Surkhet": 15.8, "Dailekh": 25.3, "Jajarkot": 35.5, "Western Rukum": 24.2,
    "Salyan": 22.6, "Mugu": 46.3, "Humla": 58.7, "Jumla": 38.4,
    "Kalikot": 46.6, "Dolpa": 43.6,
    # Province 7
    "Bajura": 36.3, "Bajhang": 26.3, "Darchula": 20.8, "Baitadi": 20.5,
    "Dadeldhura": 18.1, "Doti": 23.8, "Achham": 33.3,
    "Kailali": 15.3, "Kanchanpur": 14.5,
}

# Electrification rate by province (NDHS 2022 / Nepal Living Standards Survey IV, 2022/23).
# Source: Nepal Demographic and Health Survey 2022, Ministry of Health and Population.
ELECTRIFICATION_BY_PROV = {
    "1": 97.3, "2": 97.1, "3": 99.1, "4": 97.7, "5": 97.5, "6": 85.2, "7": 94.8,
}

# Share of households with piped water on premises (NDHS 2022).
PIPED_WATER_BY_PROV = {
    "1": 52.1, "2": 23.4, "3": 71.8, "4": 63.9, "5": 44.6, "6": 55.0, "7": 52.7,
}

# Mobile phone / internet access share, adults 15+ (NDHS 2022 women table 3.2).
INTERNET_BY_PROV = {
    "1": 42.0, "2": 24.6, "3": 56.1, "4": 50.4, "5": 37.9, "6": 25.3, "7": 34.8,
}

# Religion share by province, percent of population (CBS 2021 census).
HINDU_BY_PROV    = {"1": 82.2, "2": 86.6, "3": 76.3, "4": 85.3, "5": 86.1, "6": 95.7, "7": 93.3}
BUDDHIST_BY_PROV = {"1":  6.2, "2":  0.4, "3": 13.6, "4":  7.0, "5":  2.4, "6":  2.1, "7":  0.9}
MUSLIM_BY_PROV   = {"1":  3.4, "2": 11.6, "3":  0.9, "4":  0.3, "5":  7.4, "6":  0.1, "7":  1.3}
KIRAT_BY_PROV    = {"1":  8.1, "2":  0.1, "3":  0.3, "4":  0.1, "5":  0.1, "6":  0.0, "7":  0.0}

# Main mother tongue (Nepali) share by province (CBS 2021 language table).
NEPALI_SHARE_BY_PROV = {
    "1": 48.9, "2":  8.0, "3": 75.8, "4": 83.4, "5": 46.2, "6": 96.7, "7": 93.0,
}

# Share of women aged 20-24 married by age 18 (NDHS 2022 - child marriage).
CHILD_MARRIAGE_BY_PROV = {
    "1": 30.7, "2": 42.5, "3": 11.9, "4": 15.0, "5": 25.5, "6": 21.9, "7": 28.1,
}

# Share of households receiving remittances from abroad (Nepal Living Standards Survey IV, 2022/23).
REMITTANCE_HH_BY_PROV = {
    "1": 42.0, "2": 29.1, "3": 23.9, "4": 48.1, "5": 39.4, "6": 36.6, "7": 29.0,
}

# Sex ratio (males per 100 females) by province, CBS 2021.
SEX_RATIO_BY_PROV = {
    "1": 94.3, "2": 103.7, "3": 93.2, "4": 83.8, "5": 92.1, "6": 93.0, "7": 92.9,
}

# Dalit share of population by province (CBS 2021 caste/ethnicity table).
DALIT_SHARE_BY_PROV = {
    "1": 7.4, "2": 10.6, "3": 5.1, "4": 7.4, "5": 15.4, "6": 24.9, "7": 18.5,
}

# Newar share by province (urban Kathmandu Valley ethnic group).
NEWAR_SHARE_BY_PROV = {
    "1": 1.2, "2": 0.1, "3": 15.7, "4": 0.8, "5": 0.4, "6": 0.2, "7": 0.3,
}


def districts_by_name() -> dict[str, dict]:
    """district name (lowercased, punctuation stripped) -> record."""
    out = {}
    for prov, name, pop, lit, area in DISTRICTS_RAW:
        key = _key(name)
        out[key] = {
            "province": prov,
            "name": name,
            "pop": pop,
            "literacy": lit,
            "area_km2": area,
            "mpi": MPI_BY_DISTRICT.get(name),
        }
    return out


def _key(s: str) -> str:
    return "".join(c for c in s.lower() if c.isalnum())


def match(name: str, index: dict | None = None) -> dict | None:
    """Fuzzy-match a district name against the CBS table."""
    if index is None:
        index = districts_by_name()
    k = _key(name)
    if k in index:
        return index[k]
    # Try some common alternate spellings
    aliases = {
        "nawalparasieast": "nawalpur", "nawalparasiwest": "parasi",
        "nawalparasirukumwest": "westernrukum", "rukumwest": "westernrukum",
        "rukumw": "westernrukum", "rukume": "rukumeast",
        "chitwan": "chitawan", "sindhuli": "sindhuli", "makwanpur": "makawanpur",
        "kailali": "kailali", "tehrathum": "terhathum",
        "kapilvastu": "kapilbastu",
    }
    if k in aliases:
        return index.get(aliases[k])
    for cand in index:
        if cand.startswith(k[:6]) or k.startswith(cand[:6]):
            return index[cand]
    return None
