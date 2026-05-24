import os
from dotenv import load_dotenv

load_dotenv()

# ─── Company Identity ─────────────────────────────────────────────────────────
COMPANY_NAME = os.getenv("COMPANY_NAME", "Siddharth Global")
COMPANY_CITY = os.getenv("COMPANY_CITY", "Mumbai")

# ─── Email ────────────────────────────────────────────────────────────────────
ALERT_EMAIL_TO   = os.getenv("ALERT_EMAIL_TO", "")
ALERT_EMAIL_FROM = os.getenv("ALERT_EMAIL_FROM", "")
SMTP_HOST        = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT        = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER        = os.getenv("SMTP_USER", "")
SMTP_PASS        = os.getenv("SMTP_PASS", "")

# ─── Webhooks ─────────────────────────────────────────────────────────────────
SLACK_WEBHOOK_URL = os.getenv("SLACK_WEBHOOK_URL", "")

# ─── Telegram ─────────────────────────────────────────────────────────────────
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID   = os.getenv("TELEGRAM_CHAT_ID",   "")
TELEGRAM_ENABLED   = os.getenv("TELEGRAM_ALERT_ENABLED", "0") == "1"

# ─── SMS / WhatsApp (Twilio) ──────────────────────────────────────────────────
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN  = os.getenv("TWILIO_AUTH_TOKEN",  "")
SMS_FROM           = os.getenv("SMS_FROM", "")          # Twilio phone number
SMS_TO             = os.getenv("SMS_TO",   "")          # Your mobile +91XXXXXXXXXX
WHATSAPP_FROM      = os.getenv("WHATSAPP_FROM", "")     # whatsapp:+14155238886 (sandbox)
WHATSAPP_TO        = os.getenv("WHATSAPP_TO",   "")     # whatsapp:+91XXXXXXXXXX

# ─── Detection ────────────────────────────────────────────────────────────────
SPIKE_Z_SCORE_THRESHOLD   = float(os.getenv("SPIKE_Z_SCORE_THRESHOLD", "1.5"))
INTRADAY_PRICE_ALERT_PCT  = float(os.getenv("INTRADAY_PRICE_ALERT_PCT", "3.0"))
INTRADAY_VOLUME_RATIO     = float(os.getenv("INTRADAY_VOLUME_RATIO",    "2.0"))
FORECAST_DAYS             = int(os.getenv("FORECAST_DAYS", "14"))
CHECK_INTERVAL_HOURS      = int(os.getenv("CHECK_INTERVAL_HOURS", "24"))

# ─── Antibiotic API stocks (upstream input cost leading indicators) ────────────
# China-based fermenters and Indian API majors. Their stock/ADR moves
# often lead raw-material and bulk-API price changes by 2–6 weeks.
CHEMICAL_STOCKS = {
    "CSPCY":        "CSPC Pharmaceutical – China antibiotic & API producer",
    "CIPLA.NS":     "Cipla – Indian API & formulation major",
    "SUNPHARMA.NS": "Sun Pharma – Indian API benchmark",
    "DRREDDY.NS":   "Dr. Reddy's – API exporter benchmark",
    "AUROPHARMA.NS":"Aurobindo – largest Indian antibiotic API exporter",
    "GRANULES.NS":  "Granules India – Amoxicillin / Paracetamol API",
}

# Sector ETFs — broader pharma/materials sentiment
CHEMICAL_ETFS = {
    "XPH":  "SPDR Pharmaceuticals ETF",
    "XLB":  "Materials Select Sector SPDR",
}

# Commodity futures now fetched via WorldBankFetcher (Yahoo Finance) — see fetchers/world_bank.py

# ─── Antibiotic UN Comtrade HS codes ─────────────────────────────────────────
ANTIBIOTIC_HS_CODES = {
    "294110": "Penicillins & derivatives (Amoxicillin, Ampicillin)",
    "294120": "Streptomycins & derivatives",
    "294130": "Tetracyclines & derivatives (Doxycycline)",
    "294150": "Erythromycin & derivatives (Azithromycin, Clarithromycin)",
    "294190": "Other antibiotics (Cephalosporins, Ciprofloxacin, Metronidazole)",
}

# ─── Antibiotic API names — used for FDA lead search ─────────────────────────
ANTIBIOTIC_SEARCH_TERMS = [
    "amoxicillin", "azithromycin", "cephalexin", "ceftriaxone",
    "ciprofloxacin", "doxycycline", "metronidazole", "ampicillin",
    "clarithromycin", "levofloxacin", "clindamycin",
]
