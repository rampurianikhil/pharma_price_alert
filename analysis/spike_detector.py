"""
Detects price spikes using a z-score against rolling history.
A z-score >= threshold (default 1.5) triggers an alert, meaning the current
price is at least 1.5 standard deviations above the historical mean.
"""
from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import config


@dataclass
class SpikeAlert:
    symbol: str
    name: str
    source: str
    current_price: float
    mean_price: float
    z_score: float
    pct_change_7d: Optional[float]
    pct_change_30d: Optional[float]
    severity: str       # "warning" | "critical"
    message: str


def detect_spikes(
    df: pd.DataFrame,
    symbol: str,
    name: str,
    source: str,
) -> Optional[SpikeAlert]:
    """Return a SpikeAlert if an upward spike is detected, otherwise None."""
    if df.empty or len(df) < 5:
        return None

    df = df.sort_values("ds")
    prices = df["y"].values

    # Compute stats on everything except the last (current) point
    history = prices[:-1]
    current = prices[-1]
    mean = float(np.mean(history))
    std  = float(np.std(history))

    if std == 0:
        return None

    z = (current - mean) / std

    # Only fire on upward spikes
    if z < config.SPIKE_Z_SCORE_THRESHOLD:
        return None

    pct_7d  = _pct_change(prices, -7)
    pct_30d = _pct_change(prices, -30)

    severity = "critical" if z >= config.SPIKE_Z_SCORE_THRESHOLD * 1.5 else "warning"

    parts = [
        f"{name} ({symbol}) — {severity.upper()} price signal detected.",
        f"Current: {current:.2f} | 90-day mean: {mean:.2f} | Z-score: {z:.2f}",
    ]
    if pct_7d is not None:
        parts.append(f"7-day change: {pct_7d:+.1f}%")
    if pct_30d is not None:
        parts.append(f"30-day change: {pct_30d:+.1f}%")

    return SpikeAlert(
        symbol=symbol,
        name=name,
        source=source,
        current_price=current,
        mean_price=mean,
        z_score=z,
        pct_change_7d=pct_7d,
        pct_change_30d=pct_30d,
        severity=severity,
        message=" | ".join(parts),
    )


def _pct_change(prices: np.ndarray, lookback: int) -> Optional[float]:
    if len(prices) >= abs(lookback):
        old = prices[lookback]
        if old != 0:
            return ((prices[-1] - old) / old) * 100
    return None
