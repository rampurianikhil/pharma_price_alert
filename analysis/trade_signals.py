"""
Synthesizes all market data into BUY / SELL / HOLD signals for an API trader.

Signal logic for Siddharth Global (antibiotic API trader):

  BUY signal  → Input costs falling OR prices at historical low
                → Stock up raw materials / bulk API now while cheap

  SELL signal → Input costs rising OR supply tightening (FDA shortages up)
                → Raise your quotes, clear slow inventory at better margin

  HOLD        → Mixed or insufficient signals
"""
from dataclasses import dataclass
from typing import List, Dict

import numpy as np
import pandas as pd


@dataclass
class TradeSignal:
    symbol: str
    name: str
    signal: str          # "BUY" | "SELL" | "HOLD"
    confidence: str      # "HIGH" | "MEDIUM" | "LOW"
    reason: str
    current_price: float
    price_pct_30d: float | None


def generate_trade_signals(
    price_histories: Dict[str, pd.DataFrame],
    price_meta: Dict[str, dict],
) -> List[TradeSignal]:
    """
    price_histories: {symbol: df with columns [ds, y]}
    price_meta:      {symbol: {"name": ..., "source": ..., "current": ...}}
    """
    signals: List[TradeSignal] = []

    for symbol, df in price_histories.items():
        if df.empty or len(df) < 5:
            continue

        meta  = price_meta.get(symbol, {})
        name  = meta.get("name", symbol)
        df    = df.sort_values("ds")
        prices = df["y"].values.astype(float)

        current   = prices[-1]
        mean_90d  = float(np.mean(prices))
        std_90d   = float(np.std(prices))

        pct_30d: float | None = None
        if len(prices) >= 30:
            old = prices[-30]
            pct_30d = ((current - old) / old) * 100 if old else None

        pct_7d: float | None = None
        if len(prices) >= 7:
            old7 = prices[-7]
            pct_7d = ((current - old7) / old7) * 100 if old7 else None

        z = (current - mean_90d) / std_90d if std_90d else 0.0

        signal, confidence, reason = _classify(
            symbol, z, pct_7d, pct_30d, current, mean_90d
        )

        signals.append(TradeSignal(
            symbol=symbol,
            name=name,
            signal=signal,
            confidence=confidence,
            reason=reason,
            current_price=current,
            price_pct_30d=pct_30d,
        ))

    return sorted(signals, key=lambda s: ("HOLD", "BUY", "SELL").index(s.signal)
                  if s.signal in ("HOLD", "BUY", "SELL") else 99)


def _classify(
    symbol: str,
    z: float,
    pct_7d: float | None,
    pct_30d: float | None,
    current: float,
    mean_90d: float,
) -> tuple[str, str, str]:
    """Return (signal, confidence, reason)."""

    # ── Input cost signals: corn, sugar, gas, oil ──
    is_input = any(k in symbol for k in ("PMAIZ", "PSUGAR", "PNGAS", "POILWTI", "PCOAL"))
    # ── Supply signal ──
    is_shortage = "FDA_SHORTAGE" in symbol
    # ── India import price ──
    is_import = "IND_IMPORT" in symbol
    # ── India export price ──
    is_export = "IND_EXPORT" in symbol

    if is_input:
        if z < -1.0:
            return "BUY", "HIGH", (
                f"Input cost ({symbol}) is {abs(z):.1f}σ BELOW its 90-day mean. "
                "Low raw-material costs → good window to procure bulk API cheaply."
            )
        if z > 1.5:
            return "SELL", "HIGH", (
                f"Input cost ({symbol}) is {z:.1f}σ ABOVE its 90-day mean. "
                "Rising feedstock costs will push API prices higher — raise your quotes now."
            )
        return "HOLD", "LOW", f"Input cost ({symbol}) is within normal range (z={z:.1f})."

    if is_shortage:
        if z > 1.2:
            return "SELL", "MEDIUM", (
                f"Active FDA drug shortages elevated ({z:.1f}σ above mean). "
                "Supply tightening globally — buyers will pay premium prices."
            )
        if z < -1.0:
            return "BUY", "MEDIUM", (
                f"FDA shortage count falling ({z:.1f}σ below mean). "
                "Supply normalising — good time to replenish stock before next cycle."
            )
        return "HOLD", "LOW", "Drug shortage signal is neutral."

    if is_import:
        if z < -1.0:
            return "BUY", "HIGH", (
                f"India import unit value for this antibiotic is {abs(z):.1f}σ below its mean. "
                "Cheap Chinese API available — procure now to lock in margin."
            )
        if z > 1.3:
            return "SELL", "HIGH", (
                f"India import unit value is {z:.1f}σ above mean — China prices rising. "
                "Your landed cost will increase; raise client quotes immediately."
            )
        return "HOLD", "LOW", "Import prices within normal range."

    if is_export:
        if z > 1.2:
            return "SELL", "MEDIUM", (
                f"India's export price for this antibiotic is {z:.1f}σ above its mean. "
                "Market is paying more — you can raise your offer prices."
            )
        return "HOLD", "LOW", "Export prices within normal range."

    # ── Stock / ETF proxy ──
    if pct_7d is not None and pct_7d > 5:
        return "SELL", "MEDIUM", (
            f"{symbol} stock up {pct_7d:+.1f}% in 7 days. "
            "Upstream producers gaining — likely cost-push ahead."
        )
    if pct_7d is not None and pct_7d < -5:
        return "BUY", "LOW", (
            f"{symbol} stock down {pct_7d:+.1f}% in 7 days. "
            "Upstream under pressure — input costs may ease."
        )

    return "HOLD", "LOW", "No strong directional signal detected."
