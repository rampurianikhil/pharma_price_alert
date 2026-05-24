"""
Commodity price fetcher using Yahoo Finance futures.

Replaced World Bank API (monthly, laggy) with real-time commodity futures
via yfinance — same data traders use, updated every 15 minutes.

Why these matter for Siddharth Global antibiotic API trading:
  CL=F  Crude Oil  → energy & solvent costs for all chemical manufacturing
  NG=F  Nat Gas    → primary energy for fermentation plants (high gas = high API cost)
  CORN=F Corn      → #1 fermentation substrate for Penicillin / Cephalosporin APIs
  ZS=F  Soybeans   → fermentation nutrient media + animal feed (proxy for food-grade inputs)
  SB=F  Sugar #11  → glucose/dextrose fermentation substrate (direct antibiotic input)
"""
from datetime import datetime
from typing import List

import yfinance as yf

from .base import BaseFetcher, PriceRecord

COMMODITY_FUTURES = {
    "CL=F":   ("Crude Oil WTI Futures (USD/bbl) — energy & solvent cost driver",        "USD/bbl"),
    "NG=F":   ("Natural Gas Futures (USD/mmbtu) — fermentation plant energy cost",       "USD/mmbtu"),
    "ZC=F":   ("Corn Futures / CBOT (USD/bushel) — primary antibiotic fermentation substrate", "USD/bushel"),
    "ZS=F":   ("Soybean Futures (USD/bushel) — fermentation nutrient media proxy",       "USD/bushel"),
    "SB=F":   ("Sugar #11 Futures (USD/lb) — glucose/dextrose fermentation input",       "USD/lb"),
}


class WorldBankFetcher(BaseFetcher):
    """
    Kept the same class name so no other file needs to change.
    Now fetches commodity futures from Yahoo Finance instead of World Bank API.
    """
    source_name = "commodities"

    def fetch(self) -> List[PriceRecord]:
        records: List[PriceRecord] = []

        for symbol, (name, unit) in COMMODITY_FUTURES.items():
            try:
                hist = yf.Ticker(symbol).history(period="1d")
                if hist.empty:
                    print(f"  [{self.source_name}] {symbol}: no data")
                    continue
                price = float(hist["Close"].iloc[-1])
                records.append(PriceRecord(
                    source=self.source_name,
                    symbol=symbol,
                    name=name,
                    price=price,
                    unit=unit,
                    recorded_at=datetime.now().isoformat(),
                ))
                print(f"  [{self.source_name}] {symbol:8s} {price:>9.3f} {unit}")
            except Exception as exc:
                print(f"  [{self.source_name}] {symbol} error: {exc}")

        return records
