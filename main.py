"""
Siddharth Global — Antibiotic API Market Intelligence Platform
==============================================================
Two run modes:

  run()           End-of-day full analysis (4 PM IST).
                  Fetches everything, generates HTML report, sends email.

  run_intraday()  Lightweight 15-minute intraday check (9:15–15:30 IST).
                  Fetches NSE stocks only, runs speculation detector,
                  sends SMS/WhatsApp/email if a significant move detected.
"""
import os
import sys
import webbrowser
from datetime import datetime
from pathlib import Path

# Force UTF-8 output on Windows to handle ₹, σ and other Unicode in print()
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).parent))

from storage.database import init_db, save_price, get_price_history
from fetchers.yahoo_finance import YahooFinanceFetcher
from fetchers.world_bank import WorldBankFetcher
from fetchers.fda_shortages import FDAShortagesFetcher
from fetchers.china_signals import ChinaSignalFetcher
from fetchers.india_market import IndiaMarketFetcher
from fetchers.fda_leads import fetch_antibiotic_leads, leads_to_csv
from analysis.spike_detector import detect_spikes, SpikeAlert
from analysis.forecaster import forecast_price
from analysis.trade_signals import generate_trade_signals
from analysis.china_procurement import generate_china_signal
from analysis.india_demand import get_current_demand_signal
from analysis.speculation_detector import detect_speculation
from analysis.supplier_intel import generate_supplier_actions
from analysis.api_price_tracker import generate_api_outlooks
from alerts.notifier import (send_all_alerts, send_intraday_alert, send_whatsapp,
                             send_telegram_report, send_telegram_intraday)
from reports.report_generator import generate_report
import config

# ── Fetcher registry (full daily run) ─────────────────────────────────────────
_DAILY_FETCHERS = [
    YahooFinanceFetcher(),
    WorldBankFetcher(),
    FDAShortagesFetcher(),
    ChinaSignalFetcher(),
]

# UN Comtrade is slow; enable with env var ENABLE_COMTRADE=1
if os.getenv("ENABLE_COMTRADE", "0") == "1":
    from fetchers.un_comtrade import UNComtradeFetcher
    _DAILY_FETCHERS.append(UNComtradeFetcher())

_INDIA_FETCHER = IndiaMarketFetcher()


# ─────────────────────────────────────────────────────────────────────────────
# INTRADAY RUN  (every 15 min, 9:15–15:30 IST, Mon–Fri)
# ─────────────────────────────────────────────────────────────────────────────

def run_intraday():
    now = datetime.now().strftime("%H:%M")
    print(f"\n[intraday] {now} — NSE scan starting...")

    init_db()

    # Fetch NSE snapshots
    records = _INDIA_FETCHER.safe_fetch()
    for r in records:
        save_price(r.source, r.symbol, r.name, r.price, r.unit, r.recorded_at)

    snapshots = _INDIA_FETCHER.last_snapshots
    if not snapshots:
        print("[intraday] No NSE data returned.")
        return

    # Run speculation detector
    spec_alerts = detect_speculation(snapshots)

    if not spec_alerts:
        print(f"[intraday] {now} — No significant moves detected.")
        return

    # Build alert message
    lines = [
        f"SIDDHARTH GLOBAL — INTRADAY ALERT [{now} IST]",
        "=" * 46,
        f"{len(spec_alerts)} signal(s) detected on NSE pharma stocks:",
        "",
    ]
    for a in spec_alerts:
        icon = "🔴" if a.severity == "HIGH" else "🟡"
        lines.append(f"{icon} [{a.severity}] {a.symbol}  {a.pct_change:+.1f}%  Vol×{a.volume_ratio:.1f}")
        lines.append(f"   Trigger    : {a.trigger}")
        lines.append(f"   What it means for YOU: {a.implication}")
        lines.append("")

    # Get demand context
    demand = get_current_demand_signal()
    lines += [
        f"Seasonal demand: {demand.season_name}",
        f"Peak APIs now  : {', '.join(demand.peak_demand).title() or 'None'}",
        "",
        "Reply STOP to unsubscribe.",
    ]

    subject = f"[NSE Alert] {len(spec_alerts)} pharma signal(s) — {now} IST"
    body    = "\n".join(lines)

    print(body)
    send_intraday_alert(subject, body)

    # WhatsApp: condensed headline only
    whatsapp_lines = [
        f"*Siddharth Global Alert* [{now} IST]",
        f"{len(spec_alerts)} NSE pharma signal(s):",
    ]
    for a in spec_alerts[:3]:  # max 3 in WA
        whatsapp_lines.append(
            f"• {a.symbol}: {a.pct_change:+.1f}%, Vol×{a.volume_ratio:.1f} ({a.severity})"
        )
    send_whatsapp("\n".join(whatsapp_lines))
    send_telegram_intraday(subject, body, spec_alerts=spec_alerts)

    print(f"[intraday] Done — {len(spec_alerts)} alert(s) sent.")


# ─────────────────────────────────────────────────────────────────────────────
# FULL DAILY RUN  (4:00 PM IST, or on demand)
# ─────────────────────────────────────────────────────────────────────────────

def run(open_report: bool = True):
    print("\n" + "=" * 60)
    print(f"  {config.COMPANY_NAME} — API Market Intelligence")
    print("=" * 60)

    init_db()

    # ── 1. Fetch all price data ───────────────────────────────────
    all_records = []

    # India NSE (intraday close)
    print(f"\n[fetch] india_nse")
    india_records = _INDIA_FETCHER.safe_fetch()
    all_records.extend(india_records)
    for r in india_records:
        save_price(r.source, r.symbol, r.name, r.price, r.unit, r.recorded_at)

    # Global fetchers
    for fetcher in _DAILY_FETCHERS:
        print(f"\n[fetch] {fetcher.source_name}")
        records = fetcher.safe_fetch()
        all_records.extend(records)
        for r in records:
            save_price(r.source, r.symbol, r.name, r.price, r.unit, r.recorded_at)

    print(f"\n[fetch] {len(all_records)} record(s) stored.")

    # ── 2. Spike detection ────────────────────────────────────────
    print("\n[analyze] Running spike detection...")
    spike_alerts: list[SpikeAlert] = []
    seen: set = set()

    for r in all_records:
        key = (r.source, r.symbol)
        if key in seen:
            continue
        seen.add(key)
        history = get_price_history(r.source, r.symbol, days=90)
        alert   = detect_spikes(history, r.symbol, r.name, r.source)
        if alert:
            spike_alerts.append(alert)
            print(f"  [SPIKE] {r.symbol:28s}  z={alert.z_score:.2f}  ({alert.severity})")

    # Forecast-based alerts
    print("\n[forecast] Running price forecasts...")
    forecast_alerts: list[SpikeAlert] = []
    already_alerted = {a.symbol for a in spike_alerts}

    for r in all_records:
        if r.symbol in already_alerted:
            continue
        history = get_price_history(r.source, r.symbol, days=60)
        if len(history) < 10:
            continue
        result = forecast_price(history)
        if result and result[1]:
            forecast_alerts.append(SpikeAlert(
                symbol=r.symbol, name=r.name,
                source=f"{r.source} (forecast)",
                current_price=r.price, mean_price=r.price, z_score=0.0,
                pct_change_7d=None, pct_change_30d=None, severity="warning",
                message=(f"{r.name} ({r.symbol}): forecast predicts >5% upward "
                         f"move in next {config.FORECAST_DAYS} days."),
            ))
            print(f"  [FORECAST] {r.symbol}: upward trend predicted")
            already_alerted.add(r.symbol)

    # ── 3. Trade signals ──────────────────────────────────────────
    print("\n[signals] Generating trade signals...")
    price_histories: dict = {}
    price_meta: dict      = {}

    for r in all_records:
        if r.symbol in price_histories:
            continue
        h = get_price_history(r.source, r.symbol, days=90)
        if not h.empty:
            price_histories[r.symbol] = h
            price_meta[r.symbol] = {"name": r.name, "source": r.source, "current": r.price}

    trade_signals = generate_trade_signals(price_histories, price_meta)
    for s in trade_signals:
        if s.signal != "HOLD":
            print(f"  [{s.signal:4s}] {s.symbol:28s}  {s.confidence}  {s.reason[:55]}")

    # ── 4. China procurement ──────────────────────────────────────
    print("\n[china] Generating China import procurement signal...")
    china_signal = generate_china_signal(price_histories)
    print(f"  [china] → {china_signal.recommendation}  score={china_signal.score}/100  {china_signal.urgency}")

    # ── 5. India demand + intraday speculation ────────────────────
    print("\n[india] Generating Indian market signals...")
    demand_signal  = get_current_demand_signal()
    spec_alerts    = detect_speculation(_INDIA_FETCHER.last_snapshots)
    print(f"  [india] Season: {demand_signal.season_name}")
    print(f"  [india] Peak APIs: {', '.join(demand_signal.peak_demand) or 'None'}")
    print(f"  [india] Speculation alerts: {len(spec_alerts)}")

    # ── 6. API price outlook + Supplier actions ───────────────────
    print("\n[api_price] Generating Azithromycin & Clarithromycin outlook...")
    api_outlooks = generate_api_outlooks(price_histories)
    for o in api_outlooks:
        print(f"  {o.api_name:20s}  {o.direction:8s}  ({o.confidence})  est {o.est_change_pct:+.0f}%")

    print("\n[suppliers] Generating supplier contact actions...")
    supplier_actions = generate_supplier_actions(china_signal, demand_signal.high_demand)
    for a in supplier_actions:
        print(f"  [{a.action:14s}] {a.short_name:25s}  {', '.join(a.apis)}")

    # ── 7. Lead generation ────────────────────────────────────────
    print("\n[leads] Fetching antibiotic buyer leads from FDA...")
    leads = fetch_antibiotic_leads(max_per_term=15)
    leads_dir = Path(__file__).parent / "data"
    leads_dir.mkdir(exist_ok=True)
    if leads:
        leads_to_csv(leads, str(leads_dir / "antibiotic_leads.csv"))

    # ── 8. Generate HTML report ───────────────────────────────────
    print("\n[report] Generating daily HTML report...")
    report_path = generate_report(
        signals=trade_signals,
        leads=leads,
        spike_count=len(spike_alerts) + len(forecast_alerts),
        china_signal=china_signal,
        demand_signal=demand_signal,
        spec_alerts=spec_alerts,
        snapshots=_INDIA_FETCHER.last_snapshots,
        supplier_actions=supplier_actions,
        api_outlooks=api_outlooks,
    )

    # ── 8. Send alerts ────────────────────────────────────────────
    all_alert_list = spike_alerts + forecast_alerts
    print(f"\n[summary]  Spikes:{len(spike_alerts)}  Forecasts:{len(forecast_alerts)}  "
          f"Trade signals:{len(trade_signals)}  Speculation:{len(spec_alerts)}  Leads:{len(leads)}")
    send_all_alerts(all_alert_list)

    # ── Telegram daily report ─────────────────────────────────────────────────
    print("\n[telegram] Sending daily report to Telegram...")
    send_telegram_report(
        china_signal     = china_signal,
        api_outlooks     = api_outlooks,
        supplier_actions = supplier_actions,
        demand_signal    = demand_signal,
        spec_alerts      = spec_alerts,
        spike_count      = len(spike_alerts) + len(forecast_alerts),
        leads_count      = len(leads),
        report_path      = report_path,
    )

    if open_report:
        webbrowser.open(f"file:///{report_path.replace(os.sep, '/')}")
        print(f"\n[report] Opened in browser: {report_path}")

    print("\n[done] Run complete.\n")
    return report_path


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "intraday":
        run_intraday()
    else:
        run()
