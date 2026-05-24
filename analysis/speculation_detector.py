"""
Intraday speculation detector for Indian pharma stocks.

Fires an alert when any stock shows:
  • Price move  > 3% from previous close intraday
  • Volume surge > 2× its 20-day average
  • Intraday range > 4% of open (high–low / open)
  • Within 1% of 52-week high or low (breakout / breakdown watch)
  • Formulator bulk buying pattern (multiple formulators up >2% together)
    → means formulators are running low on API → your pricing power rises

Each alert has an implication for Siddharth Global:
  - API PRODUCER down sharply  → competitor in trouble → you can steal their customers
  - API PRODUCER up sharply    → market pricing up → you raise your quotes
  - FORMULATOR up sharply      → they are selling more → demand for your API rising
  - FORMULATOR down sharply    → offtake slowing → be cautious on credit terms
"""
from dataclasses import dataclass
from typing import List

from fetchers.india_market import IntradaySnapshot


@dataclass
class SpeculationAlert:
    symbol: str
    name: str
    group: str
    trigger: str          # what tripped the alert
    implication: str      # what it means for Siddharth Global
    price: float
    pct_change: float
    volume_ratio: float
    severity: str         # "HIGH" | "MEDIUM" | "LOW"


_THRESHOLDS = {
    "price_pct_high":   3.0,    # % from prev close
    "price_pct_medium": 2.0,
    "volume_high":      3.0,    # × avg volume
    "volume_medium":    2.0,
    "range_pct":        4.0,    # intraday high-low / open
    "near_52w":         2.0,    # % within 52-week high/low
}


def detect_speculation(snapshots: List[IntradaySnapshot]) -> List[SpeculationAlert]:
    alerts: List[SpeculationAlert] = []
    formulator_up_count = sum(
        1 for s in snapshots
        if s.group == "FORMULATOR" and s.pct_from_prev_close > 2.0
    )

    for s in snapshots:
        fired: List[tuple] = []   # (trigger_text, severity)

        pct  = s.pct_from_prev_close
        vol  = s.volume_ratio
        rang = s.intraday_range_pct

        # ── Price move ────────────────────────────────────────────
        if abs(pct) >= _THRESHOLDS["price_pct_high"]:
            fired.append((
                f"{'Up' if pct > 0 else 'Down'} {abs(pct):.1f}% from yesterday's close",
                "HIGH"
            ))
        elif abs(pct) >= _THRESHOLDS["price_pct_medium"]:
            fired.append((
                f"{'Up' if pct > 0 else 'Down'} {abs(pct):.1f}% from yesterday's close",
                "MEDIUM"
            ))

        # ── Volume surge ──────────────────────────────────────────
        if vol >= _THRESHOLDS["volume_high"]:
            fired.append((f"Volume {vol:.1f}× its 20-day average — unusual activity", "HIGH"))
        elif vol >= _THRESHOLDS["volume_medium"]:
            fired.append((f"Volume {vol:.1f}× its 20-day average", "MEDIUM"))

        # ── Wide intraday range (volatile day) ────────────────────
        if rang >= _THRESHOLDS["range_pct"]:
            fired.append((f"Intraday range {rang:.1f}% of open — speculative session", "MEDIUM"))

        # ── Near 52-week breakout ─────────────────────────────────
        if abs(s.pct_from_52w_high) <= _THRESHOLDS["near_52w"]:
            fired.append((
                f"Within {abs(s.pct_from_52w_high):.1f}% of 52-week HIGH — breakout watch",
                "MEDIUM"
            ))
        elif abs(s.pct_from_52w_low) <= _THRESHOLDS["near_52w"]:
            fired.append((
                f"Within {abs(s.pct_from_52w_low):.1f}% of 52-week LOW — breakdown watch",
                "MEDIUM"
            ))

        if not fired:
            continue

        # ── Build implication for Siddharth Global ────────────────
        implication = _build_implication(s, pct, formulator_up_count)

        # Overall severity = worst of all triggers
        severity = "HIGH" if any(f[1] == "HIGH" for f in fired) else "MEDIUM"

        alerts.append(SpeculationAlert(
            symbol=s.symbol,
            name=s.name,
            group=s.group,
            trigger=" | ".join(t[0] for t in fired),
            implication=implication,
            price=s.current_price,
            pct_change=pct,
            volume_ratio=vol,
            severity=severity,
        ))

    # ── Broad formulator rally signal ─────────────────────────────
    if formulator_up_count >= 3:
        alerts.append(SpeculationAlert(
            symbol="BROAD_FORMULATORS",
            name="Multiple Formulator Rally",
            group="SIGNAL",
            trigger=f"{formulator_up_count} formulator stocks up >2% simultaneously",
            implication=(
                "Broad formulator rally = formulators selling high = they need more API. "
                "This is a demand confirmation signal. You can push prices up by 2–5% "
                "in new quotes without losing buyers."
            ),
            price=0,
            pct_change=0,
            volume_ratio=0,
            severity="HIGH",
        ))

    return sorted(alerts, key=lambda a: ("HIGH", "MEDIUM", "LOW").index(a.severity))


def _build_implication(s: IntradaySnapshot, pct: float, formulators_up: int) -> str:
    if s.group == "API_PRODUCER":
        if pct >= 3:
            return (
                f"{s.name.split('—')[0].strip()} (competitor) is UP {pct:.1f}%. "
                "Market expects API prices to rise. Raise your own quotes — "
                "buyers know the market is moving up."
            )
        if pct <= -3:
            return (
                f"{s.name.split('—')[0].strip()} (competitor) is DOWN {pct:.1f}%. "
                "They may be distressed — potential to capture their customers. "
                "Offer firm quotes with guaranteed delivery as alternative supplier."
            )
        return f"API producer {s.symbol} showing unusual activity. Monitor pricing direction."

    if s.group == "FORMULATOR":
        if pct >= 2:
            return (
                f"{s.name.split('—')[0].strip()} (potential buyer) UP {pct:.1f}%. "
                "Strong sales expected → they will need more API procurement soon. "
                "Proactively reach out with a quote this week."
            )
        if pct <= -3:
            return (
                f"{s.name.split('—')[0].strip()} DOWN {pct:.1f}%. "
                "Sales under pressure — may delay API orders or push for credit extension. "
                "Tighten payment terms on new orders with this buyer."
            )
        return f"Formulator {s.symbol} volatile. Watch for procurement implications."

    return "Monitor for follow-through."
