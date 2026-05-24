"""
Supplier Intelligence for Siddharth Global.

Loads the supplier master list (data/my_suppliers.json) and combines it
with the current China procurement signal to produce a daily action card:

  IMPORT NOW  → show phone numbers, highlight which API is in demand
  HOLD        → remind to stay in touch but don't commit yet
  WAIT        → flag that better pricing may come; hold negotiation

Also detects supplier concentration risk:
  3 suppliers for Azithromycin  → leverage: play them against each other
  1 supplier for Clarithromycin → single-source risk: maintain relationship carefully
"""
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Dict, Optional

from analysis.china_procurement import ChinaProcurementSignal

SUPPLIERS_FILE = Path(__file__).parent.parent / "data" / "my_suppliers.json"


@dataclass
class SupplierAction:
    supplier_id: str
    name: str
    short_name: str
    address: str
    tel: str
    fax: str
    email: str
    contact_person: str
    apis: List[str]
    action: str          # "CALL TODAY" | "SEND INQUIRY" | "MONITOR" | "HOLD"
    action_reason: str
    priority: int        # 1 = highest
    risk_note: str       # e.g. "SINGLE SOURCE for Clarithromycin"
    competitive_note: str  # e.g. "3 suppliers — negotiate for best price"


def load_suppliers() -> List[dict]:
    if not SUPPLIERS_FILE.exists():
        return []
    with open(SUPPLIERS_FILE, encoding="utf-8") as f:
        return json.load(f)


def save_suppliers(suppliers: List[dict]):
    SUPPLIERS_FILE.parent.mkdir(exist_ok=True)
    with open(SUPPLIERS_FILE, "w", encoding="utf-8") as f:
        json.dump(suppliers, f, indent=2, ensure_ascii=False)


def generate_supplier_actions(
    china_signal: Optional[ChinaProcurementSignal],
    demand_high_apis: List[str],
) -> List[SupplierAction]:
    """
    Combine procurement signal + seasonal demand to recommend what to do
    with each supplier today.
    """
    suppliers = load_suppliers()
    if not suppliers:
        return []

    # Map: API name (lower) → how many suppliers offer it
    api_supplier_count: Dict[str, int] = {}
    for s in suppliers:
        if not s.get("active", True):
            continue
        for api in s.get("apis", []):
            key = api.lower()
            api_supplier_count[key] = api_supplier_count.get(key, 0) + 1

    recommendation = china_signal.recommendation if china_signal else "HOLD"
    urgency        = china_signal.urgency        if china_signal else "LOW"
    score          = china_signal.score          if china_signal else 50

    actions: List[SupplierAction] = []
    priority_counter = 1

    for s in suppliers:
        if not s.get("active", True):
            continue

        apis = s.get("apis", [])
        apis_lower = [a.lower() for a in apis]

        # Is any of this supplier's APIs in seasonal high demand right now?
        in_season_demand = any(a in [x.lower() for x in demand_high_apis] for a in apis_lower)

        # Single-source risk check
        is_single_source = any(api_supplier_count.get(a, 0) == 1 for a in apis_lower)
        is_competitive   = any(api_supplier_count.get(a, 0) >= 3 for a in apis_lower)

        # Determine action
        if recommendation == "IMPORT NOW" and urgency == "URGENT":
            action = "CALL TODAY"
            reason = (
                f"China signal is URGENT IMPORT NOW (score {score}/100). "
                "Place your purchase order immediately — prices or supply may worsen soon."
            )
            priority = 1
        elif recommendation == "IMPORT NOW":
            if in_season_demand:
                action = "CALL TODAY"
                reason = (
                    f"Import signal is positive (score {score}/100) AND "
                    f"{', '.join(apis)} is in HIGH seasonal demand in India right now. "
                    "Good time to negotiate and lock in quantity."
                )
                priority = 1
            else:
                action = "SEND INQUIRY"
                reason = (
                    f"Import signal is favourable (score {score}/100). "
                    "Send an RFQ to get updated pricing and MOQ before committing."
                )
                priority = 2
        elif recommendation == "HOLD":
            if in_season_demand:
                action = "SEND INQUIRY"
                reason = (
                    f"{', '.join(apis)} is in HIGH demand in India right now but global "
                    "import signals are mixed. Get a price quote to compare — don't commit yet."
                )
                priority = 2
            else:
                action = "MONITOR"
                reason = (
                    "Signals are neutral. No action needed today — "
                    "check again in 2–3 days."
                )
                priority = 3
        else:  # WAIT
            action = "HOLD"
            reason = (
                f"Import signal says WAIT (score {score}/100). "
                "Better pricing or exchange rate expected. "
                "Stay in touch but do not place orders yet."
            )
            priority = 4

        # Risk / competitive notes
        risk_note = ""
        if is_single_source:
            risk_note = (
                f"SINGLE SOURCE risk — {', '.join(apis)} has only 1 supplier in your list. "
                "Maintain this relationship even when not buying. "
                "Consider adding a backup supplier."
            )

        comp_note = ""
        if is_competitive and recommendation in ("IMPORT NOW",):
            comp_count = max(api_supplier_count.get(a, 1) for a in apis_lower)
            comp_note = (
                f"You have {comp_count} suppliers for {', '.join(apis)}. "
                "Get quotes from all before confirming — you have negotiating leverage."
            )

        actions.append(SupplierAction(
            supplier_id=s.get("id", ""),
            name=s.get("name", ""),
            short_name=s.get("short_name", ""),
            address=s.get("address", ""),
            tel=s.get("tel", ""),
            fax=s.get("fax", ""),
            email=s.get("email", ""),
            contact_person=s.get("contact_person", ""),
            apis=apis,
            action=action,
            action_reason=reason,
            priority=priority,
            risk_note=risk_note,
            competitive_note=comp_note,
        ))
        priority_counter += 1

    return sorted(actions, key=lambda x: x.priority)


def get_api_summary(actions: List[SupplierAction]) -> Dict[str, dict]:
    """Returns per-API summary: how many suppliers, which ones, risk level."""
    summary: Dict[str, dict] = {}
    for a in actions:
        for api in a.apis:
            if api not in summary:
                summary[api] = {"suppliers": [], "count": 0, "risk": "OK"}
            summary[api]["suppliers"].append(a.short_name)
            summary[api]["count"] += 1

    for api, data in summary.items():
        data["risk"] = "SINGLE SOURCE" if data["count"] == 1 else (
                       "DUAL SOURCE"   if data["count"] == 2 else "MULTIPLE")
    return summary
