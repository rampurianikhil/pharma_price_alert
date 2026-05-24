"""
China-specific market signals for antibiotic API import decisions.

Why this matters for Siddharth Global:
  - ~70% of global antibiotic API supply comes from China
  - CNY/USD rate directly changes your USD cost
  - INR/USD rate changes your ₹ cost of holding USD payables
  - Corn + coal prices in China lead API prices by ~4–8 weeks
    (fermentation plants use corn starch as substrate and coal for energy)
  - Chinese pharma company stocks often lead bulk API price moves
"""
from datetime import datetime
from typing import List

import yfinance as yf

from .base import BaseFetcher, PriceRecord

# ─── Forex ────────────────────────────────────────────────────────────────────
CHINA_FOREX = {
    "USDCNY=X": "USD/CNY Exchange Rate — higher = Yuan weaker = cheaper Chinese APIs in USD",
    "USDINR=X": "USD/INR Exchange Rate — lower = Rupee stronger = lower ₹ import cost",
}

# ─── Chinese pharma/fermentation stocks ───────────────────────────────────────
CHINA_PHARMA_STOCKS = {
    "CSPCY":   "CSPC Pharmaceutical Group — major antibiotic API producer (China)",
    "HPGLY":   "Humanwell Healthcare — antibiotic API & formulations (China)",
    "HPGLY":   "Humanwell Healthcare — Chinese antibiotic API & formulations",
}

# ─── Fermentation input cost futures (corn = main substrate for beta-lactams) ─
FERMENTATION_INPUTS = {
    "ZC=F":   "Corn Futures / CBOT (USD/bushel) — primary fermentation substrate for Penicillin/Cephalosporin APIs",
    "KC=F":   "Coffee-C Futures (grain basket proxy for fermentation input costs)",
}

# ─── Energy cost proxy for Chinese factories ──────────────────────────────────
CHINA_ENERGY = {
    "PCOALAUUSD": "Coal Price (World Bank) — Chinese fermentation electricity cost proxy",
}

ALL_CHINA_TICKERS = {**CHINA_FOREX, **CHINA_PHARMA_STOCKS, **FERMENTATION_INPUTS}


class ChinaSignalFetcher(BaseFetcher):
    source_name = "china_signals"

    def fetch(self) -> List[PriceRecord]:
        records: List[PriceRecord] = []

        for symbol, name in ALL_CHINA_TICKERS.items():
            try:
                hist = yf.Ticker(symbol).history(period="1d")
                if hist.empty:
                    print(f"  [{self.source_name}] {symbol}: no data")
                    continue
                price = float(hist["Close"].iloc[-1])
                unit  = "rate" if "=X" in symbol else ("USD/bushel" if "=F" in symbol else "USD/share")
                records.append(PriceRecord(
                    source=self.source_name,
                    symbol=symbol,
                    name=name,
                    price=price,
                    unit=unit,
                    recorded_at=datetime.utcnow().isoformat(),
                ))
                print(f"  [{self.source_name}] {symbol}: {price:.4f}")
            except Exception as exc:
                print(f"  [{self.source_name}] {symbol} error: {exc}")

        return records
