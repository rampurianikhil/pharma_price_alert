"""
Indian antibiotic demand intelligence for Siddharth Global.

Three layers:
  1. Seasonal demand calendar — disease patterns drive antibiotic consumption
     across India's four climate/disease seasons.
  2. Formulator momentum — if formulator stocks are up strongly, they are
     likely selling more drugs → need more API → demand rising → raise price.
  3. NPPA ceiling price reference — the government-set maximum retail price
     acts as an indirect floor for your API quote (formulator margin squeeze
     when MRP is capped means they push back harder on API price).
"""
from dataclasses import dataclass
from datetime import date
from typing import Dict, List


# ─── Seasonal demand calendar ─────────────────────────────────────────────────
# Demand level: 1 (low) → 5 (peak).  Based on ICMR / WHO seasonal disease data.
#
#  Nov–Feb  Respiratory season  → Amoxicillin, Azithromycin, Cephalexin PEAK
#  Mar–May  UTI / skin season   → Ciprofloxacin, Doxycycline HIGH
#  Jun–Sep  Monsoon season      → Metronidazole, Ciprofloxacin, Ampicillin PEAK
#  Oct      Post-monsoon        → Mixed transition

_SEASONAL: Dict[int, Dict[str, int]] = {
    1:  {"amoxicillin":5,"azithromycin":5,"cephalexin":5,"ceftriaxone":4,"ciprofloxacin":3,"metronidazole":2,"doxycycline":3,"ampicillin":4,"clarithromycin":5},
    2:  {"amoxicillin":5,"azithromycin":5,"cephalexin":5,"ceftriaxone":4,"ciprofloxacin":3,"metronidazole":2,"doxycycline":3,"ampicillin":4,"clarithromycin":5},
    3:  {"amoxicillin":3,"azithromycin":3,"cephalexin":3,"ceftriaxone":3,"ciprofloxacin":4,"metronidazole":3,"doxycycline":4,"ampicillin":3,"clarithromycin":3},
    4:  {"amoxicillin":3,"azithromycin":3,"cephalexin":3,"ceftriaxone":3,"ciprofloxacin":5,"metronidazole":3,"doxycycline":5,"ampicillin":3,"clarithromycin":3},
    5:  {"amoxicillin":2,"azithromycin":2,"cephalexin":2,"ceftriaxone":3,"ciprofloxacin":4,"metronidazole":4,"doxycycline":4,"ampicillin":3,"clarithromycin":2},
    6:  {"amoxicillin":2,"azithromycin":2,"cephalexin":3,"ceftriaxone":3,"ciprofloxacin":4,"metronidazole":5,"doxycycline":3,"ampicillin":4,"clarithromycin":2},
    7:  {"amoxicillin":2,"azithromycin":3,"cephalexin":3,"ceftriaxone":3,"ciprofloxacin":4,"metronidazole":5,"doxycycline":3,"ampicillin":5,"clarithromycin":2},
    8:  {"amoxicillin":2,"azithromycin":3,"cephalexin":3,"ceftriaxone":3,"ciprofloxacin":4,"metronidazole":5,"doxycycline":3,"ampicillin":4,"clarithromycin":2},
    9:  {"amoxicillin":3,"azithromycin":4,"cephalexin":4,"ceftriaxone":4,"ciprofloxacin":3,"metronidazole":4,"doxycycline":3,"ampicillin":3,"clarithromycin":3},
    10: {"amoxicillin":4,"azithromycin":4,"cephalexin":4,"ceftriaxone":4,"ciprofloxacin":3,"metronidazole":3,"doxycycline":3,"ampicillin":3,"clarithromycin":4},
    11: {"amoxicillin":5,"azithromycin":5,"cephalexin":5,"ceftriaxone":5,"ciprofloxacin":3,"metronidazole":2,"doxycycline":3,"ampicillin":4,"clarithromycin":5},
    12: {"amoxicillin":5,"azithromycin":5,"cephalexin":5,"ceftriaxone":5,"ciprofloxacin":3,"metronidazole":2,"doxycycline":3,"ampicillin":4,"clarithromycin":5},
}

_SEASON_NAMES = {
    (11, 12, 1, 2): ("Winter / Respiratory Peak",
                     "Respiratory infections peak across North & Central India. "
                     "Amoxicillin, Azithromycin, Cephalosporins see maximum demand."),
    (3, 4, 5):      ("Summer / UTI & Skin Season",
                     "Heat-driven UTIs and skin infections rise. "
                     "Ciprofloxacin and Doxycycline demand elevated."),
    (6, 7, 8, 9):   ("Monsoon / GI & Vector-borne Season",
                     "Waterborne GI infections surge. "
                     "Metronidazole, Ciprofloxacin, Ampicillin peak. "
                     "Dengue / malaria co-treatments also rising."),
    (10,):          ("Post-Monsoon Transition",
                     "Mixed demand as respiratory season begins. "
                     "Good time to stock up on respiratory antibiotics."),
}

# ─── NPPA Schedule H / DPCO ceiling prices (₹/unit, representative SKUs) ──────
# Source: NLEM 2022 / DPCO 2013 schedules. Update manually when NPPA revises.
# These are MRP ceilings — your API price must allow formulators viable margin.
NPPA_CEILING = {
    "amoxicillin_500mg":  {"mrp_inr": 12.0,  "note": "Cap/Tab 500mg — DPCO scheduled"},
    "azithromycin_500mg": {"mrp_inr": 23.5,  "note": "Tab 500mg — DPCO scheduled"},
    "cephalexin_500mg":   {"mrp_inr": 18.0,  "note": "Cap 500mg — DPCO scheduled"},
    "ciprofloxacin_500mg":{"mrp_inr": 10.0,  "note": "Tab 500mg — DPCO scheduled"},
    "metronidazole_400mg":{"mrp_inr":  6.0,  "note": "Tab 400mg — DPCO scheduled"},
    "doxycycline_100mg":  {"mrp_inr":  7.5,  "note": "Cap 100mg — DPCO scheduled"},
    "ampicillin_500mg":   {"mrp_inr": 14.0,  "note": "Cap 500mg — DPCO scheduled"},
    "clarithromycin_500mg":{"mrp_inr":55.0,  "note": "Tab 500mg — non-scheduled, higher margin"},
    "ceftriaxone_1g_inj": {"mrp_inr":150.0,  "note": "Inj 1g — hospital segment, higher margin"},
}


@dataclass
class DemandSignal:
    season_name: str
    season_description: str
    month: int
    high_demand: List[str]       # antibiotics with demand ≥ 4
    peak_demand: List[str]       # antibiotics with demand = 5
    low_demand: List[str]        # antibiotics with demand ≤ 2
    nppa_snapshot: Dict          # NPPA ceiling prices
    action_note: str


def get_current_demand_signal() -> DemandSignal:
    month = date.today().month
    demand = _SEASONAL[month]

    peak_demand = [k for k, v in demand.items() if v == 5]
    high_demand = [k for k, v in demand.items() if v >= 4]
    low_demand  = [k for k, v in demand.items() if v <= 2]

    season_name = "Unknown Season"
    season_desc = ""
    for months_tuple, (sname, sdesc) in _SEASON_NAMES.items():
        if month in months_tuple:
            season_name = sname
            season_desc = sdesc
            break

    # Build action note
    if peak_demand:
        action = (
            f"PEAK demand month for {', '.join(peak_demand).title()}. "
            "Formulators are actively procuring — you have pricing power. "
            "Do not give bulk discounts without escalation clause."
        )
    elif high_demand:
        action = (
            f"High demand for {', '.join(high_demand).title()}. "
            "Normal procurement cycle — quote firm prices."
        )
    else:
        action = (
            "Demand is seasonally low. Focus on relationship orders and "
            "forward-booking at locked prices to build volume."
        )

    return DemandSignal(
        season_name=season_name,
        season_description=season_desc,
        month=month,
        high_demand=high_demand,
        peak_demand=peak_demand,
        low_demand=low_demand,
        nppa_snapshot=NPPA_CEILING,
        action_note=action,
    )
