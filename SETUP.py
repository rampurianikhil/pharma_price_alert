"""
Siddharth Global — First-Time Setup Wizard
==========================================
Run this once to configure your credentials and install everything.

  python SETUP.py
"""
import os
import sys
import subprocess
from pathlib import Path

ROOT = Path(__file__).parent
ENV  = ROOT / ".env"

DIVIDER = "=" * 56


def ask(prompt, default="", secret=False):
    if default:
        display_default = "****" if secret else default
        full_prompt = f"  {prompt} [{display_default}]: "
    else:
        full_prompt = f"  {prompt}: "

    try:
        val = input(full_prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        sys.exit(0)

    return val if val else default


def section(title):
    print(f"\n{DIVIDER}")
    print(f"  {title}")
    print(DIVIDER)


def install_packages():
    section("Step 1 of 4 — Installing Python packages")
    print("  This may take 2-5 minutes the first time...\n")
    req = ROOT / "requirements.txt"
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "-r", str(req), "--quiet"],
        capture_output=False
    )
    if result.returncode != 0:
        print("\n  [!] pip install failed. Try running manually:")
        print(f"      pip install -r {req}")
        sys.exit(1)
    print("\n  [OK] All packages installed.")


def collect_credentials():
    section("Step 2 of 4 — Your Email (for daily report + price alerts)")
    print("""
  The app will email you:
    - Every day at 3:35 PM IST: full market report
    - During market hours: if any stock spikes or falls sharply

  GMAIL USERS — you must use an App Password (not your normal Gmail password).
  To create one:
    1. Go to myaccount.google.com
    2. Search "App Passwords"
    3. Create one for "Mail"  → copy the 16-character password
""")

    email_to   = ask("Your email address (where to RECEIVE alerts)", "")
    smtp_user  = ask("Gmail address you want to SEND FROM (can be same)", email_to)
    smtp_pass  = ask("Gmail App Password (16 chars, no spaces)", secret=True)

    section("Step 3 of 4 — WhatsApp Alerts (optional but recommended)")
    print("""
  Get instant WhatsApp alerts when NSE pharma stocks move sharply.
  Uses Twilio (free trial = ~15 USD credit, enough for months).

  To set up Twilio WhatsApp:
    1. Sign up at twilio.com  (free)
    2. Go to Console > Messaging > Try WhatsApp
    3. Send the join code to +1-415-523-8886 on WhatsApp
    4. Copy your Account SID and Auth Token from twilio.com/console

  Press ENTER to skip WhatsApp for now (you can add it later in .env).
""")
    twilio_sid   = ask("Twilio Account SID  (starts with AC...)", "")
    twilio_token = ask("Twilio Auth Token", secret=True) if twilio_sid else ""
    wa_to        = ask("Your WhatsApp number  e.g. +919876543210", "") if twilio_sid else ""

    wa_from  = "whatsapp:+14155238886"  # Twilio sandbox (fixed)
    wa_to_fmt = f"whatsapp:{wa_to}" if wa_to and not wa_to.startswith("whatsapp:") else wa_to

    section("Step 4 of 4 — Sensitivity Settings")
    print("""
  These control how sensitive the alerts are:
    - Z-score threshold: 1.5 = moderate  (recommended)
                         1.0 = many alerts, 2.0 = only big moves
    - Intraday alert: fires when a stock moves this % in one day
""")
    z_thresh    = ask("Z-score threshold", "1.5")
    intra_pct   = ask("Intraday alert % (e.g. 3.0 = alert on 3% move)", "3.0")
    vol_ratio   = ask("Volume alert ratio (e.g. 2.0 = alert on 2x normal volume)", "2.0")

    return {
        "COMPANY_NAME":            "Siddharth Global",
        "COMPANY_CITY":            "Mumbai",
        "ALERT_EMAIL_TO":          email_to,
        "ALERT_EMAIL_FROM":        smtp_user,
        "SMTP_HOST":               "smtp.gmail.com",
        "SMTP_PORT":               "587",
        "SMTP_USER":               smtp_user,
        "SMTP_PASS":               smtp_pass,
        "SLACK_WEBHOOK_URL":       "",
        "TWILIO_ACCOUNT_SID":      twilio_sid,
        "TWILIO_AUTH_TOKEN":       twilio_token,
        "SMS_FROM":                "",
        "SMS_TO":                  "",
        "WHATSAPP_FROM":           wa_from if twilio_sid else "",
        "WHATSAPP_TO":             wa_to_fmt,
        "SPIKE_Z_SCORE_THRESHOLD": z_thresh,
        "INTRADAY_PRICE_ALERT_PCT":intra_pct,
        "INTRADAY_VOLUME_RATIO":   vol_ratio,
        "FORECAST_DAYS":           "14",
        "CHECK_INTERVAL_HOURS":    "24",
        "ENABLE_COMTRADE":         "0",
    }


def write_env(creds: dict):
    lines = []
    for key, val in creds.items():
        lines.append(f"{key}={val}")
    ENV.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n  [OK] Credentials saved to: {ENV}")
    print("  (You can edit this file anytime to change settings.)\n")


def run_test():
    section("Testing — Fetching live data now...")
    print("  Checking World Bank commodity prices and FDA shortages...\n")
    test_script = """
import sys, os
sys.path.insert(0, r'{root}')
os.chdir(r'{root}')
from storage.database import init_db
from fetchers.world_bank import WorldBankFetcher
from fetchers.fda_shortages import FDAShortagesFetcher
init_db()
print("[test] World Bank:")
r1 = WorldBankFetcher().safe_fetch()
print(f"  Got {{len(r1)}} record(s)")
print("[test] FDA Shortages:")
r2 = FDAShortagesFetcher().safe_fetch()
print(f"  Got {{len(r2)}} record(s)")
if r1 or r2:
    print("\\n[test] PASS — data fetching works!")
else:
    print("\\n[test] WARNING — no data returned (check internet connection)")
""".format(root=str(ROOT).replace("\\", "\\\\"))

    result = subprocess.run([sys.executable, "-c", test_script], capture_output=False)
    return result.returncode == 0


def print_final_instructions():
    print(f"""
{DIVIDER}
  SETUP COMPLETE
{DIVIDER}

  Your project is at:
  {ROOT}

  HOW TO RUN
  ----------

  Option A — Run ONCE right now (opens report in browser):
    1. Open Command Prompt
    2. Type:  cd "{ROOT}"
    3. Type:  python main.py
    4. Wait ~2 minutes, your daily report will open in Chrome/Edge

  Option B — Keep running ALL DAY (recommended):
    1. Open Command Prompt
    2. Type:  cd "{ROOT}"
    3. Type:  python scheduler.py
    4. Leave that window open
       It will:
         - Send you a WhatsApp at 6:30 AM before market opens
         - Check NSE every 15 minutes, alert you if something moves
         - Email you a full report at 3:35 PM after market closes
         - Check China/global again at 10 PM

  TO STOP:   Press Ctrl+C in the Command Prompt window

  TO CHANGE SETTINGS:
    - Open the file:  {ROOT}\\.env
    - Change any value and save
    - Restart the app

  QUICK COMMANDS:
    python main.py             → Full daily report (opens in browser)
    python main.py intraday    → One NSE scan right now
    python scheduler.py        → Full-day auto mode

{DIVIDER}
""")


def main():
    print(f"""
{DIVIDER}
  Siddharth Global — Pharma API Market Intelligence
  First-Time Setup Wizard
{DIVIDER}

  This will:
    1. Install required Python packages (once)
    2. Ask for your email + WhatsApp details
    3. Save credentials securely to a .env file
    4. Run a quick test to confirm everything works
    5. Show you exactly how to start the app
""")
    input("  Press ENTER to begin...")

    install_packages()
    creds = collect_credentials()
    write_env(creds)
    success = run_test()

    if success:
        print_final_instructions()
    else:
        print("\n  [!] Test had issues — but setup is saved.")
        print(f"  Edit {ENV} if needed, then run:  python main.py")


if __name__ == "__main__":
    main()
