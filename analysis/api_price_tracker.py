"""
Dedicated price fluctuation tracker for Siddharth Global's two core APIs:
  - Azithromycin   (3 China suppliers)
  - Clarithromycin (1 China supplier — Zhejiang Better)

Uses proxy signals since real-time bulk API prices are not publicly available:
  1. Erythromycin-class futures proxy  → HS 294150 trade unit values
  2. Fermentation input costs          → Corn + Sugar futures (ZC=F, SB=F)
  3. Indian formulator demand          → Alkem, Cipla, Mankind stock momentum
     (when formulator stocks rally, they're selling more → buying more API)
  4. China export signals              → CSPCY, HPGLY stock momentum
  5. Global antibiotic shortage count  → FDA_SHORTAGE_COUNT

Price direction: UP / DOWN / STABLE
Confidence: HIGH / MEDIUM / LOW
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional
import numpy as np
import pandas as pd


@dataclass
class APIPriceOutlook:
    api_name: str
    direction: str          # "RISING" | "FALLING" | "STABLE"
    confidence: str         # "HIGH" | "MEDIUM" | "LOW"
    est_change_pct: float   # estimated % move over next 2-4 weeks
    signals_up: List[str]   = field(default_factory=list)
    signals_down: List[str] = field(default_factory=list)
    action: str             = ""
    suppliers: List[str]    = field(default_factory=list)


# Proxy symbols that correlate with each API price
_PROXIES = {
    "Azithromycin": {
        "input_costs":   ["ZC=F", "SB=F", "NG=F"],     # fermentation inputs
        "demand_stocks": ["ALKEM.NS", "CIPLA.NS", "MANKIND.NS"],  # buyers
        "supply_stocks": ["CSPCY", "HPGLY"],             # China producers
        "shortage":      ["FDA_SHORTAGE_COUNT"],
    },
    "Clarithromycin": {
        "input_costs":   ["ZC=F", "SB=F", "NG=F"],
        "demand_stocks": ["ALKEM.NS", "CIPLA.NS", "SUNPHARMA.NS"],
        "supply_stocks": ["CSPCY"],                      # single supplier proxy
        "shortage":      ["FDA_SHORTAGE_COUNT"],
    },
}

_SUPPLIER_MAP = {
    "Azithromycin":   ["Jiangsu Weiqida", "Zhejiang Guobang", "Hebei Dongfeng"],
    "Clarithromycin": ["Zhejiang Better Pharmaceuticals"],
}


def generate_api_outlooks(
    price_histories: Dict[str, pd.DataFrame],
) -> List[APIPriceOutlook]:
    outlooks = []
    for api_name, proxies in _PROXIES.items():
        outlook = _analyse_api(api_name, proxies, price_histories)
        outlooks.append(outlook)
    return outlooks


def _analyse_api(
    api_name: str,
    proxies: dict,
    histories: Dict[str, pd.DataFrame],
) -> APIPriceOutlook:
    score = 0       # positive = price rising, negative = falling
    signals_up:   List[str] = []
    signals_down: List[str] = []

    # ── Input cost proxies ──────────────────────────────────────────
    for sym in proxies["input_costs"]:
        df = histories.get(sym)
        if df is None or len(df) < 5:
            continue
        vals = df["y"].values.astype(float)
        mean, std = np.mean(vals[:-1]), np.std(vals[:-1])
        z = (vals[-1] - mean) / std if std else 0
        pct = ((vals[-1] - mean) / mean) * 100 if mean else 0

        if z > 0.8:
            score += 2
            signals_up.append(
                f"{sym} input cost +{pct:.1f}% above mean → Chinese factory costs rising → API price will follow"
            )
        elif z < -0.8:
            score -= 2
            signals_down.append(
                f"{sym} input cost {pct:.1f}% below mean → factory costs easing → negotiate lower price"
            )

    # ── Demand proxy (formulator stocks) ───────────────────────────
    demand_up = 0
    for sym in proxies["demand_stocks"]:
        df = histories.get(sym)
        if df is None or len(df) < 7:
            continue
        vals = df["y"].values.astype(float)
        pct_7d = ((vals[-1] - vals[-7]) / vals[-7]) * 100 if vals[-7] else 0
        if pct_7d > 3:
            demand_up += 1
            score += 1

    if demand_up >= 2:
        signals_up.append(
            f"{demand_up} Indian formulator stocks rising this week → "
            "they are selling more drugs → will need more {api_name} API soon"
        )
    elif demand_up == 0 and len(proxies["demand_stocks"]) >= 2:
        score -= 1
        signals_down.append("Formulator stocks flat/down → retail demand not pulling through yet")

    # ── Supply proxy (China producer stocks) ───────────────────────
    for sym in proxies["supply_stocks"]:
        df = histories.get(sym)
        if df is None or len(df) < 7:
            continue
        vals = df["y"].values.astype(float)
        pct_7d = ((vals[-1] - vals[-7]) / vals[-7]) * 100 if vals[-7] else 0
        if pct_7d > 4:
            score += 2
            signals_up.append(
                f"{sym} (China producer) up {pct_7d:+.1f}% this week → "
                "market expects API prices or volumes to increase"
            )
        elif pct_7d < -4:
            score -= 1
            signals_down.append(
                f"{sym} (China producer) down {pct_7d:+.1f}% → "
                "producer under pressure, may offer discounts"
            )

    # ── FDA shortage signal ─────────────────────────────────────────
    df = histories.get("FDA_SHORTAGE_COUNT")
    if df is not None and len(df) >= 3:
        vals = df["y"].values.astype(float)
        mean, std = np.mean(vals[:-1]), np.std(vals[:-1])
        z = (vals[-1] - mean) / std if std else 0
        if z > 1.0:
            score += 2
            signals_up.append(
                f"FDA drug shortage count elevated (z={z:.1f}) → "
                "global supply tightening → {api_name} prices likely to rise"
            )

    # ── Classify ────────────────────────────────────────────────────
    if score >= 4:
        direction, confidence = "RISING",  "HIGH"
    elif score >= 2:
        direction, confidence = "RISING",  "MEDIUM"
    elif score <= -3:
        direction, confidence = "FALLING", "MEDIUM"
    elif score <= -5:
        direction, confidence = "FALLING", "HIGH"
    else:
        direction, confidence = "STABLE",  "LOW"

    est_pct = min(abs(score) * 2.5, 15.0)   # rough estimate: 2.5% per signal unit, cap 15%
    if direction == "FALLING":
        est_pct = -est_pct

    # ── Action ──────────────────────────────────────────────────────
    if direction == "RISING" and confidence in ("HIGH", "MEDIUM"):
        action = (
            f"LOCK IN PRICES NOW — {api_name} expected to rise ~{est_pct:.0f}% "
            "in the next 2–4 weeks. Contact your suppliers for firm quotes today."
        )
    elif direction == "FALLING" and confidence == "MEDIUM":
        action = (
            f"WAIT — {api_name} prices may soften by ~{abs(est_pct):.0f}%. "
            "Delay large orders; request best-price quote before committing."
        )
    else:
        action = (
            f"{api_name} price is STABLE. Normal procurement — "
            "maintain supplier relationships and standard order cycles."
        )

    return APIPriceOutlook(
        api_name=api_name,
        direction=direction,
        confidence=confidence,
        est_change_pct=est_pct,
        signals_up=signals_up,
        signals_down=signals_down,
        action=action,
        suppliers=_SUPPLIER_MAP.get(api_name, []),
    )
