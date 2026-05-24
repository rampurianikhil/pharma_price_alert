"""
NSE intraday data for Indian pharma stocks.

Tracks two groups:
  API PRODUCERS  — your competitors and the price benchmark for Indian API market
  FORMULATORS    — companies buying antibiotics to make medicines (your customers)

Intraday data refreshes every 15 min during market hours (9:15–15:30 IST).
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional

import numpy as np
import yfinance as yf

from .base import BaseFetcher, PriceRecord

# ─── Indian API Producers (price benchmark + competitor watch) ────────────────
API_PRODUCERS = {
    "AUROPHARMA.NS": "Aurobindo Pharma — largest Indian antibiotic API exporter",
    "GRANULES.NS":   "Granules India — Amoxicillin / Metronidazole API focus",
    "LASA.NS":       "Lasa Supergenerics — antibiotic API specialist",
    "SOLARA.NS":     "Solara Active Pharma — API focused (ibuprofen, ranitidine)",
    "SEQUENT.NS":    "SeQuent Scientific — veterinary antibiotic APIs",
    "WOCKPHARMA.NS": "Wockhardt — antibiotic manufacturer",
}

# ─── Pharma Formulators (demand signal — they buy your APIs) ──────────────────
FORMULATORS = {
    "ALKEM.NS":      "Alkem Laboratories — #1 antibiotic brand (Clavam, Taxim)",
    "CIPLA.NS":      "Cipla — major antibiotic formulator",
    "MANKIND.NS":    "Mankind Pharma — Amoxicillin formulator, rapid growth",
    "GLENMARK.NS":   "Glenmark Pharma — antibiotic + antifungal formulator",
    "TORNTPHARM.NS": "Torrent Pharma — antibiotic formulator",
    "LUPIN.NS":      "Lupin — cephalosporin formulator",
    "SUNPHARMA.NS":  "Sun Pharma — broad antibiotic portfolio",
    "DRREDDY.NS":    "Dr. Reddy's — API + formulation",
}

ALL_NSE = {**API_PRODUCERS, **FORMULATORS}


@dataclass
class IntradaySnapshot:
    symbol: str
    name: str
    group: str                  # "API_PRODUCER" | "FORMULATOR"
    current_price: float
    open_price: float
    prev_close: float
    day_high: float
    day_low: float
    volume: int
    avg_volume_20d: int
    pct_from_open: float        # % change from open
    pct_from_prev_close: float  # % change from yesterday
    intraday_range_pct: float   # (high-low)/open × 100
    volume_ratio: float         # volume / avg_volume_20d
    week52_high: float
    week52_low: float
    pct_from_52w_high: float
    pct_from_52w_low: float
    timestamp: str


def fetch_intraday_snapshots() -> List[IntradaySnapshot]:
    snapshots: List[IntradaySnapshot] = []

    for symbol, name in ALL_NSE.items():
        try:
            ticker = yf.Ticker(symbol)
            info   = ticker.info

            # Today's intraday bar (1-day, 15m resolution)
            intra  = ticker.history(period="1d", interval="15m")
            # 20-day daily bars for avg volume
            daily  = ticker.history(period="25d", interval="1d")

            if intra.empty or daily.empty:
                print(f"  [india_market] {symbol}: no intraday data")
                continue

            cur   = float(intra["Close"].iloc[-1])
            open_ = float(intra["Open"].iloc[0])
            high  = float(intra["High"].max())
            low   = float(intra["Low"].min())
            vol   = int(intra["Volume"].sum())

            prev_close = float(daily["Close"].iloc[-2]) if len(daily) >= 2 else open_
            avg_vol    = int(daily["Volume"].iloc[:-1].mean()) if len(daily) > 1 else 1

            w52h = float(info.get("fiftyTwoWeekHigh", high))
            w52l = float(info.get("fiftyTwoWeekLow",  low))

            group = "API_PRODUCER" if symbol in API_PRODUCERS else "FORMULATOR"

            snap = IntradaySnapshot(
                symbol=symbol,
                name=name,
                group=group,
                current_price=cur,
                open_price=open_,
                prev_close=prev_close,
                day_high=high,
                day_low=low,
                volume=vol,
                avg_volume_20d=avg_vol,
                pct_from_open=((cur - open_) / open_) * 100 if open_ else 0,
                pct_from_prev_close=((cur - prev_close) / prev_close) * 100 if prev_close else 0,
                intraday_range_pct=((high - low) / open_) * 100 if open_ else 0,
                volume_ratio=(vol / avg_vol) if avg_vol else 1,
                week52_high=w52h,
                week52_low=w52l,
                pct_from_52w_high=((cur - w52h) / w52h) * 100 if w52h else 0,
                pct_from_52w_low=((cur - w52l) / w52l) * 100 if w52l else 0,
                timestamp=datetime.now().strftime("%H:%M IST"),
            )
            snapshots.append(snap)
            print(f"  [india_market] {symbol:18s} ₹{cur:>8.2f}  "
                  f"{snap.pct_from_prev_close:+.1f}%  vol×{snap.volume_ratio:.1f}")

        except Exception as exc:
            print(f"  [india_market] {symbol} error: {exc}")

    return snapshots


class IndiaMarketFetcher(BaseFetcher):
    """Wraps intraday snapshots into PriceRecords for DB storage."""
    source_name = "india_nse"

    def fetch(self) -> List[PriceRecord]:
        snaps   = fetch_intraday_snapshots()
        records = []
        for s in snaps:
            records.append(PriceRecord(
                source=self.source_name,
                symbol=s.symbol,
                name=s.name,
                price=s.current_price,
                unit="INR/share",
                recorded_at=datetime.now().isoformat(),
            ))
        # Store snapshots on the fetcher for the caller to use
        self._last_snapshots = snaps
        return records

    @property
    def last_snapshots(self) -> List[IntradaySnapshot]:
        return getattr(self, "_last_snapshots", [])
