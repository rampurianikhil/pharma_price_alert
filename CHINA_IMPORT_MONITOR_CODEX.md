# China Import Monitor for Siddharth Global

Purpose: warn Siddharth Global before China-origin antibiotic API prices affect landed cost in Mumbai.

This file is intentionally standalone so it can be compared against a Claude Code version before merging into the app.

## Business Goal

Siddharth Global imports antibiotic APIs from China and wants to increase turnover by:

- buying stock before China supplier prices rise,
- raising customer quotes before landed cost increases,
- identifying shortage-driven selling windows,
- avoiding overbuying when import prices are already overheated.

## Target APIs / HS Codes

| HS Code | Category | Examples |
|---|---|---|
| 294110 | Penicillins and derivatives | Amoxicillin, Ampicillin |
| 294150 | Macrolides / Erythromycin derivatives | Azithromycin, Clarithromycin |
| 294190 | Other antibiotics | Cephalosporins, Ciprofloxacin, Metronidazole |

## Early Warning Data Signals

### 1. China Export / India Import Unit Value

Best signal when available.

- Source: UN Comtrade API
- Reporter: India
- Partner: China
- Flow: Import
- Commodity: antibiotic HS codes
- Metric: unit value = trade value / quantity

Interpretation:

- Unit value rising fast: China API cost pressure is already entering India.
- Unit value low but input costs rising: best window to buy before quotes increase.
- Unit value very high: avoid fresh large buying unless customer demand is confirmed.

### 2. Currency

Track:

- USD/CNY
- USD/INR

Interpretation:

- USD/INR rising means rupee is weakening, so landed INR cost rises.
- CNY strengthening against USD can push Chinese supplier quotes higher.
- Strong INR can create a buying window even if China quote is flat.

### 3. China Input Cost Pressure

Track:

- Corn / maize: fermentation substrate for beta-lactam antibiotics.
- Sugar / glucose proxy: fermentation input.
- Coal / gas / oil: energy and solvent cost pressure.

Interpretation:

- Corn or energy spike usually leads fermentation API price pressure.
- Input costs falling can create cheaper procurement windows.

### 4. China Supplier / Market Proxy

Track Chinese pharma/API related public companies where data is available:

- CSPC Pharmaceutical
- North China Pharmaceutical
- Humanwell Healthcare

Interpretation:

- Strong upward move can indicate supplier pricing power or sector demand.
- Weak movement with falling inputs can indicate better buying conditions.

### 5. Global Shortage Signal

Track FDA/openFDA drug shortages for antibiotic products.

Interpretation:

- More shortages means buyers may accept higher API prices.
- Fewer shortages means pricing power may weaken.

## Alert Types

### BUY_CHINA_STOCK_NOW

Use when current China landed cost is still acceptable, but leading indicators show cost pressure ahead.

Example:

```text
BUY CHINA STOCK NOW: Amoxicillin / HS 294110
Reason: China import unit value still near normal, corn up sharply, USD/INR weakening.
Action: Lock 45-60 days inventory before landed cost rises.
Confidence: High
```

### RAISE_CUSTOMER_QUOTES

Use when landed cost pressure has already started or shortages are rising.

Example:

```text
RAISE CUSTOMER QUOTES: Azithromycin / HS 294150
Reason: India-China import unit value up 8% month-on-month and INR weaker.
Action: Revise offers before replacement stock becomes costlier.
Confidence: High
```

### WAIT_OR_BUY_LIGHT

Use when prices are already high and leading indicators are cooling.

Example:

```text
WAIT / BUY LIGHT: Cephalosporins / HS 294190
Reason: Import unit value elevated but corn and energy have started falling.
Action: Avoid heavy inventory unless customer order is confirmed.
Confidence: Medium
```

### HOLD

Use when signals are mixed or weak.

## Scoring Model

Each HS code gets a score from -100 to +100.

Positive score = landed cost likely to rise.
Negative score = buying conditions may improve or remain soft.

Suggested weights:

| Signal | Weight |
|---|---:|
| India import unit value from China | 35 |
| USD/INR movement | 20 |
| USD/CNY movement | 10 |
| Corn / sugar input pressure | 15 |
| Energy pressure | 10 |
| China pharma/API stock proxy | 5 |
| FDA/global shortage pressure | 5 |

Decision bands:

| Score | Signal | Business Action |
|---:|---|---|
| 60 to 100 | BUY_CHINA_STOCK_NOW or RAISE_CUSTOMER_QUOTES | Lock inventory and raise quotes |
| 30 to 59 | WATCH_CLOSELY | Ask Chinese suppliers for firm validity and payment terms |
| -29 to 29 | HOLD | Normal buying discipline |
| -30 to -100 | WAIT_OR_BUY_LIGHT | Buy only against confirmed customer orders |

## Python Data Model Draft

```python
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
```

## Python Classifier Draft

```python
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
    reasons = []

    if import_unit_value_pct_30d is not None:
        if import_unit_value_pct_30d >= 8:
            score += 35
            reasons.append(f"India import unit value from China up {import_unit_value_pct_30d:.1f}% in 30 days")
        elif import_unit_value_pct_30d <= -5:
            score -= 20
            reasons.append(f"India import unit value from China down {abs(import_unit_value_pct_30d):.1f}% in 30 days")

    if usd_inr_pct_30d is not None:
        if usd_inr_pct_30d >= 2:
            score += 20
            reasons.append(f"USD/INR up {usd_inr_pct_30d:.1f}%, landed INR cost rising")
        elif usd_inr_pct_30d <= -2:
            score -= 15
            reasons.append(f"USD/INR down {abs(usd_inr_pct_30d):.1f}%, rupee strength supports imports")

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
            reasons.append("Energy costs rising for China producers")
        elif energy_pct_30d <= -8:
            score -= 8
            reasons.append("Energy costs easing for China producers")

    if shortage_z_score is not None:
        if shortage_z_score >= 1.2:
            score += 5
            reasons.append("Global antibiotic shortage signal elevated")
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
```

## Merge Plan After Comparison

1. Add `ChinaSignalFetcher()` to the daily fetch cycle in `main.py`.
2. Add a dedicated `analysis/china_import_risk.py` module.
3. Add a China Import Risk table to the HTML report.
4. Add alert messages for `BUY_CHINA_STOCK_NOW` and `RAISE_CUSTOMER_QUOTES`.
5. Keep UN Comtrade optional because it may be rate-limited and may need an API key.

## Practical Business Rule

The most useful alert is not simply "price increased".

The strongest trading alert is:

```text
China API import price has not fully increased yet, but currency/input/shortage signals suggest it will.
```

That is the window where Siddharth Global can buy before competitors feel the same landed-cost pressure.
