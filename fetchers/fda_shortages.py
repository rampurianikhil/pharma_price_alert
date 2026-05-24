"""
Pulls active drug shortage counts from the FDA openFDA API (free, no key needed).
A rising shortage count is a leading indicator of supply tightening and
price pressure for active pharmaceutical ingredients (APIs) and excipients.
"""
from datetime import datetime
from typing import List

import requests

from .base import BaseFetcher, PriceRecord

_FDA_URL = "https://api.fda.gov/drug/shortages.json?limit=1"


class FDAShortagesFetcher(BaseFetcher):
    source_name = "fda_shortages"

    def fetch(self) -> List[PriceRecord]:
        resp = requests.get(_FDA_URL, timeout=15)
        resp.raise_for_status()
        data = resp.json()

        total = float(data.get("meta", {}).get("results", {}).get("total", 0))

        print(f"  [{self.source_name}] Active drug shortages: {int(total)}")

        return [
            PriceRecord(
                source=self.source_name,
                symbol="FDA_SHORTAGE_COUNT",
                name="Active FDA Drug Shortages (supply pressure signal)",
                price=total,
                unit="count",
                recorded_at=datetime.utcnow().isoformat(),
            )
        ]
