"""
Pulls antibiotic import/export trade data from the UN Comtrade legacy API.
No API key required (rate-limited to ~100 calls/hour).

Key insight for Siddharth Global:
  - India's import unit value for an antibiotic HS code = approximate landed cost
    of Chinese bulk API. When this rises, expect your buying price to rise soon.
  - India's export unit value = benchmark for what Indian traders charge globally.
    Rising export unit values = good time to raise your own quotes.
"""
import time
from datetime import datetime
from typing import List

import requests

from config import ANTIBIOTIC_HS_CODES
from .base import BaseFetcher, PriceRecord

_BASE = "https://comtrade.un.org/api/get"
_INDIA  = "356"   # reporter: India
_CHINA  = "156"   # reporter: China
_WORLD  = "0"     # partner: World (all countries)
_IMPORT = "1"
_EXPORT = "2"


def _fetch_trade(reporter: str, flow: str, hs6: str) -> dict | None:
    params = {
        "r":    reporter,
        "p":    _WORLD,
        "rg":   flow,
        "cc":   hs6,
        "px":   "HS",
        "ps":   str(datetime.utcnow().year - 1),   # previous full year
        "fmt":  "json",
        "max":  "5",
        "type": "C",
        "freq": "A",
    }
    try:
        resp = requests.get(_BASE, params=params, timeout=20)
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        print(f"  [un_comtrade] {reporter}/{flow}/{hs6} error: {exc}")
        return None


class UNComtradeFetcher(BaseFetcher):
    """
    Tracks unit values (USD/kg) for antibiotic imports into India from China,
    and India's export unit values — both key price benchmarks for API traders.
    """
    source_name = "un_comtrade"

    def fetch(self) -> List[PriceRecord]:
        records: List[PriceRecord] = []

        for hs6, name in ANTIBIOTIC_HS_CODES.items():
            # India imports (what we pay to buy from China)
            data = _fetch_trade(_INDIA, _IMPORT, hs6)
            if data and data.get("dataset"):
                rec = data["dataset"][0]
                if rec.get("TradeValue") and rec.get("NetWeight") and rec["NetWeight"] > 0:
                    unit_value = rec["TradeValue"] / rec["NetWeight"]  # USD/kg
                    symbol = f"IND_IMPORT_{hs6}"
                    records.append(PriceRecord(
                        source=self.source_name,
                        symbol=symbol,
                        name=f"India Import Price — {name}",
                        price=round(unit_value, 2),
                        unit="USD/kg",
                        recorded_at=f"{rec.get('yr', datetime.utcnow().year)}-01-01",
                    ))
                    print(f"  [{self.source_name}] India import {hs6}: ${unit_value:.2f}/kg")
            time.sleep(1.2)  # respect rate limit

            # India exports (what our market charges globally)
            data = _fetch_trade(_INDIA, _EXPORT, hs6)
            if data and data.get("dataset"):
                rec = data["dataset"][0]
                if rec.get("TradeValue") and rec.get("NetWeight") and rec["NetWeight"] > 0:
                    unit_value = rec["TradeValue"] / rec["NetWeight"]
                    symbol = f"IND_EXPORT_{hs6}"
                    records.append(PriceRecord(
                        source=self.source_name,
                        symbol=symbol,
                        name=f"India Export Price — {name}",
                        price=round(unit_value, 2),
                        unit="USD/kg",
                        recorded_at=f"{rec.get('yr', datetime.utcnow().year)}-01-01",
                    ))
                    print(f"  [{self.source_name}] India export {hs6}: ${unit_value:.2f}/kg")
            time.sleep(1.2)

        return records
