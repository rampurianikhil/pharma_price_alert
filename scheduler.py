"""
IST-aware scheduler for Siddharth Global.

Schedule (all times IST — Asia/Kolkata):

  06:30  Pre-market China/global check (lightweight)
  09:15  Market open — first intraday scan
  Every 15 min  09:15–15:30  Mon–Fri — intraday NSE speculation scan
  15:35  End-of-day full analysis + HTML report + email
  22:00  Overnight global check (China night session, US market)

Run:  python scheduler.py
"""
import sys
import os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.events import EVENT_JOB_ERROR, EVENT_JOB_MISSED
from pytz import timezone

import config
from main import run, run_intraday

IST = timezone("Asia/Kolkata")


def _pre_market_check():
    """
    6:30 AM IST — pull China/global signals before NSE opens.
    Lightweight: no leads, no report, just fetch + China signal.
    """
    print("\n[scheduler] 06:30 IST — Pre-market China/global check")
    from fetchers.world_bank import WorldBankFetcher
    from fetchers.china_signals import ChinaSignalFetcher
    from fetchers.fda_shortages import FDAShortagesFetcher
    from storage.database import init_db, save_price
    from analysis.china_procurement import generate_china_signal
    from storage.database import get_price_history

    init_db()
    price_histories = {}

    for fetcher in [WorldBankFetcher(), ChinaSignalFetcher(), FDAShortagesFetcher()]:
        records = fetcher.safe_fetch()
        for r in records:
            save_price(r.source, r.symbol, r.name, r.price, r.unit, r.recorded_at)
        for r in records:
            if r.symbol not in price_histories:
                h = get_price_history(r.source, r.symbol, days=90)
                if not h.empty:
                    price_histories[r.symbol] = h

    sig = generate_china_signal(price_histories)
    print(f"[pre-market] China signal: {sig.recommendation}  score={sig.score}/100")

    from alerts.notifier import send_whatsapp, _send_slack_raw
    msg = (
        f"*Siddharth Global — Pre-Market Brief*\n"
        f"China Import: *{sig.recommendation}* (score {sig.score}/100)\n"
        + (f"Holiday alert: {sig.upcoming_holiday} — order by {sig.holiday_deadline}\n"
           if sig.upcoming_holiday else "")
        + (f"Reasons: {sig.reasons_for[0][:100]}" if sig.reasons_for else "")
    )
    send_whatsapp(msg)
    _send_slack_raw(msg)


def _eod_run():
    print("\n[scheduler] 15:35 IST — End-of-day full analysis")
    run(open_report=False)


def _overnight_check():
    print("\n[scheduler] 22:00 IST — Overnight global check")
    _pre_market_check()


def _on_error(event):
    print(f"[scheduler] Job error in '{event.job_id}': {event.exception}")


def _on_missed(event):
    print(f"[scheduler] Job missed: '{event.job_id}'")


scheduler = BlockingScheduler(timezone=IST)
scheduler.add_listener(_on_error,  EVENT_JOB_ERROR)
scheduler.add_listener(_on_missed, EVENT_JOB_MISSED)

# ── Pre-market: 6:30 AM IST, Mon–Fri ─────────────────────────────────────────
scheduler.add_job(
    _pre_market_check,
    CronTrigger(day_of_week="mon-fri", hour=6, minute=30, timezone=IST),
    id="pre_market", name="Pre-market China check", max_instances=1,
)

# ── Intraday: every 15 min, 9:15–15:30 IST, Mon–Fri ─────────────────────────
# APScheduler cron: minute=15,30,45,0 covers :00,:15,:30,:45
# hour=9-15 ensures we only fire 9:xx–15:xx
# The 9:15 first tick fires at minute=15 within hour=9.
scheduler.add_job(
    run_intraday,
    CronTrigger(
        day_of_week="mon-fri",
        hour="9-15",
        minute="0,15,30,45",
        timezone=IST,
    ),
    id="intraday", name="NSE intraday scan (15 min)", max_instances=1,
    misfire_grace_time=120,   # if delayed ≤2 min, still run it
)

# ── EOD full report: 3:35 PM IST, Mon–Fri ────────────────────────────────────
scheduler.add_job(
    _eod_run,
    CronTrigger(day_of_week="mon-fri", hour=15, minute=35, timezone=IST),
    id="eod_report", name="EOD full analysis + report", max_instances=1,
)

# ── Overnight global check: 10:00 PM IST ─────────────────────────────────────
scheduler.add_job(
    _overnight_check,
    CronTrigger(hour=22, minute=0, timezone=IST),
    id="overnight", name="Overnight global check", max_instances=1,
)

if __name__ == "__main__":
    print("=" * 56)
    print("  Siddharth Global — Pharma Market Intelligence Scheduler")
    print("=" * 56)
    print("  IST Schedule:")
    print("    06:30  Pre-market China + global signals")
    print("    09:15–15:30  Intraday NSE scan every 15 min")
    print("    15:35  EOD full analysis + HTML report + email")
    print("    22:00  Overnight global check")
    print("  Press Ctrl+C to stop.")
    print()

    # Run pre-market check immediately on startup
    print("[startup] Running pre-market check now...")
    _pre_market_check()

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        print("\n[scheduler] Stopped.")
