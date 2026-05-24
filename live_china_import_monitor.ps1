param(
    [switch]$Loop,
    [int]$IntervalMinutes = 15,
    [switch]$SendTelegram,
    [string]$TelegramBotToken = "",
    [string]$TelegramChatId = "",
    [switch]$TelegramSilent
)

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$DataDir = Join-Path $ProjectRoot "data"
$ReportDir = Join-Path $ProjectRoot "reports"
New-Item -ItemType Directory -Force -Path $DataDir | Out-Null
New-Item -ItemType Directory -Force -Path $ReportDir | Out-Null

function Import-DotEnvFile {
    param([string]$Path)

    if (-not (Test-Path $Path)) {
        return
    }

    foreach ($line in Get-Content $Path) {
        if ($line -match '^\s*$' -or $line -match '^\s*#') {
            continue
        }
        if ($line -notmatch '^\s*([^=]+?)\s*=\s*(.*)\s*$') {
            continue
        }

        $key = $matches[1].Trim()
        $value = $matches[2].Trim()
        $commentIndex = $value.IndexOf(" #")
        if ($commentIndex -ge 0) {
            $value = $value.Substring(0, $commentIndex).Trim()
        }
        if (
            ($value.StartsWith('"') -and $value.EndsWith('"')) -or
            ($value.StartsWith("'") -and $value.EndsWith("'"))
        ) {
            $value = $value.Substring(1, $value.Length - 2)
        }

        if (-not [Environment]::GetEnvironmentVariable($key, "Process")) {
            [Environment]::SetEnvironmentVariable($key, $value, "Process")
        }
    }
}

Import-DotEnvFile (Join-Path $ProjectRoot ".env")
Import-DotEnvFile (Join-Path (Split-Path -Parent $ProjectRoot) ".env")

if (-not $TelegramBotToken) {
    $TelegramBotToken = $env:TELEGRAM_BOT_TOKEN
}
if (-not $TelegramBotToken) {
    $TelegramBotToken = $env:TELEGRAM_TOKEN
}
if (-not $TelegramChatId) {
    $TelegramChatId = $env:TELEGRAM_CHAT_ID
}
$TelegramRequested = $SendTelegram -or $env:TELEGRAM_ALERT_ENABLED -eq "1"

$YahooSeries = @{
    "ZC=F" = "Corn futures - fermentation feedstock"
    "CL=F" = "WTI crude oil futures - energy/solvent proxy"
    "NG=F" = "Natural gas futures - energy proxy"
    "1093.HK" = "CSPC Pharmaceutical - China pharma/API proxy"
    "600079.SS" = "Humanwell Healthcare - China pharma/API proxy"
    "600812.SS" = "North China Pharmaceutical - antibiotic/API proxy"
}

$IndianSeries = @{
    "AUROPHARMA.NS" = "Aurobindo Pharma - Indian antibiotic/API exporter"
    "GRANULES.NS" = "Granules India - API producer"
    "LAURUSLABS.NS" = "Laurus Labs - API/CDMO producer"
    "DIVISLAB.NS" = "Divi's Labs - API benchmark"
    "ALKEM.NS" = "Alkem - antibiotic formulator/buyer proxy"
    "CIPLA.NS" = "Cipla - formulator/buyer proxy"
    "MANKIND.NS" = "Mankind Pharma - formulation demand proxy"
    "GLENMARK.NS" = "Glenmark - formulation demand proxy"
    "LUPIN.NS" = "Lupin - cephalosporin/formulation proxy"
    "SUNPHARMA.NS" = "Sun Pharma - broad pharma demand proxy"
}

$IndianApiProducerSymbols = @("AUROPHARMA.NS", "GRANULES.NS", "LAURUSLABS.NS", "DIVISLAB.NS")
$IndianFormulatorSymbols = @("ALKEM.NS", "CIPLA.NS", "MANKIND.NS", "GLENMARK.NS", "LUPIN.NS", "SUNPHARMA.NS")
$ApiQuotePath = Join-Path $DataDir "api_price_quotes.csv"

$ApiGroups = @(
    @{
        HSCode = "294110"
        APIGroup = "Penicillins - Amoxicillin / Ampicillin"
        FermentationWeight = 1.00
    },
    @{
        HSCode = "294150"
        APIGroup = "Macrolides - Azithromycin / Clarithromycin"
        FermentationWeight = 0.35
    },
    @{
        HSCode = "294190"
        APIGroup = "Other antibiotics - Cephalosporins / Ciprofloxacin / Metronidazole"
        FermentationWeight = 0.75
    }
)

function Invoke-Json {
    param([string]$Url)

    Invoke-RestMethod -Uri $Url -Method Get -TimeoutSec 25 -Headers @{
        "User-Agent" = "SiddharthGlobalChinaMonitor/1.0"
        "Accept" = "application/json"
    }
}

function Get-YahooMarketSeries {
    param(
        [string]$Symbol,
        [string]$Name
    )

    $encoded = [uri]::EscapeDataString($Symbol)
    $url = "https://query1.finance.yahoo.com/v8/finance/chart/$encoded" +
           "?range=1mo&interval=1d"
    $json = Invoke-Json $url

    if (-not $json.chart.result -or $json.chart.result.Count -eq 0) {
        throw "No Yahoo chart result for $Symbol"
    }

    $result = $json.chart.result[0]
    $closes = @($result.indicators.quote[0].close) |
        Where-Object { $_ -ne $null -and $_ -ne "null" } |
        ForEach-Object { [double]$_ }

    if ($closes.Count -lt 2) {
        throw "Not enough closes for $Symbol"
    }

    $first = [double]$closes[0]
    $current = [double]$closes[-1]
    $pct30d = 0.0
    if ($first -ne 0) {
        $pct30d = (($current - $first) / $first) * 100
    }

    [pscustomobject]@{
        Source = "Yahoo Finance chart"
        Symbol = $Symbol
        Name = $Name
        Current = [math]::Round($current, 4)
        Pct30d = [math]::Round($pct30d, 2)
        Points = $closes.Count
        Status = "OK"
        Error = $null
    }
}

function Get-FrankfurterFxTrend {
    $fromDate = (Get-Date).AddDays(-35).ToString("yyyy-MM-dd")
    $url = "https://api.frankfurter.dev/v2/rates?from=$fromDate&base=USD&quotes=INR,CNY"
    $json = Invoke-Json $url

    $rows = @($json)
    if ($rows.Count -lt 2) {
        throw "Frankfurter returned fewer than 2 FX rows"
    }

    $inrRows = $rows | Where-Object { $_.quote -eq "INR" -and $_.rate -ne $null } | Sort-Object date
    $cnyRows = $rows | Where-Object { $_.quote -eq "CNY" -and $_.rate -ne $null } | Sort-Object date

    $series = @()
    foreach ($item in @(
        @{ Symbol = "USDINR"; Name = "USD/INR exchange rate"; Rows = $inrRows },
        @{ Symbol = "USDCNY"; Name = "USD/CNY exchange rate"; Rows = $cnyRows }
    )) {
        if ($item.Rows.Count -lt 2) {
            throw "Frankfurter returned insufficient data for $($item.Symbol)"
        }

        $first = [double]$item.Rows[0].rate
        $current = [double]$item.Rows[-1].rate
        $pct30d = (($current - $first) / $first) * 100
        $series += [pscustomobject]@{
            Source = "Frankfurter FX"
            Symbol = $item.Symbol
            Name = $item.Name
            Current = [math]::Round($current, 4)
            Pct30d = [math]::Round($pct30d, 2)
            Points = $item.Rows.Count
            Status = "OK"
            Error = $null
        }
    }

    $series
}

function Get-FdaCurrentShortages {
    $url = "https://api.fda.gov/drug/shortages.json?search=status:%22Current%22&limit=1"
    try {
        $json = Invoke-Json $url
        [pscustomobject]@{
            Source = "openFDA drug shortages"
            Symbol = "FDA_CURRENT_SHORTAGES"
            Name = "Current FDA drug shortage records"
            Current = [int]$json.meta.results.total
            Pct30d = $null
            Points = 1
            Status = "OK"
            Error = $null
        }
    } catch {
        [pscustomobject]@{
            Source = "openFDA drug shortages"
            Symbol = "FDA_CURRENT_SHORTAGES"
            Name = "Current FDA drug shortage records"
            Current = $null
            Pct30d = $null
            Points = 0
            Status = "ERROR"
            Error = $_.Exception.Message
        }
    }
}

function Get-SignalValue {
    param(
        [hashtable]$BySymbol,
        [string]$Symbol,
        [string]$Property
    )

    if (-not $BySymbol.ContainsKey($Symbol)) {
        return $null
    }
    return $BySymbol[$Symbol].$Property
}

function Ensure-ApiQuoteFile {
    if (Test-Path $ApiQuotePath) {
        return
    }

    "Date,API,Side,Price,Unit,SupplierOrBuyer,Notes" |
        Set-Content -Path $ApiQuotePath -Encoding UTF8
}

function Get-ApiQuoteSignals {
    Ensure-ApiQuoteFile

    $rows = @(Import-Csv $ApiQuotePath | Where-Object {
        $_.Date -and $_.API -and $_.Price
    })

    if ($rows.Count -eq 0) {
        return @()
    }

    $signals = @()
    foreach ($group in ($rows | Group-Object API)) {
        $ordered = @($group.Group | Sort-Object { [datetime]$_.Date })
        $latest = $ordered[-1]
        $previous = $null
        if ($ordered.Count -ge 2) {
            $previous = $ordered[-2]
        }

        $currentPrice = [double]$latest.Price
        $previousPrice = $null
        $pctChange = $null
        if ($previous) {
            $previousPrice = [double]$previous.Price
            if ($previousPrice -ne 0) {
                $pctChange = (($currentPrice - $previousPrice) / $previousPrice) * 100
            }
        }

        $signal = "NO_HISTORY"
        $action = "Add one more quote later to start price-change alerts."
        if ($null -ne $pctChange) {
            if ($pctChange -ge 3) {
                $signal = "PRICE_UP"
                $action = "Raise customer quotes or confirm replacement cost before selling inventory."
            } elseif ($pctChange -le -3) {
                $signal = "PRICE_DOWN"
                $action = "Good buying window if demand exists; negotiate for volume discount."
            } else {
                $signal = "STABLE"
                $action = "No major quote change; continue normal quoting discipline."
            }
        }

        $signals += [pscustomobject]@{
            API = $group.Name
            Signal = $signal
            CurrentPrice = [math]::Round($currentPrice, 2)
            PreviousPrice = if ($null -eq $previousPrice) { $null } else { [math]::Round($previousPrice, 2) }
            PctChange = if ($null -eq $pctChange) { $null } else { [math]::Round($pctChange, 2) }
            Unit = $latest.Unit
            Side = $latest.Side
            SupplierOrBuyer = $latest.SupplierOrBuyer
            LatestDate = $latest.Date
            Action = $action
        }
    }

    $signals
}

function Get-IndianSeasonalDemand {
    $month = [int](Get-Date).Month

    $seasonName = "Unknown Season"
    $description = ""
    $peak = @()
    $high = @()
    $low = @()

    switch ($month) {
        { $_ -in 11,12,1,2 } {
            $seasonName = "Winter / Respiratory Peak"
            $description = "Respiratory infections peak; Amoxicillin, Azithromycin and Cephalosporins usually see strong demand."
            $peak = @("amoxicillin", "azithromycin", "cephalexin", "clarithromycin")
            $high = @("ceftriaxone", "ampicillin")
            $low = @("metronidazole")
            break
        }
        { $_ -in 3,4,5 } {
            $seasonName = "Summer / UTI and Skin Season"
            $description = "Heat-driven UTI and skin infection demand supports Ciprofloxacin, Doxycycline and Metronidazole."
            $peak = if ($month -eq 4) { @("ciprofloxacin", "doxycycline") } else { @() }
            $high = @("ciprofloxacin", "doxycycline", "metronidazole")
            $low = @("amoxicillin", "azithromycin", "cephalexin")
            break
        }
        { $_ -in 6,7,8,9 } {
            $seasonName = "Monsoon / GI and Infection Season"
            $description = "Waterborne and GI infections rise; Metronidazole, Ciprofloxacin and Ampicillin demand usually improves."
            $peak = @("metronidazole")
            if ($month -eq 7) { $peak += "ampicillin" }
            $high = @("ciprofloxacin", "cephalexin", "ceftriaxone")
            $low = @("amoxicillin")
            break
        }
        10 {
            $seasonName = "Post-Monsoon Transition"
            $description = "Respiratory season starts building; good time to prepare Amoxicillin, Azithromycin and Cephalosporin offers."
            $peak = @()
            $high = @("amoxicillin", "azithromycin", "cephalexin", "ceftriaxone", "clarithromycin")
            $low = @()
            break
        }
    }

    $action = if ($peak.Count -gt 0) {
        "Peak demand: quote firm prices and avoid long validity without escalation."
    } elseif ($high.Count -gt 0) {
        "High demand: keep offers firm and follow up formulators this week."
    } else {
        "Normal demand: focus on relationship orders and forward bookings."
    }

    [pscustomobject]@{
        Month = $month
        SeasonName = $seasonName
        Description = $description
        PeakDemand = $peak
        HighDemand = $high
        LowDemand = $low
        Action = $action
    }
}

function Get-AveragePctChange {
    param(
        [array]$MarketRows,
        [array]$Symbols
    )

    $values = @()
    foreach ($symbol in $Symbols) {
        $row = $MarketRows | Where-Object { $_.Symbol -eq $symbol -and $_.Status -eq "OK" } | Select-Object -First 1
        if ($row -and $null -ne $row.Pct30d) {
            $values += [double]$row.Pct30d
        }
    }
    if ($values.Count -eq 0) {
        return $null
    }
    ($values | Measure-Object -Average).Average
}

function Get-IndianMarketSignal {
    param(
        [array]$MarketRows,
        [array]$QuoteSignals
    )

    $season = Get-IndianSeasonalDemand
    $apiBasket = Get-AveragePctChange -MarketRows $MarketRows -Symbols $IndianApiProducerSymbols
    $formulatorBasket = Get-AveragePctChange -MarketRows $MarketRows -Symbols $IndianFormulatorSymbols

    $score = 0
    $reasons = [System.Collections.Generic.List[string]]::new()

    if ($season.PeakDemand.Count -gt 0) {
        $score += 20
        [void]$reasons.Add("Seasonal peak demand for " + (($season.PeakDemand | ForEach-Object { (Get-Culture).TextInfo.ToTitleCase($_) }) -join ", "))
    } elseif ($season.HighDemand.Count -gt 0) {
        $score += 10
        [void]$reasons.Add("Seasonally high demand for " + (($season.HighDemand | ForEach-Object { (Get-Culture).TextInfo.ToTitleCase($_) }) -join ", "))
    }

    if ($null -ne $apiBasket) {
        if ($apiBasket -ge 5) {
            $score += 20
            [void]$reasons.Add(("Indian API producer basket up {0:N1}% in 30 days" -f $apiBasket))
        } elseif ($apiBasket -le -5) {
            $score -= 10
            [void]$reasons.Add(("Indian API producer basket down {0:N1}% in 30 days" -f [math]::Abs($apiBasket)))
        }
    }

    if ($null -ne $formulatorBasket) {
        if ($formulatorBasket -ge 5) {
            $score += 20
            [void]$reasons.Add(("Indian formulator basket up {0:N1}% in 30 days: demand proxy positive" -f $formulatorBasket))
        } elseif ($formulatorBasket -le -5) {
            $score -= 10
            [void]$reasons.Add(("Indian formulator basket down {0:N1}% in 30 days: demand proxy soft" -f [math]::Abs($formulatorBasket)))
        }
    }

    foreach ($q in $QuoteSignals) {
        if ($q.Signal -eq "PRICE_UP") {
            $score += 15
            [void]$reasons.Add(("Your {0} quote up {1:N1}%" -f $q.API, $q.PctChange))
        } elseif ($q.Signal -eq "PRICE_DOWN") {
            $score -= 10
            [void]$reasons.Add(("Your {0} quote down {1:N1}%" -f $q.API, [math]::Abs([double]$q.PctChange)))
        }
    }

    if ($score -gt 100) { $score = 100 }
    if ($score -lt -100) { $score = -100 }

    if ($score -ge 50) {
        $signal = "RAISE_INDIA_QUOTES"
        $confidence = "HIGH"
        $action = "Quote firm prices to Indian buyers; avoid long validity and add escalation for replacement cost."
    } elseif ($score -ge 20) {
        $signal = "INDIA_DEMAND_FIRM"
        $confidence = "MEDIUM"
        $action = "Follow up formulators and keep offers tight; do not discount fast-moving APIs."
    } elseif ($score -le -20) {
        $signal = "INDIA_DEMAND_SOFT"
        $confidence = "MEDIUM"
        $action = "Prioritize confirmed orders, protect credit terms, and negotiate harder on purchases."
    } else {
        $signal = "INDIA_NEUTRAL"
        $confidence = "LOW"
        $action = "Normal Indian market discipline."
    }

    $reason = "No strong Indian API demand/price pressure detected."
    if ($reasons.Count -gt 0) {
        $reason = $reasons -join "; "
    }

    [pscustomobject]@{
        Signal = $signal
        Confidence = $confidence
        Score = $score
        Season = $season
        ApiProducerBasketPct30d = if ($null -eq $apiBasket) { $null } else { [math]::Round($apiBasket, 2) }
        FormulatorBasketPct30d = if ($null -eq $formulatorBasket) { $null } else { [math]::Round($formulatorBasket, 2) }
        QuoteSignals = $QuoteSignals
        Reason = $reason
        Action = $action
    }
}

function New-ChinaImportSignal {
    param(
        [hashtable]$ApiCase,
        [hashtable]$BySymbol,
        [object]$Shortage
    )

    $score = 0
    $reasons = [System.Collections.Generic.List[string]]::new()
    $details = [ordered]@{}

    $usdInr = Get-SignalValue $BySymbol "USDINR" "Pct30d"
    $usdCny = Get-SignalValue $BySymbol "USDCNY" "Pct30d"
    $corn = Get-SignalValue $BySymbol "ZC=F" "Pct30d"
    $crude = Get-SignalValue $BySymbol "CL=F" "Pct30d"
    $gas = Get-SignalValue $BySymbol "NG=F" "Pct30d"

    $chinaStockChanges = @()
    foreach ($sym in @("1093.HK", "600079.SS", "600812.SS")) {
        $value = Get-SignalValue $BySymbol $sym "Pct30d"
        if ($null -ne $value) {
            $chinaStockChanges += [double]$value
        }
    }
    $stockBasket = $null
    if ($chinaStockChanges.Count -gt 0) {
        $stockBasket = ($chinaStockChanges | Measure-Object -Average).Average
    }

    $energyValues = @()
    if ($null -ne $crude) { $energyValues += [double]$crude }
    if ($null -ne $gas) { $energyValues += [double]$gas }
    $energy = $null
    if ($energyValues.Count -gt 0) {
        $energy = ($energyValues | Measure-Object -Average).Average
    }

    if ($null -ne $usdInr) {
        $details["USDINR_30d_pct"] = [math]::Round([double]$usdInr, 2)
        if ($usdInr -ge 1.5) {
            $score += 20
            [void]$reasons.Add(("USD/INR up {0:N1}%, landed INR cost rising" -f $usdInr))
        } elseif ($usdInr -le -1.5) {
            $score -= 15
            [void]$reasons.Add(("USD/INR down {0:N1}%, rupee strength helps imports" -f [math]::Abs($usdInr)))
        }
    }

    if ($null -ne $usdCny) {
        $details["USDCNY_30d_pct"] = [math]::Round([double]$usdCny, 2)
        if ($usdCny -le -1.0) {
            $score += 10
            [void]$reasons.Add("USD/CNY falling: CNY strength can push China supplier quotes higher")
        } elseif ($usdCny -ge 1.0) {
            $score -= 8
            [void]$reasons.Add("USD/CNY rising: CNY weakness can soften USD supplier quotes")
        }
    }

    if ($null -ne $corn) {
        $details["Corn_30d_pct"] = [math]::Round([double]$corn, 2)
        $weight = [double]$ApiCase.FermentationWeight
        if ($corn -ge 5) {
            $points = [int][math]::Round(15 * $weight)
            $score += $points
            [void]$reasons.Add(("Corn/feedstock up {0:N1}%, fermentation cost pressure ahead" -f $corn))
        } elseif ($corn -le -5) {
            $points = [int][math]::Round(10 * $weight)
            $score -= $points
            [void]$reasons.Add("Corn/feedstock falling, fermentation cost pressure easing")
        }
    }

    if ($null -ne $energy) {
        $details["EnergyBasket_30d_pct"] = [math]::Round([double]$energy, 2)
        if ($energy -ge 8) {
            $score += 10
            [void]$reasons.Add(("Energy basket up {0:N1}%, China production cost pressure rising" -f $energy))
        } elseif ($energy -le -8) {
            $score -= 8
            [void]$reasons.Add("Energy costs easing for China producers")
        }
    }

    if ($null -ne $stockBasket) {
        $details["ChinaPharmaBasket_30d_pct"] = [math]::Round([double]$stockBasket, 2)
        if ($stockBasket -ge 5) {
            $score += 8
            [void]$reasons.Add(("China pharma/API stock basket up {0:N1}%, supplier pricing power improving" -f $stockBasket))
        } elseif ($stockBasket -le -5) {
            $score -= 6
            [void]$reasons.Add("China pharma/API stock basket weak, supplier pricing power softer")
        }
    }

    if ($Shortage.Status -eq "OK") {
        $details["FDA_current_shortage_records"] = $Shortage.Current
        if ([int]$Shortage.Current -ge 150) {
            $score += 5
            [void]$reasons.Add(("FDA current shortage records high: {0}" -f $Shortage.Current))
        }
    }

    if ($score -gt 100) { $score = 100 }
    if ($score -lt -100) { $score = -100 }

    if ($score -ge 60) {
        $signal = "BUY_CHINA_STOCK_NOW"
        $confidence = "HIGH"
        $action = "Lock 45-60 days inventory with Chinese suppliers and recheck customer quote validity."
    } elseif ($score -ge 25) {
        $signal = "WATCH_CLOSELY"
        $confidence = "MEDIUM"
        $action = "Ask suppliers for firm quotes, validity, shipment date, and payment terms today."
    } elseif ($score -le -30) {
        $signal = "WAIT_OR_BUY_LIGHT"
        $confidence = "MEDIUM"
        $action = "Buy only against confirmed customer orders; avoid heavy speculative inventory."
    } else {
        $signal = "HOLD"
        $confidence = "LOW"
        $action = "No urgent China procurement action; continue normal buying discipline."
    }

    $reason = "No strong China import pressure detected."
    if ($reasons.Count -gt 0) {
        $reason = $reasons -join "; "
    }

    [pscustomobject]@{
        HSCode = $ApiCase.HSCode
        APIGroup = $ApiCase.APIGroup
        Signal = $signal
        Score = $score
        Confidence = $confidence
        Reason = $reason
        RecommendedAction = $action
        Details = $details
    }
}

function Write-HtmlReport {
    param(
        [array]$Signals,
        [array]$MarketRows,
        [object]$Shortage,
        [object]$IndiaSignal,
        [string]$Path
    )

    $generated = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    $signalRows = foreach ($s in $Signals) {
        $color = switch ($s.Signal) {
            "BUY_CHINA_STOCK_NOW" { "#d9534f" }
            "WATCH_CLOSELY" { "#f0ad4e" }
            "WAIT_OR_BUY_LIGHT" { "#5bc0de" }
            default { "#5cb85c" }
        }
        "<tr><td><strong style='color:$color'>$($s.Signal)</strong></td><td>$($s.Confidence)</td><td>$($s.Score)</td><td>$($s.HSCode)</td><td>$($s.APIGroup)</td><td>$($s.RecommendedAction)</td><td>$($s.Reason)</td></tr>"
    }

    $marketRows = foreach ($m in $MarketRows) {
        $pct = if ($null -eq $m.Pct30d) { "NA" } else { "{0:N2}%" -f [double]$m.Pct30d }
        $current = if ($null -eq $m.Current) { "NA" } else { $m.Current }
        "<tr><td>$($m.Symbol)</td><td>$($m.Name)</td><td>$current</td><td>$pct</td><td>$($m.Source)</td><td>$($m.Status)</td></tr>"
    }

    $quoteRows = foreach ($q in @($IndiaSignal.QuoteSignals)) {
        $pct = if ($null -eq $q.PctChange) { "NA" } else { "{0:N2}%" -f [double]$q.PctChange }
        "<tr><td>$($q.API)</td><td>$($q.Signal)</td><td>$($q.CurrentPrice)</td><td>$pct</td><td>$($q.Unit)</td><td>$($q.Side)</td><td>$($q.Action)</td></tr>"
    }
    if (-not $quoteRows) {
        $quoteRows = "<tr><td colspan='7'>No quote history yet. Add rows to data/api_price_quotes.csv.</td></tr>"
    }

    $html = @"
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Siddharth Global - Live China Import Monitor</title>
  <style>
    body { font-family: Segoe UI, Arial, sans-serif; margin: 24px; color: #1f2933; }
    h1 { margin-bottom: 0; }
    .sub { color: #667085; margin-top: 6px; }
    table { border-collapse: collapse; width: 100%; margin-top: 18px; }
    th, td { border: 1px solid #d0d5dd; padding: 8px; text-align: left; vertical-align: top; }
    th { background: #1f3a5f; color: white; }
    .note { background: #f8fafc; border-left: 4px solid #1f3a5f; padding: 12px; margin-top: 18px; }
  </style>
</head>
<body>
  <h1>Siddharth Global - Live China Import Monitor</h1>
  <div class="sub">Generated $generated IST</div>
  <div class="note">
    This is a leading-indicator screen. It does not wait for supplier quotes to rise;
    it watches FX, feedstock, energy, China pharma proxies, and shortage pressure.
  </div>
  <h2>Procurement Signals</h2>
  <table>
    <tr><th>Signal</th><th>Confidence</th><th>Score</th><th>HS Code</th><th>API Group</th><th>Action</th><th>Reason</th></tr>
    $($signalRows -join "`n")
  </table>
  <h2>Indian API Demand and Price Signal</h2>
  <div class="note">
    <strong>$($IndiaSignal.Signal)</strong> ($($IndiaSignal.Confidence), score $($IndiaSignal.Score))<br>
    Season: $($IndiaSignal.Season.SeasonName)<br>
    Action: $($IndiaSignal.Action)<br>
    Reason: $($IndiaSignal.Reason)
  </div>
  <table>
    <tr><th>API</th><th>Quote Signal</th><th>Latest Price</th><th>Change</th><th>Unit</th><th>Side</th><th>Action</th></tr>
    $($quoteRows -join "`n")
  </table>
  <h2>Live Data Pulled</h2>
  <table>
    <tr><th>Symbol</th><th>Name</th><th>Current</th><th>30d Change</th><th>Source</th><th>Status</th></tr>
    $($marketRows -join "`n")
  </table>
  <p class="sub">FDA shortage records: $($Shortage.Current) | Status: $($Shortage.Status)</p>
</body>
</html>
"@
    Set-Content -Path $Path -Value $html -Encoding UTF8
}

function ConvertTo-HtmlText {
    param([object]$Value)

    if ($null -eq $Value) {
        return "NA"
    }
    [System.Net.WebUtility]::HtmlEncode([string]$Value)
}

function Format-Pct {
    param([object]$Value)

    if ($null -eq $Value) {
        return "NA"
    }
    "{0:N2}%" -f [double]$Value
}

function Get-SignalRank {
    param([string]$Signal)

    switch ($Signal) {
        "BUY_CHINA_STOCK_NOW" { 4; break }
        "RAISE_CUSTOMER_QUOTES" { 4; break }
        "WATCH_CLOSELY" { 3; break }
        "WAIT_OR_BUY_LIGHT" { 2; break }
        default { 1 }
    }
}

function New-TelegramAlertText {
    param(
        [array]$Signals,
        [array]$MarketRows,
        [object]$Shortage,
        [object]$IndiaSignal,
        [string]$HtmlPath
    )

    $topSignal = $Signals |
        Sort-Object -Property @{ Expression = { Get-SignalRank $_.Signal }; Descending = $true },
                              @{ Expression = { [math]::Abs([int]$_.Score) }; Descending = $true } |
        Select-Object -First 1

    $generated = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    $lines = [System.Collections.Generic.List[string]]::new()
    [void]$lines.Add("<b>Siddharth Global - China Import Alert</b>")
    [void]$lines.Add("Generated: $(ConvertTo-HtmlText $generated) IST")
    [void]$lines.Add("")
    [void]$lines.Add("<b>Overall Signal</b>")
    [void]$lines.Add("$(ConvertTo-HtmlText $topSignal.Signal) | $(ConvertTo-HtmlText $topSignal.Confidence) | Score $($topSignal.Score)")
    [void]$lines.Add("Action: $(ConvertTo-HtmlText $topSignal.RecommendedAction)")
    [void]$lines.Add("")
    [void]$lines.Add("<b>API Groups</b>")

    foreach ($s in $Signals) {
        [void]$lines.Add(
            "$(ConvertTo-HtmlText $s.HSCode) - $(ConvertTo-HtmlText $s.APIGroup): " +
            "<b>$(ConvertTo-HtmlText $s.Signal)</b> ($($s.Score))"
        )
    }

    [void]$lines.Add("")
    [void]$lines.Add("<b>Key Drivers</b>")
    foreach ($symbol in @("USDINR", "USDCNY", "ZC=F", "CL=F", "NG=F")) {
        $row = $MarketRows | Where-Object { $_.Symbol -eq $symbol } | Select-Object -First 1
        if ($row) {
            [void]$lines.Add(
                "- $(ConvertTo-HtmlText $row.Symbol): $(ConvertTo-HtmlText $row.Current) | 30d $(Format-Pct $row.Pct30d)"
            )
        }
    }

    if ($Shortage.Status -eq "OK") {
        [void]$lines.Add("- FDA shortage records: $(ConvertTo-HtmlText $Shortage.Current)")
    }

    [void]$lines.Add("")
    [void]$lines.Add("<b>Indian API Demand / Price</b>")
    [void]$lines.Add("$(ConvertTo-HtmlText $IndiaSignal.Signal) | $(ConvertTo-HtmlText $IndiaSignal.Confidence) | Score $($IndiaSignal.Score)")
    [void]$lines.Add("Season: $(ConvertTo-HtmlText $IndiaSignal.Season.SeasonName)")
    if ($IndiaSignal.Season.HighDemand.Count -gt 0) {
        [void]$lines.Add("High demand: $(ConvertTo-HtmlText (($IndiaSignal.Season.HighDemand | ForEach-Object { (Get-Culture).TextInfo.ToTitleCase($_) }) -join ', '))")
    }
    [void]$lines.Add("API producer basket 30d: $(Format-Pct $IndiaSignal.ApiProducerBasketPct30d)")
    [void]$lines.Add("Formulator basket 30d: $(Format-Pct $IndiaSignal.FormulatorBasketPct30d)")
    [void]$lines.Add("Action: $(ConvertTo-HtmlText $IndiaSignal.Action)")

    if ($IndiaSignal.QuoteSignals.Count -gt 0) {
        [void]$lines.Add("")
        [void]$lines.Add("<b>Your API Quote Moves</b>")
        foreach ($q in @($IndiaSignal.QuoteSignals | Select-Object -First 5)) {
            [void]$lines.Add(
                "- $(ConvertTo-HtmlText $q.API): $(ConvertTo-HtmlText $q.Signal), " +
                "$(ConvertTo-HtmlText $q.CurrentPrice) $(ConvertTo-HtmlText $q.Unit), change $(Format-Pct $q.PctChange)"
            )
        }
    } else {
        [void]$lines.Add("API price quotes: add rows in data/api_price_quotes.csv to track real bulk price changes.")
    }

    [void]$lines.Add("")
    [void]$lines.Add("<b>Reason</b>")
    [void]$lines.Add((ConvertTo-HtmlText $topSignal.Reason))
    [void]$lines.Add("")
    [void]$lines.Add("Report saved: $(ConvertTo-HtmlText $HtmlPath)")

    ($lines -join "`n")
}

function Send-TelegramAlert {
    param(
        [array]$Signals,
        [array]$MarketRows,
        [object]$Shortage,
        [object]$IndiaSignal,
        [string]$HtmlPath
    )

    if (-not $TelegramBotToken -or -not $TelegramChatId) {
        Write-Host "[telegram] TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not set; skipping Telegram alert."
        return
    }

    $message = New-TelegramAlertText `
        -Signals $Signals `
        -MarketRows $MarketRows `
        -Shortage $Shortage `
        -IndiaSignal $IndiaSignal `
        -HtmlPath $HtmlPath

    if ($message.Length -gt 3900) {
        $message = $message.Substring(0, 3900) + "`n...truncated. Open the HTML report for full details."
    }

    $payload = @{
        chat_id = $TelegramChatId
        text = $message
        parse_mode = "HTML"
        disable_notification = [bool]$TelegramSilent
    } | ConvertTo-Json -Depth 4

    $url = "https://api.telegram.org/bot$TelegramBotToken/sendMessage"
    try {
        $response = Invoke-RestMethod `
            -Uri $url `
            -Method Post `
            -ContentType "application/json; charset=utf-8" `
            -Body $payload `
            -TimeoutSec 25

        if ($response.ok) {
            Write-Host "[telegram] Alert sent successfully."
        } else {
            Write-Host "[telegram] Telegram returned an unsuccessful response."
        }
    } catch {
        Write-Host ("[telegram] Send failed: {0}" -f $_.Exception.Message)
    }
}

function Invoke-LiveChinaMonitorOnce {
    Write-Host ""
    Write-Host "Siddharth Global - Live China Import Monitor"
    Write-Host ("Run time: {0} IST" -f (Get-Date).ToString("yyyy-MM-dd HH:mm:ss"))
    Write-Host ""

    $marketRows = @()

    try {
        $marketRows += Get-FrankfurterFxTrend
    } catch {
        Write-Host ("[warn] FX source failed: {0}" -f $_.Exception.Message)
    }

    foreach ($symbol in $YahooSeries.Keys) {
        try {
            $marketRows += Get-YahooMarketSeries -Symbol $symbol -Name $YahooSeries[$symbol]
        } catch {
            $marketRows += [pscustomobject]@{
                Source = "Yahoo Finance chart"
                Symbol = $symbol
                Name = $YahooSeries[$symbol]
                Current = $null
                Pct30d = $null
                Points = 0
                Status = "ERROR"
                Error = $_.Exception.Message
            }
            Write-Host ("[warn] {0} failed: {1}" -f $symbol, $_.Exception.Message)
        }
    }

    foreach ($symbol in $IndianSeries.Keys) {
        try {
            $marketRows += Get-YahooMarketSeries -Symbol $symbol -Name $IndianSeries[$symbol]
        } catch {
            $marketRows += [pscustomobject]@{
                Source = "Yahoo Finance chart"
                Symbol = $symbol
                Name = $IndianSeries[$symbol]
                Current = $null
                Pct30d = $null
                Points = 0
                Status = "ERROR"
                Error = $_.Exception.Message
            }
            Write-Host ("[warn] {0} failed: {1}" -f $symbol, $_.Exception.Message)
        }
    }

    $shortage = Get-FdaCurrentShortages
    $bySymbol = @{}
    foreach ($row in $marketRows) {
        if ($row.Status -eq "OK") {
            $bySymbol[$row.Symbol] = $row
        }
    }

    $signals = @()
    foreach ($case in $ApiGroups) {
        $signals += New-ChinaImportSignal -ApiCase $case -BySymbol $bySymbol -Shortage $shortage
    }

    $quoteSignals = @(Get-ApiQuoteSignals)
    $indiaSignal = Get-IndianMarketSignal -MarketRows $marketRows -QuoteSignals $quoteSignals

    foreach ($s in $signals) {
        Write-Host ("=" * 90)
        Write-Host ("{0} | {1} confidence | Score: {2}" -f $s.Signal, $s.Confidence, $s.Score)
        Write-Host ("API group : {0}" -f $s.APIGroup)
        Write-Host ("HS code   : {0}" -f $s.HSCode)
        Write-Host ("Reason    : {0}" -f $s.Reason)
        Write-Host ("Action    : {0}" -f $s.RecommendedAction)
    }

    Write-Host ("=" * 90)
    Write-Host ("INDIA MARKET: {0} | {1} confidence | Score: {2}" -f $indiaSignal.Signal, $indiaSignal.Confidence, $indiaSignal.Score)
    Write-Host ("Season      : {0}" -f $indiaSignal.Season.SeasonName)
    Write-Host ("Demand APIs : {0}" -f (($indiaSignal.Season.HighDemand | ForEach-Object { (Get-Culture).TextInfo.ToTitleCase($_) }) -join ", "))
    Write-Host ("Reason      : {0}" -f $indiaSignal.Reason)
    Write-Host ("Action      : {0}" -f $indiaSignal.Action)
    if ($quoteSignals.Count -gt 0) {
        Write-Host "Your API quote moves:"
        foreach ($q in $quoteSignals) {
            $pct = if ($null -eq $q.PctChange) { "NA" } else { "{0:N2}%" -f [double]$q.PctChange }
            Write-Host ("- {0}: {1}, {2} {3}, change {4}" -f $q.API, $q.Signal, $q.CurrentPrice, $q.Unit, $pct)
        }
    } else {
        Write-Host ("Your API quote moves: no quote rows yet. Add prices to {0}" -f $ApiQuotePath)
    }
    Write-Host ("=" * 90)
    Write-Host ""
    Write-Host "Live data pulled:"
    foreach ($m in $marketRows) {
        $pct = if ($null -eq $m.Pct30d) { "NA" } else { "{0:N2}%" -f [double]$m.Pct30d }
        $current = if ($null -eq $m.Current) { "NA" } else { $m.Current }
        Write-Host ("- {0,-12} {1,12}  30d {2,8}  {3}" -f $m.Symbol, $current, $pct, $m.Name)
    }
    Write-Host ("- {0,-12} {1,12}  {2}" -f $shortage.Symbol, $shortage.Current, $shortage.Name)

    $stamp = (Get-Date).ToString("yyyyMMdd_HHmmss")
    $jsonPath = Join-Path $DataDir "live_china_import_last.json"
    $archiveJsonPath = Join-Path $DataDir "live_china_import_$stamp.json"
    $htmlPath = Join-Path $ReportDir "live_china_import_$stamp.html"

    $result = [pscustomobject]@{
        GeneratedAtIST = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
        Signals = $signals
        IndiaSignal = $indiaSignal
        MarketRows = $marketRows
        Shortage = $shortage
    }
    $json = $result | ConvertTo-Json -Depth 8
    Set-Content -Path $jsonPath -Value $json -Encoding UTF8
    Set-Content -Path $archiveJsonPath -Value $json -Encoding UTF8
    Write-HtmlReport -Signals $signals -MarketRows $marketRows -Shortage $shortage -IndiaSignal $indiaSignal -Path $htmlPath

    Write-Host ""
    Write-Host ("Saved JSON : {0}" -f $jsonPath)
    Write-Host ("Saved HTML : {0}" -f $htmlPath)

    if ($TelegramRequested) {
        Send-TelegramAlert `
            -Signals $signals `
            -MarketRows $marketRows `
            -Shortage $shortage `
            -IndiaSignal $indiaSignal `
            -HtmlPath $htmlPath
    }

    [pscustomobject]@{
        JsonPath = $jsonPath
        HtmlPath = $htmlPath
        Signals = $signals
        IndiaSignal = $indiaSignal
        MarketRows = $marketRows
        Shortage = $shortage
    }
}

do {
    $null = Invoke-LiveChinaMonitorOnce
    if ($Loop) {
        Write-Host ""
        Write-Host ("Sleeping {0} minute(s). Press Ctrl+C to stop." -f $IntervalMinutes)
        Start-Sleep -Seconds ($IntervalMinutes * 60)
    }
} while ($Loop)
