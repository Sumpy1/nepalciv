"""NSO provincial gross value added by industrial division (current prices).

Fiscal year 2024/25 (2081/82 BS preliminary), the NSO Regional National Accounts
Table 1. Upgrades our earlier 2022/23 figures with the freshest release.

Shape returned:
    { "vintage": "...", "year": "2024/25",
      "total_npr_b": <Nepal total, billion NPR>,
      "by_province": { "1": { "total_npr_b": ..., "industries": {name: billion NPR} }, ... },
      "industries": [list of industry labels in NSO order] }
"""

from __future__ import annotations

from ..core.source import Source, SourceInfo
from ..core.xlsx import read_xlsx

URL = ("https://giwmscdnone.gov.np/media/files/RNA_2025_Tablel_1uxkwge.xlsx")
FILE = "RNA_2025_Table1.xlsx"

# NSO Table 1 columns run province 1..7 then Nepal. Province names in header vary
# across releases; we fix the order by column index.
PROVINCE_ORDER = ["1", "2", "3", "4", "5", "6", "7"]


def _to_float(s: str) -> float | None:
    s = (s or "").replace(",", "").strip()
    if not s or s == "-":
        return None
    try:
        return float(s)
    except ValueError:
        return None


class NepalGdpNso(Source):
    info = SourceInfo(
        id="nepal_gdp_nso",
        title="Nepal provincial gross value added (NSO RNA 2024/25)",
        publisher="National Statistics Office, Government of Nepal",
        homepage="https://nsonepal.gov.np/",
        license="© NSO Nepal. Published statistics used with attribution.",
        description=(
            "Provincial Gross Value Added by industrial division at current prices "
            "(Table 1 of NSO's Regional National Accounts 2024/25 preliminary — "
            "2081/82 BS). Covers all 15 ISIC-aligned sector groups."
        ),
        used_for=["Per-province GDP freshness", "Advisor industry charts"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        sheets = read_xlsx(self.raw_dir / FILE)
        rows = next(iter(sheets.values()))

        # Fixed layout (NSO RNA 2024/25 Table 1, values in million Rs.):
        #   col 0: industry letter (A..R)
        #   col 1: industry label
        #   cols 2-8:   Koshi years 2018/19..2024/25
        #   cols 9-15:  Madhesh
        #   cols 16-22: Bagmati
        #   cols 23-29: Gandaki
        #   cols 30-36: Lumbini
        #   cols 37-43: Karnali
        #   cols 44-50: Sudurpashchim
        #   cols 51-57: Nepal total
        # The year we want (2024/25 preliminary) is column 8 within each 7-year block.
        YEAR_OFFSET = 6  # 2024/25 is the 7th of 7 years
        prov_cols = {str(i + 1): 2 + 7 * i + YEAR_OFFSET for i in range(7)}
        nepal_col = 2 + 7 * 7 + YEAR_OFFSET  # 57

        industries: dict[str, dict] = {}
        by_province: dict[str, dict] = {p: {"total_npr_b": 0.0, "industries": {}}
                                         for p in PROVINCE_ORDER}
        total_mln_nepal = 0.0

        # Industry rows carry a code letter (A..R) in col 0 and a label in col 1.
        # Stop at the first row whose col 0 is empty after we've seen the first letter.
        started = False
        for r in rows:
            if len(r) < 2:
                continue
            code = (r[0] or "").strip()
            label = (r[1] or "").strip()
            if not label:
                continue
            if code and len(code) == 1 and code.isalpha():
                started = True
            elif not started:
                continue
            else:
                # Past industry block → check for the total row ("Gross Value Added").
                low = label.lower()
                if "gross value added" in low or "gross domestic product" in low or "nominal gdp" in low:
                    for p, ci in prov_cols.items():
                        v = _to_float(r[ci]) if ci < len(r) else None
                        if v is not None:
                            by_province[p]["total_npr_b"] = round(v / 1000.0, 3)
                    if nepal_col < len(r):
                        v = _to_float(r[nepal_col])
                        if v is not None:
                            total_mln_nepal = v
                    break
                continue
            # Skip the "Industrial Classification" header row.
            if label.lower().startswith("industrial classification"):
                continue
            industries[label] = {}
            for p, ci in prov_cols.items():
                if ci >= len(r):
                    continue
                v = _to_float(r[ci])
                if v is not None:
                    by_province[p]["industries"][label] = round(v / 1000.0, 3)
            if nepal_col < len(r):
                v = _to_float(r[nepal_col])
                if v is not None:
                    industries[label]["nepal"] = round(v / 1000.0, 3)

        if not total_mln_nepal:
            total_mln_nepal = sum(v.get("nepal", 0.0) for v in industries.values()) * 1000.0
        for p in PROVINCE_ORDER:
            if by_province[p]["total_npr_b"] == 0.0:
                by_province[p]["total_npr_b"] = round(
                    sum(by_province[p]["industries"].values()), 3)

        return {
            "vintage": "NSO Nepal Regional National Accounts 2024/25 preliminary (2081/82 BS)",
            "_files": [FILE],
            "year": "2024/25",
            "total_npr_b": round(total_mln_nepal / 1000.0, 3),
            "industries": list(industries.keys()),
            "by_province": by_province,
        }
