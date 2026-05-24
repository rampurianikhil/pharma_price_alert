"""
China Procurement Advisor for Siddharth Global.

Generates one of three recommendations each day:
  IMPORT NOW  — conditions are favourable; place your PO today
  HOLD        — mixed signals; wait 1–2 weeks and reassess
  WAIT        — unfavourable; hold off, prices/rates likely to improve

Scoring system (0–100):
  50 = neutral baseline
  Each factor adds or subtracts points.
  ≥ 70 → IMPORT NOW (URGENT)
  55–69 → IMPORT NOW (NORMAL)
  40–54 → HOLD
  < 40  → WAIT

Lead time assumption: 6 weeks sea freight China→Mumbai + customs.
Holiday deadlines account for this buffer automatically.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

# ─── Chinese holiday windows ──────────────────────────────────────────────────
# (month, day of holiday start, name, weeks_before_deadline_including_freight)
# Rule: order deadline = holiday_start − (holiday_buffer_weeks + 6 freight weeks)
_HOLIDAYS = [
    (1, 20, 2, 28, "Chinese New Year",           8),   # 8 wks before = mid-Nov order
    (9, 28, 10, 10, "Golden Week / National Day", 4),
    (4,  3,  4,  7, "Qingming Festival",          2),
    (4, 29,  5,  6, "Labour Day Holiday",         2),
    (6,  2,  6,  5, "Dragon Boat Festival",       1),
]

FREIGHT_WEEKS = 6   # China → Mumbai sea freight + customs clearance


@dataclass
class ChinaProcurementSignal:
    recommendation: str          # "IMPORT NOW" | "HOLD" | "WAIT"
    urgency: str                 # "URGENT" | "NORMAL" | "LOW"
    score: int                   # 0–100
    reasons_for: List[str]       = field(default_factory=list)
    reasons_against: List[str]   = field(default_factory=list)
    upcoming_holiday: Optional[str] = None
    holiday_deadline: Optional[str] = None
    currency_note: str           = ""
    summary: str                 = ""


def generate_china_signal(
    price_histories: Dict[str, pd.DataFrame],
) -> ChinaProcurementSignal:
    """
    price_histories: {symbol: DataFrame with columns [ds, y]}, covering ≥5 rows.
    """
    reasons_for:     List[str] = []
    reasons_against: List[str] = []
    score = 50

    # ── 1. USD/CNY: weak Yuan is good for Siddharth (cheaper Chinese APIs) ────
    cny_note = ""
    cny_df = price_histories.get("USDCNY=X")
    if cny_df is not None and len(cny_df) >= 5:
        vals    = cny_df["y"].values.astype(float)
        current = vals[-1]
        mean    = np.mean(vals[:-1])
        std     = np.std(vals[:-1])
        z       = (current - mean) / std if std else 0.0
        pct     = ((current - mean) / mean) * 100

        if z > 0.6:
            score += 12
            cny_note = f"USD/CNY: {current:.3f} (+{pct:.1f}% vs mean) — Yuan WEAK"
            reasons_for.append(
                f"Yuan is {pct:.1f}% weaker than its {len(vals)}-day mean "
                f"(rate: {current:.3f}). Every USD you spend buys more CNY → "
                "your unit cost per kg of Chinese API is lower."
            )
        elif z < -0.6:
            score -= 10
            cny_note = f"USD/CNY: {current:.3f} ({pct:+.1f}% vs mean) — Yuan STRONG"
            reasons_against.append(
                f"Yuan is strengthening (USD/CNY: {current:.3f}, {pct:.1f}% below mean). "
                "Chinese API costs in USD are higher than usual. "
                "If non-urgent, consider waiting for CNY to weaken."
            )
        else:
            cny_note = f"USD/CNY: {current:.3f} — neutral range"

    # ── 2. USD/INR: strong Rupee lowers your ₹ import cost ──────────────────
    inr_df = price_histories.get("USDINR=X")
    if inr_df is not None and len(inr_df) >= 5:
        vals    = inr_df["y"].values.astype(float)
        current = vals[-1]
        mean    = np.mean(vals[:-1])
        std     = np.std(vals[:-1])
        z       = (current - mean) / std if std else 0.0

        if z < -0.6:
            score += 10
            pct = ((mean - current) / mean) * 100
            reasons_for.append(
                f"Rupee is STRONGER than average (USD/INR: {current:.2f}, "
                f"₹{mean - current:.2f} better than mean). "
                "Your ₹ cost per kg of imported API is lower than usual."
            )
        elif z > 0.8:
            score -= 8
            pct = ((current - mean) / mean) * 100
            reasons_against.append(
                f"Rupee is WEAKENING (USD/INR: {current:.2f}, {pct:.1f}% above mean). "
                "Your ₹ landed cost is rising — factor this into your pricing."
            )

    # ── 3. Corn futures: key fermentation input, leads API price ~6 weeks ────
    corn_df = price_histories.get("ZC=F") if "ZC=F" in price_histories else price_histories.get("CORN=F")
    if corn_df is not None and len(corn_df) >= 5:
        vals    = corn_df["y"].values.astype(float)
        current = vals[-1]
        mean    = np.mean(vals[:-1])
        std     = np.std(vals[:-1])
        z       = (current - mean) / std if std else 0.0

        if z > 1.0:
            # Corn expensive → Chinese factories' costs rising → API prices will rise soon
            score += 14
            reasons_for.append(
                f"Corn price {z:.1f}σ ABOVE mean ({current:.0f} USD/bushel). "
                "This is the primary substrate for Penicillin/Cephalosporin fermentation. "
                "Chinese factory costs are rising — API prices will follow in 4–8 weeks. "
                "LOCK IN current quotes from your Chinese supplier NOW before revision."
            )
        elif z < -0.8:
            score -= 6
            reasons_against.append(
                f"Corn price {abs(z):.1f}σ BELOW mean — fermentation input costs in China are low. "
                "Chinese factory gate prices may soften further in 4–8 weeks. "
                "Non-urgent orders can wait for better API prices."
            )
            reasons_for.append(
                "Note: even with low corn, current API prices are already negotiable. "
                "If you need stock within 8 weeks, buying at today's levels is still fine."
            )

    # ── 4. FDA shortage count: rising = global supply tightening ─────────────
    fda_df = price_histories.get("FDA_SHORTAGE_COUNT")
    if fda_df is not None and len(fda_df) >= 3:
        vals    = fda_df["y"].values.astype(float)
        current = vals[-1]
        mean    = np.mean(vals[:-1])
        std     = np.std(vals[:-1])
        z       = (current - mean) / std if std else 0.0

        if z > 1.0:
            score += 15
            reasons_for.append(
                f"Active FDA drug shortages: {int(current)} (z={z:.1f}, above mean). "
                "Global antibiotic supply is tightening. Chinese exporters will "
                "prioritise long-term buyers. Secure your allocation now."
            )
        elif z > 0.4:
            score += 6
            reasons_for.append(
                f"FDA shortage count slightly elevated ({int(current)} vs mean {mean:.0f}). "
                "Watch this — if it rises further, supply will tighten quickly."
            )

    # ── 5. Indian pharma stock trend (Aurobindo, Granules) ───────────────────
    for sym in ("AUROPHARMA.NS", "GRANULES.NS"):
        df = price_histories.get(sym)
        if df is not None and len(df) >= 7:
            vals = df["y"].values.astype(float)
            pct_7d = ((vals[-1] - vals[-7]) / vals[-7]) * 100 if vals[-7] != 0 else 0
            if pct_7d > 5:
                score += 5
                reasons_for.append(
                    f"{sym} up {pct_7d:+.1f}% in 7 days — Indian API producers gaining, "
                    "suggesting upstream demand is strong."
                )
            elif pct_7d < -5:
                score -= 4
                reasons_against.append(
                    f"{sym} down {pct_7d:+.1f}% in 7 days — broad API sector weak."
                )

    # ── 6. Chinese holiday calendar ──────────────────────────────────────────
    upcoming_holiday = None
    holiday_deadline = None
    today = date.today()

    for m1, d1, m2, d2, hol_name, buffer_weeks in _HOLIDAYS:
        for yr in (today.year, today.year + 1):
            try:
                hol_start = date(yr, m1, d1)
            except ValueError:
                continue
            if hol_start < today:
                continue

            order_by = hol_start - timedelta(weeks=buffer_weeks + FREIGHT_WEEKS)
            days_left = (order_by - today).days

            if -7 <= days_left <= 90:  # window: already past deadline to 90 days ahead
                upcoming_holiday = hol_name
                holiday_deadline = order_by.strftime("%d %b %Y")

                if days_left <= 0:
                    score += 20
                    reasons_for.append(
                        f"CRITICAL: {hol_name} order deadline was {holiday_deadline} "
                        f"({abs(days_left)} day(s) ago). Factories are at reduced capacity. "
                        "Emergency procurement needed — expect 10–20% premium on rush orders."
                    )
                elif days_left <= 14:
                    score += 20
                    reasons_for.append(
                        f"URGENT: {hol_name} starts {date(yr, m2, d2).strftime('%d %b %Y')}. "
                        f"Order deadline is {holiday_deadline} — only {days_left} day(s) away! "
                        f"You need {FREIGHT_WEEKS} weeks sea freight. Place your PO today."
                    )
                elif days_left <= 45:
                    score += 12
                    reasons_for.append(
                        f"{hol_name} ({date(yr, m1, d1).strftime('%d %b %Y')}) approaching. "
                        f"Recommended order deadline: {holiday_deadline} ({days_left} days). "
                        "Place orders soon to ensure pre-holiday delivery."
                    )
                else:
                    reasons_for.append(
                        f"{hol_name} in {(hol_start - today).days} days. "
                        f"Order by {holiday_deadline} to receive before factory slowdown."
                    )
                break
            break

    # ── 7. Final classification ───────────────────────────────────────────────
    score = max(0, min(100, score))

    if score >= 70:
        recommendation, urgency = "IMPORT NOW", "URGENT"
    elif score >= 55:
        recommendation, urgency = "IMPORT NOW", "NORMAL"
    elif score >= 40:
        recommendation, urgency = "HOLD", "LOW"
    else:
        recommendation, urgency = "WAIT", "LOW"

    for_lines     = "\n  • ".join(reasons_for)    or "No strong import factors today."
    against_lines = "\n  • ".join(reasons_against) or "No strong hold factors today."

    summary = (
        f"Procurement score: {score}/100  →  {recommendation} ({urgency})\n\n"
        f"Reasons to IMPORT NOW:\n  • {for_lines}\n\n"
        f"Reasons to HOLD / WAIT:\n  • {against_lines}"
    )

    return ChinaProcurementSignal(
        recommendation=recommendation,
        urgency=urgency,
        score=score,
        reasons_for=reasons_for,
        reasons_against=reasons_against,
        upcoming_holiday=upcoming_holiday,
        holiday_deadline=holiday_deadline,
        currency_note=cny_note,
        summary=summary,
    )
