"""
Alert delivery: email (SMTP), Slack webhook, SMS/WhatsApp (Twilio), and Telegram Bot.
Configure via .env — see .env.example.
"""
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import List, Optional

import requests

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import config
from storage.database import log_alert

# Inline import avoids circular dependency at module load time
def _get_spike_alert_type():
    from analysis.spike_detector import SpikeAlert
    return SpikeAlert


def send_all_alerts(alerts: list):
    if not alerts:
        print("[alerts] No spikes or forecast warnings detected — no alerts sent.")
        return
    print(f"\n[alerts] Dispatching {len(alerts)} alert(s)...")
    _send_email(alerts)
    _send_slack(alerts)


def send_intraday_alert(subject: str, body: str):
    """Fast single-message alert for intraday speculation events."""
    _send_email_raw(subject, body)
    _send_slack_raw(body)
    _send_sms(body[:160])          # SMS is 160-char; send headline only


# ─── Email ────────────────────────────────────────────────────────────────────

def _send_email(alerts: list):
    if not config.SMTP_USER or not config.ALERT_EMAIL_TO:
        print("  [email] Skipped — SMTP_USER / ALERT_EMAIL_TO not set in .env")
        return

    subject = f"[Pharma Price Alert] {len(alerts)} signal(s) detected"
    body    = _build_email_body(alerts)

    msg = MIMEMultipart()
    msg["From"]    = config.ALERT_EMAIL_FROM or config.SMTP_USER
    msg["To"]      = config.ALERT_EMAIL_TO
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))

    try:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT) as server:
            server.ehlo()
            server.starttls()
            server.login(config.SMTP_USER, config.SMTP_PASS)
            server.sendmail(msg["From"], config.ALERT_EMAIL_TO, msg.as_string())
        print(f"  [email] Sent to {config.ALERT_EMAIL_TO}")
        for a in alerts:
            log_alert("email", a.symbol, a.message)
    except Exception as exc:
        print(f"  [email] Failed: {exc}")


def _build_email_body(alerts: list) -> str:
    lines = [
        "PHARMA CHEMICAL PRICE ALERT",
        "=" * 44,
        f"  {len(alerts)} price signal(s) detected",
        "",
    ]
    for a in alerts:
        tag = "[CRITICAL]" if a.severity == "critical" else "[WARNING] "
        lines += [
            f"{tag}  {a.name}",
            f"  Symbol   : {a.symbol}",
            f"  Source   : {a.source}",
            f"  Current  : {a.current_price:.4f}",
            f"  90d mean : {a.mean_price:.4f}",
            f"  Z-score  : {a.z_score:.2f}",
        ]
        if a.pct_change_7d is not None:
            lines.append(f"  7d chg   : {a.pct_change_7d:+.1f}%")
        if a.pct_change_30d is not None:
            lines.append(f"  30d chg  : {a.pct_change_30d:+.1f}%")
        lines.append("")

    lines += [
        "-" * 44,
        "Pharma Price Alert System — automated signal",
        "Adjust sensitivity via SPIKE_Z_SCORE_THRESHOLD in .env",
    ]
    return "\n".join(lines)


# ─── Slack ────────────────────────────────────────────────────────────────────

def _send_slack(alerts: list):
    if not config.SLACK_WEBHOOK_URL:
        print("  [slack] Skipped — SLACK_WEBHOOK_URL not set in .env")
        return

    blocks = [
        {
            "type": "header",
            "text": {"type": "plain_text", "text": f"Pharma Price Alert — {len(alerts)} Signal(s)"},
        }
    ]
    for a in alerts:
        icon = ":red_circle:" if a.severity == "critical" else ":large_yellow_circle:"
        text = f"{icon} *{a.name}* (`{a.symbol}`)\n"
        text += f"Z-score: `{a.z_score:.2f}` | Current: `{a.current_price:.2f}`"
        if a.pct_change_7d is not None:
            text += f" | 7d: `{a.pct_change_7d:+.1f}%`"
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": text}})

    try:
        resp = requests.post(config.SLACK_WEBHOOK_URL, json={"blocks": blocks}, timeout=10)
        resp.raise_for_status()
        print("  [slack] Alert sent")
        for a in alerts:
            log_alert("slack", a.symbol, a.message)
    except Exception as exc:
        print(f"  [slack] Failed: {exc}")


# ─── Raw message helpers (for intraday alerts) ────────────────────────────────

def _send_email_raw(subject: str, body: str):
    if not config.SMTP_USER or not config.ALERT_EMAIL_TO:
        return
    msg = MIMEMultipart()
    msg["From"]    = config.ALERT_EMAIL_FROM or config.SMTP_USER
    msg["To"]      = config.ALERT_EMAIL_TO
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))
    try:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT) as srv:
            srv.ehlo(); srv.starttls()
            srv.login(config.SMTP_USER, config.SMTP_PASS)
            srv.sendmail(msg["From"], config.ALERT_EMAIL_TO, msg.as_string())
        print(f"  [email] Intraday alert sent")
    except Exception as exc:
        print(f"  [email] Intraday send failed: {exc}")


def _send_slack_raw(text: str):
    if not config.SLACK_WEBHOOK_URL:
        return
    try:
        requests.post(config.SLACK_WEBHOOK_URL, json={"text": text}, timeout=10)
        print("  [slack] Intraday alert sent")
    except Exception as exc:
        print(f"  [slack] Intraday send failed: {exc}")


# ─── SMS via Twilio ───────────────────────────────────────────────────────────

def _send_sms(message: str):
    if not config.TWILIO_ACCOUNT_SID or not config.TWILIO_AUTH_TOKEN:
        print("  [sms] Skipped — Twilio not configured in .env")
        return
    if not config.SMS_TO or not config.SMS_FROM:
        print("  [sms] Skipped — SMS_TO / SMS_FROM not set in .env")
        return
    try:
        # Use Twilio REST API directly (no SDK required)
        url  = f"https://api.twilio.com/2010-04-01/Accounts/{config.TWILIO_ACCOUNT_SID}/Messages.json"
        data = {"To": config.SMS_TO, "From": config.SMS_FROM, "Body": message}
        resp = requests.post(
            url, data=data,
            auth=(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN),
            timeout=10
        )
        resp.raise_for_status()
        print(f"  [sms] Sent to {config.SMS_TO}")
    except Exception as exc:
        print(f"  [sms] Failed: {exc}")


# ─── Telegram Bot ─────────────────────────────────────────────────────────────

def _tg_api(method: str, **kwargs) -> bool:
    """Call any Telegram Bot API method. Returns True on success."""
    if not config.TELEGRAM_BOT_TOKEN or not config.TELEGRAM_CHAT_ID:
        return False
    url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/{method}"
    try:
        resp = requests.post(url, timeout=20, **kwargs)
        resp.raise_for_status()
        data = resp.json()
        if not data.get("ok"):
            print(f"  [telegram] API error: {data.get('description')}")
            return False
        return True
    except Exception as exc:
        print(f"  [telegram] {method} failed: {exc}")
        return False


def send_telegram_report(
    china_signal=None,
    api_outlooks=None,
    supplier_actions=None,
    demand_signal=None,
    spec_alerts=None,
    spike_count: int = 0,
    leads_count: int = 0,
    report_path: str = "",
):
    """
    Sends the full daily intelligence summary to Telegram:
      1. Rich HTML-formatted text message
      2. HTML report file attached as a document (downloadable)
    """
    if not config.TELEGRAM_ENABLED:
        print("  [telegram] Skipped — set TELEGRAM_ALERT_ENABLED=1 in .env")
        return
    if not config.TELEGRAM_BOT_TOKEN or not config.TELEGRAM_CHAT_ID:
        print("  [telegram] Skipped — TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set in .env")
        return

    from datetime import datetime
    today  = datetime.now().strftime("%d %b %Y")
    now_ts = datetime.now().strftime("%H:%M IST")

    lines = [
        f"🏭 <b>{config.COMPANY_NAME} — Daily API Report</b>",
        f"📅 {today}  |  {config.COMPANY_CITY}  |  {now_ts}",
        "",
    ]

    # ── China signal ──────────────────────────────────────────────────────────
    if china_signal:
        rec   = china_signal.recommendation
        score = china_signal.score
        urg   = china_signal.urgency
        if rec == "IMPORT NOW" and urg == "URGENT":
            rec_icon = "🔴"
        elif rec == "IMPORT NOW":
            rec_icon = "🟡"
        elif rec == "HOLD":
            rec_icon = "🟡"
        else:
            rec_icon = "🟢"

        lines += [
            "━━━━━━━━━━━━━━━━━━━━━━",
            f"🇨🇳 <b>CHINA IMPORT DECISION</b>",
            f"{rec_icon} <b>{rec}</b>  [{urg}]  Score: {score}/100",
        ]
        for r in china_signal.reasons_for[:3]:
            lines.append(f"  ✅ {r}")
        for r in china_signal.reasons_against[:2]:
            lines.append(f"  ⚠️ {r}")
        if china_signal.holiday_deadline:
            lines.append(f"  📆 Deadline: <b>{china_signal.holiday_deadline}</b>"
                         f" ({china_signal.upcoming_holiday})")
        if china_signal.currency_note:
            lines.append(f"  💱 {china_signal.currency_note}")

    # ── API price outlook ─────────────────────────────────────────────────────
    if api_outlooks:
        lines += ["", "━━━━━━━━━━━━━━━━━━━━━━",
                  "💊 <b>API PRICE OUTLOOK (next 2–4 weeks)</b>"]
        for o in api_outlooks:
            if o.direction == "RISING":
                arrow, icon = "📈", "🔴"
            elif o.direction == "FALLING":
                arrow, icon = "📉", "🟢"
            else:
                arrow, icon = "➡️", "⚪"
            lines.append(
                f"{icon} {arrow} <b>{o.api_name}</b> → "
                f"<b>{o.direction} ~{abs(o.est_change_pct):.0f}%</b>"
                f"  ({o.confidence} confidence)"
            )
            if o.suppliers:
                lines.append(f"   Suppliers: {', '.join(o.suppliers)}")
            if o.action:
                lines.append(f"   💡 {o.action}")

    # ── Supplier actions ──────────────────────────────────────────────────────
    if supplier_actions:
        lines += ["", "━━━━━━━━━━━━━━━━━━━━━━",
                  "📞 <b>SUPPLIER ACTIONS TODAY</b>"]
        for a in supplier_actions:
            if a.action == "CALL TODAY":
                icon = "🔴"
            elif a.action == "SEND INQUIRY":
                icon = "🟡"
            elif a.action == "MONITOR":
                icon = "🔵"
            else:
                icon = "⚪"
            tel_str = f"  {a.tel}" if a.tel else ""
            lines.append(f"{icon} <b>{a.action}</b>: {a.short_name}{tel_str}")
            lines.append(f"   APIs: {', '.join(a.apis)}")
            if a.risk_note:
                lines.append(f"   ⚠️ {a.risk_note}")

    # ── India / NSE ───────────────────────────────────────────────────────────
    if demand_signal:
        lines += ["", "━━━━━━━━━━━━━━━━━━━━━━",
                  "🇮🇳 <b>INDIAN MARKET</b>"]
        lines.append(f"🌡️ Season: <b>{demand_signal.season_name}</b>")
        if demand_signal.peak_demand:
            lines.append(f"📈 Peak demand: {', '.join(demand_signal.peak_demand).title()}")
        if demand_signal.action_note:
            lines.append(f"💡 {demand_signal.action_note}")

    if spec_alerts:
        lines.append(f"⚡ <b>{len(spec_alerts)} NSE speculation alert(s):</b>")
        for a in (spec_alerts or [])[:4]:
            icon = "🔴" if a.severity == "HIGH" else "🟡"
            lines.append(
                f"  {icon} {a.symbol}  {a.pct_change:+.1f}%  Vol×{a.volume_ratio:.1f}  — {a.trigger}"
            )

    # ── Summary footer ────────────────────────────────────────────────────────
    lines += [
        "",
        "━━━━━━━━━━━━━━━━━━━━━━",
        f"📊 Spikes: {spike_count}  |  "
        f"NSE Alerts: {len(spec_alerts or [])}  |  "
        f"Leads: {leads_count}",
        "📎 Full HTML report attached below.",
        "",
        f"🤖 <i>{config.COMPANY_NAME} API Intelligence</i>",
    ]

    message = "\n".join(lines)

    # 1. Send text message
    ok = _tg_api(
        "sendMessage",
        data={"chat_id": config.TELEGRAM_CHAT_ID,
              "text": message,
              "parse_mode": "HTML",
              "disable_web_page_preview": "true"},
    )
    if ok:
        print(f"  [telegram] Daily summary sent to chat {config.TELEGRAM_CHAT_ID}")
        log_alert("telegram", "daily_report", f"Daily report summary sent ({today})")
    else:
        print("  [telegram] Text message failed — skipping document upload")
        return

    # 2. Attach HTML report as a document
    if report_path and Path(report_path).exists():
        fname = Path(report_path).name
        caption = (
            f"📄 {config.COMPANY_NAME} — Full Report {today}\n"
            "Open in any browser to view the interactive report."
        )
        with open(report_path, "rb") as fh:
            ok2 = _tg_api(
                "sendDocument",
                data={"chat_id": config.TELEGRAM_CHAT_ID,
                      "caption": caption,
                      "parse_mode": "HTML"},
                files={"document": (fname, fh, "text/html")},
            )
        if ok2:
            print(f"  [telegram] HTML report ({fname}) attached successfully")
        else:
            print("  [telegram] Document upload failed (text message was sent)")
    else:
        print("  [telegram] No report file to attach")


def send_telegram_intraday(subject: str, body: str, spec_alerts=None):
    """
    Sends a compact intraday NSE speculation alert to Telegram.
    Called by run_intraday() alongside WhatsApp/SMS.
    """
    if not config.TELEGRAM_ENABLED:
        return
    if not config.TELEGRAM_BOT_TOKEN or not config.TELEGRAM_CHAT_ID:
        return

    from datetime import datetime
    now_ts = datetime.now().strftime("%H:%M IST")

    lines = [
        f"⚡ <b>{config.COMPANY_NAME} — Intraday Alert</b>  [{now_ts}]",
        "",
    ]
    if spec_alerts:
        lines.append(f"<b>{len(spec_alerts)} NSE pharma signal(s):</b>")
        for a in spec_alerts:
            icon = "🔴" if a.severity == "HIGH" else "🟡"
            lines.append(
                f"{icon} <b>{a.symbol}</b>  {a.pct_change:+.1f}%  "
                f"Vol×{a.volume_ratio:.1f}  [{a.severity}]"
            )
            lines.append(f"   {a.trigger}")
            lines.append(f"   💡 {a.implication}")
    else:
        lines.append(body[:600])   # fallback: raw body text

    message = "\n".join(lines)
    ok = _tg_api(
        "sendMessage",
        data={"chat_id": config.TELEGRAM_CHAT_ID,
              "text": message,
              "parse_mode": "HTML",
              "disable_web_page_preview": "true"},
    )
    if ok:
        print(f"  [telegram] Intraday alert sent")


# ─── WhatsApp via Twilio Sandbox ──────────────────────────────────────────────

def send_whatsapp(message: str):
    """
    Sends a WhatsApp message via Twilio Sandbox.
    WHATSAPP_FROM must be 'whatsapp:+14155238886' (Twilio sandbox number).
    WHATSAPP_TO   must be 'whatsapp:+91XXXXXXXXXX' (your WhatsApp number).
    """
    if not config.TWILIO_ACCOUNT_SID or not config.TWILIO_AUTH_TOKEN:
        return
    if not config.WHATSAPP_TO or not config.WHATSAPP_FROM:
        return
    try:
        url  = f"https://api.twilio.com/2010-04-01/Accounts/{config.TWILIO_ACCOUNT_SID}/Messages.json"
        data = {"To": config.WHATSAPP_TO, "From": config.WHATSAPP_FROM, "Body": message}
        resp = requests.post(
            url, data=data,
            auth=(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN),
            timeout=10
        )
        resp.raise_for_status()
        print(f"  [whatsapp] Sent to {config.WHATSAPP_TO}")
    except Exception as exc:
        print(f"  [whatsapp] Failed: {exc}")
