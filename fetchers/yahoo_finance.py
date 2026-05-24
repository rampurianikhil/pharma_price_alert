"""
Fetches closing prices for pharma/chemical stocks and sector ETFs via yfinance.
Stock prices of upstream chemical producers are a leading indicator — they
often move weeks before raw-material prices do.
"""
from datetime import datetime
from typing import List

import yfinance as yf

from config import CHEMICAL_STOCKS, CHEMICAL_ETFS
from .base import BaseFetcher, PriceRecord


class YahooFinanceFetcher(BaseFetcher):
    source_name = "yahoo_finance"

    def fetch(self) -> List[PriceRecord]:
        records: List[PriceRecord] = []
        symbols = {**CHEMICAL_STOCKS, **CHEMICAL_ETFS}

        for symbol, name in symbols.items():
            try:
                hist = yf.Ticker(symbol).history(period="1d")
                if hist.empty:
                    print(f"  [{self.source_name}] {symbol}: no data returned")
                    continue
                price = float(hist["Close"].iloc[-1])
                records.append(
                    PriceRecord(
                        source=self.source_name,
                        symbol=symbol,
                        name=name,
                        price=price,
                        unit="USD/share",
                        recorded_at=datetime.utcnow().isoformat(),
                    )
                )
                print(f"  [{self.source_name}] {symbol}: ${price:.2f}")
            except Exception as exc:
                print(f"  [{self.source_name}] {symbol} error: {exc}")

        return records
