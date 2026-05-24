"""
Runnable demo for the China Import Monitor.

This uses sample market movements to show the alerts Siddharth Global would
receive before China-origin antibiotic API costs affect landed cost in Mumbai.
It does not call live APIs; it is safe to run offline.
"""
from dataclasses import dataclass
from datetime import datetime


@dataclass
class ChinaImportSignal:
    hs_code: str
    api_group: str
    signal: str
    score: int
    confidence: str
    reason: str
    recommended_action: str
    generated_at: datetime


def classify_china_import_risk(
    hs_code: str,
    api_group: str,
    import_unit_value_pct_30d: float | None,
    usd_inr_pct_30d: float | None,
    usd_cny_pct_30d: float | None,
    corn_pct_30d: float | None,
    energy_pct_30d: float | None,
    shortage_z_score: float | None,
) -> ChinaImportSignal:
    score = 0
    reasons: list[str] = []

    if import_unit_value_pct_30d is not None:
        if import_unit_value_pct_30d >= 8:
            score += 35
            reasons.append(
                f"India-China import unit value up {import_unit_value_pct_30d:.1f}% in 30 days"
            )
        elif import_unit_value_pct_30d <= -5:
            score -= 20
            reasons.append(
                f"India-China import unit value down {abs(import_unit_value_pct_30d):.1f}% in 30 days"
            )

    if usd_inr_pct_30d is not None:
        if usd_inr_pct_30d >= 2:
            score += 20
            reasons.append(f"USD/INR up {usd_inr_pct_30d:.1f}%, landed INR cost rising")
        elif usd_inr_pct_30d <= -2:
            score -= 15
            reasons.append(f"USD/INR down {abs(usd_inr_pct_30d):.1f}%, rupee supports imports")

    if usd_cny_pct_30d is not None:
        if usd_cny_pct_30d <= -1.5:
            score += 10
            reasons.append("CNY strengthening versus USD may lift China supplier quotes")
        elif usd_cny_pct_30d >= 1.5:
            score -= 8
            reasons.append("CNY weakness may soften USD supplier quotes")

    if corn_pct_30d is not None:
        if corn_pct_30d >= 6:
            score += 15
            reasons.append(f"Corn/feedstock up {corn_pct_30d:.1f}%, fermentation cost pressure ahead")
        elif corn_pct_30d <= -6:
            score -= 10
            reasons.append("Corn/feedstock falling, fermentation cost pressure easing")

    if energy_pct_30d is not None:
        if energy_pct_30d >= 8:
            score += 10
            reasons.append(f"Energy up {energy_pct_30d:.1f}%, China production cost pressure rising")
        elif energy_pct_30d <= -8:
            score -= 8
            reasons.append("Energy costs easing for China producers")

    if shortage_z_score is not None:
        if shortage_z_score >= 1.2:
            score += 5
            reasons.append(f"Global antibiotic shortage signal elevated, z-score {shortage_z_score:.1f}")
        elif shortage_z_score <= -1.0:
            score -= 5
            reasons.append("Shortage pressure easing")

    score = max(-100, min(100, score))

    if score >= 60:
        if import_unit_value_pct_30d is not None and import_unit_value_pct_30d >= 8:
            signal = "RAISE_CUSTOMER_QUOTES"
            action = "Raise offers now and protect margin before replacement stock becomes costlier."
        else:
            signal = "BUY_CHINA_STOCK_NOW"
            action = "Lock 45-60 days inventory with Chinese suppliers before landed cost rises."
        confidence = "HIGH"
    elif score >= 30:
        signal = "WATCH_CLOSELY"
        action = "Get firm supplier quotes, validity, shipment schedule, and payment terms."
        confidence = "MEDIUM"
    elif score <= -30:
        signal = "WAIT_OR_BUY_LIGHT"
        action = "Buy only against confirmed customer orders; avoid heavy speculative stock."
        confidence = "MEDIUM"
    else:
        signal = "HOLD"
        action = "No urgent China procurement action; continue normal buying discipline."
        confidence = "LOW"

    reason = "; ".join(reasons) if reasons else "No strong China import pressure detected."

    return ChinaImportSignal(
        hs_code=hs_code,
        api_group=api_group,
        signal=signal,
        score=score,
        confidence=confidence,
        reason=reason,
        recommended_action=action,
        generated_at=datetime.utcnow(),
    )


def demo_cases() -> list[dict]:
    return [
        {
            "hs_code": "294110",
            "api_group": "Penicillins - Amoxicillin / Ampicillin",
            "import_unit_value_pct_30d": 2.0,
            "usd_inr_pct_30d": 2.7,
            "usd_cny_pct_30d": -1.8,
            "corn_pct_30d": 9.5,
            "energy_pct_30d": 12.0,
            "shortage_z_score": 1.4,
        },
        {
            "hs_code": "294150",
            "api_group": "Macrolides - Azithromycin / Clarithromycin",
            "import_unit_value_pct_30d": 9.2,
            "usd_inr_pct_30d": 2.1,
            "usd_cny_pct_30d": -0.5,
            "corn_pct_30d": 3.0,
            "energy_pct_30d": 5.0,
            "shortage_z_score": 0.8,
        },
        {
            "hs_code": "294190",
            "api_group": "Other antibiotics - Cephalosporins / Ciprofloxacin",
            "import_unit_value_pct_30d": -6.5,
            "usd_inr_pct_30d": -2.4,
            "usd_cny_pct_30d": 2.0,
            "corn_pct_30d": -7.0,
            "energy_pct_30d": -9.0,
            "shortage_z_score": -1.2,
        },
    ]


def print_signal(signal: ChinaImportSignal) -> None:
    print("=" * 78)
    print(f"{signal.signal} | {signal.confidence} confidence | Score: {signal.score}")
    print(f"API group : {signal.api_group}")
    print(f"HS code   : {signal.hs_code}")
    print(f"Reason    : {signal.reason}")
    print(f"Action    : {signal.recommended_action}")
    print(f"Generated : {signal.generated_at.strftime('%Y-%m-%d %H:%M UTC')}")


def main() -> None:
    print("\nSiddharth Global - China Import Monitor Demo")
    print("Sample output using offline market scenarios.\n")

    for case in demo_cases():
        signal = classify_china_import_risk(**case)
        print_signal(signal)

    print("=" * 78)
    print("\nDetails you will get in the real app:")
    print("- API/HS code being monitored")
    print("- Alert: BUY_CHINA_STOCK_NOW, RAISE_CUSTOMER_QUOTES, WATCH_CLOSELY, HOLD, or WAIT_OR_BUY_LIGHT")
    print("- Confidence and numeric risk score")
    print("- Currency pressure from USD/INR and USD/CNY")
    print("- China input-cost pressure from corn/feedstock and energy")
    print("- India-China import unit value trend")
    print("- Shortage pressure")
    print("- Clear action for buying, pricing, or waiting")


if __name__ == "__main__":
    main()
