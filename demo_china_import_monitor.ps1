$cases = @(
    @{
        hs_code = "294110"
        api_group = "Penicillins - Amoxicillin / Ampicillin"
        import_unit_value_pct_30d = 2.0
        usd_inr_pct_30d = 2.7
        usd_cny_pct_30d = -1.8
        corn_pct_30d = 9.5
        energy_pct_30d = 12.0
        shortage_z_score = 1.4
    },
    @{
        hs_code = "294150"
        api_group = "Macrolides - Azithromycin / Clarithromycin"
        import_unit_value_pct_30d = 9.2
        usd_inr_pct_30d = 2.1
        usd_cny_pct_30d = -0.5
        corn_pct_30d = 3.0
        energy_pct_30d = 5.0
        shortage_z_score = 0.8
    },
    @{
        hs_code = "294190"
        api_group = "Other antibiotics - Cephalosporins / Ciprofloxacin"
        import_unit_value_pct_30d = -6.5
        usd_inr_pct_30d = -2.4
        usd_cny_pct_30d = 2.0
        corn_pct_30d = -7.0
        energy_pct_30d = -9.0
        shortage_z_score = -1.2
    }
)

function Add-Reason {
    param(
        [System.Collections.Generic.List[string]]$Reasons,
        [string]$Text
    )
    [void]$Reasons.Add($Text)
}

function Get-ChinaImportSignal {
    param(
        [hashtable]$Case
    )

    $score = 0
    $reasons = [System.Collections.Generic.List[string]]::new()

    $importUnit = [double]$Case.import_unit_value_pct_30d
    if ($importUnit -ge 8) {
        $score += 35
        Add-Reason $reasons ("India-China import unit value up {0:N1}% in 30 days" -f $importUnit)
    } elseif ($importUnit -le -5) {
        $score -= 20
        Add-Reason $reasons ("India-China import unit value down {0:N1}% in 30 days" -f [math]::Abs($importUnit))
    }

    $usdInr = [double]$Case.usd_inr_pct_30d
    if ($usdInr -ge 2) {
        $score += 20
        Add-Reason $reasons ("USD/INR up {0:N1}%, landed INR cost rising" -f $usdInr)
    } elseif ($usdInr -le -2) {
        $score -= 15
        Add-Reason $reasons ("USD/INR down {0:N1}%, rupee supports imports" -f [math]::Abs($usdInr))
    }

    $usdCny = [double]$Case.usd_cny_pct_30d
    if ($usdCny -le -1.5) {
        $score += 10
        Add-Reason $reasons "CNY strengthening versus USD may lift China supplier quotes"
    } elseif ($usdCny -ge 1.5) {
        $score -= 8
        Add-Reason $reasons "CNY weakness may soften USD supplier quotes"
    }

    $corn = [double]$Case.corn_pct_30d
    if ($corn -ge 6) {
        $score += 15
        Add-Reason $reasons ("Corn/feedstock up {0:N1}%, fermentation cost pressure ahead" -f $corn)
    } elseif ($corn -le -6) {
        $score -= 10
        Add-Reason $reasons "Corn/feedstock falling, fermentation cost pressure easing"
    }

    $energy = [double]$Case.energy_pct_30d
    if ($energy -ge 8) {
        $score += 10
        Add-Reason $reasons ("Energy up {0:N1}%, China production cost pressure rising" -f $energy)
    } elseif ($energy -le -8) {
        $score -= 8
        Add-Reason $reasons "Energy costs easing for China producers"
    }

    $shortage = [double]$Case.shortage_z_score
    if ($shortage -ge 1.2) {
        $score += 5
        Add-Reason $reasons ("Global antibiotic shortage signal elevated, z-score {0:N1}" -f $shortage)
    } elseif ($shortage -le -1.0) {
        $score -= 5
        Add-Reason $reasons "Shortage pressure easing"
    }

    if ($score -gt 100) { $score = 100 }
    if ($score -lt -100) { $score = -100 }

    if ($score -ge 60) {
        if ($importUnit -ge 8) {
            $signal = "RAISE_CUSTOMER_QUOTES"
            $action = "Raise offers now and protect margin before replacement stock becomes costlier."
        } else {
            $signal = "BUY_CHINA_STOCK_NOW"
            $action = "Lock 45-60 days inventory with Chinese suppliers before landed cost rises."
        }
        $confidence = "HIGH"
    } elseif ($score -ge 30) {
        $signal = "WATCH_CLOSELY"
        $action = "Get firm supplier quotes, validity, shipment schedule, and payment terms."
        $confidence = "MEDIUM"
    } elseif ($score -le -30) {
        $signal = "WAIT_OR_BUY_LIGHT"
        $action = "Buy only against confirmed customer orders; avoid heavy speculative stock."
        $confidence = "MEDIUM"
    } else {
        $signal = "HOLD"
        $action = "No urgent China procurement action; continue normal buying discipline."
        $confidence = "LOW"
    }

    $reason = "No strong China import pressure detected."
    if ($reasons.Count -gt 0) {
        $reason = $reasons -join "; "
    }

    [pscustomobject]@{
        HSCode = $Case.hs_code
        APIGroup = $Case.api_group
        Signal = $signal
        Score = $score
        Confidence = $confidence
        Reason = $reason
        RecommendedAction = $action
        GeneratedAt = (Get-Date).ToUniversalTime().ToString("yyyy-MM-dd HH:mm 'UTC'")
    }
}

Write-Host ""
Write-Host "Siddharth Global - China Import Monitor Demo"
Write-Host "Sample output using offline market scenarios."
Write-Host ""

foreach ($case in $cases) {
    $signal = Get-ChinaImportSignal $case
    Write-Host ("=" * 78)
    Write-Host ("{0} | {1} confidence | Score: {2}" -f $signal.Signal, $signal.Confidence, $signal.Score)
    Write-Host ("API group : {0}" -f $signal.APIGroup)
    Write-Host ("HS code   : {0}" -f $signal.HSCode)
    Write-Host ("Reason    : {0}" -f $signal.Reason)
    Write-Host ("Action    : {0}" -f $signal.RecommendedAction)
    Write-Host ("Generated : {0}" -f $signal.GeneratedAt)
}

Write-Host ("=" * 78)
Write-Host ""
Write-Host "Details you will get in the real app:"
Write-Host "- API/HS code being monitored"
Write-Host "- Alert: BUY_CHINA_STOCK_NOW, RAISE_CUSTOMER_QUOTES, WATCH_CLOSELY, HOLD, or WAIT_OR_BUY_LIGHT"
Write-Host "- Confidence and numeric risk score"
Write-Host "- Currency pressure from USD/INR and USD/CNY"
Write-Host "- China input-cost pressure from corn/feedstock and energy"
Write-Host "- India-China import unit value trend"
Write-Host "- Shortage pressure"
Write-Host "- Clear action for buying, pricing, or waiting"
