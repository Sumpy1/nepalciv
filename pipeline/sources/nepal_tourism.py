"""Nepal Tourism Statistics 2025 (Ministry of Culture, Tourism and Civil Aviation).

Annual arrivals, trekking permits by area, climbing royalties and headline receipts.
We pull the headline totals: tourist arrivals by month and by nationality.
"""

from __future__ import annotations

from ..core.source import Source, SourceInfo
from ..core.xlsx import read_xlsx

URL = "https://giwmscdnone.gov.np/media/files/Nepal%20Tourism%20Statistics%202025_mkmdltz.xlsx"
FILE = "Nepal_Tourism_Statistics_2025.xlsx"


def _to_int(s: str) -> int | None:
    s = (s or "").replace(",", "").strip()
    if not s:
        return None
    try:
        return int(float(s))
    except ValueError:
        return None


class NepalTourism(Source):
    info = SourceInfo(
        id="nepal_tourism",
        title="Nepal Tourism Statistics 2025 (MoCTCA)",
        publisher="Ministry of Culture, Tourism and Civil Aviation, Government of Nepal",
        homepage="https://www.tourism.gov.np/",
        license="© MoCTCA. Published statistics used with attribution.",
        description=(
            "Nepal's official tourism bulletin for calendar year 2025: monthly arrivals, "
            "arrivals by source country, and headline receipts."
        ),
        used_for=["Tourism badge in the Prosperity advisor"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        sheets = read_xlsx(self.raw_dir / FILE)

        # Scan every sheet for an "arrivals by nationality" and a "by month" table.
        by_country: dict[str, int] = {}
        by_month: dict[str, int] = {}
        total_arrivals = 0

        for name, rows in sheets.items():
            low_name = name.lower()
            if "nation" in low_name or "country" in low_name:
                for r in rows:
                    if len(r) < 2:
                        continue
                    country = (r[0] or "").strip()
                    val = _to_int(r[1])
                    if country and val and len(country) > 2 and not country[0].isdigit():
                        by_country[country] = val
            if "month" in low_name:
                for r in rows:
                    if len(r) < 2:
                        continue
                    month = (r[0] or "").strip()
                    val = _to_int(r[1])
                    if month and val:
                        by_month[month] = val
            # Headline total: look for a 'Total' row anywhere.
            for r in rows:
                for i in range(len(r) - 1):
                    if (r[i] or "").strip().lower() in ("total", "grand total"):
                        v = _to_int(r[i + 1])
                        if v and v > total_arrivals:
                            total_arrivals = v

        return {
            "vintage": "MoCTCA Nepal Tourism Statistics 2025",
            "_files": [FILE],
            "year": 2025,
            "total_arrivals": total_arrivals or sum(by_month.values()) or sum(by_country.values()),
            "by_country_sample": dict(sorted(by_country.items(),
                                              key=lambda kv: -kv[1])[:25]),
            "by_month": by_month,
        }
