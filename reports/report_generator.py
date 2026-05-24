"""
Generates the daily HTML market intelligence report for Siddharth Global.
Sections:
  1. China Import Decision (procurement score + reasons)
  2. Supplier Contact Board (who to call today based on signal)
  3. Indian Market — Season + NSE snapshot + speculation alerts
  4. Global trade signals (BUY/SELL/HOLD)
  5. Buyer leads table
"""
import os
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

import config
from analysis.trade_signals import TradeSignal
from analysis.china_procurement import ChinaProcurementSignal
from analysis.india_demand import DemandSignal
from analysis.speculation_detector import SpeculationAlert
from analysis.supplier_intel import SupplierAction, get_api_summary
from analysis.api_price_tracker import APIPriceOutlook
from fetchers.india_market import IntradaySnapshot
from fetchers.fda_leads import BuyerLead

REPORT_DIR = Path(__file__).parent

_SIGNAL_COLOR = {
    "BUY":  ("#d4edda", "#155724", "&#8593; BUY"),
    "SELL": ("#f8d7da", "#721c24", "&#8595; SELL"),
    "HOLD": ("#fff3cd", "#856404", "&#8211; HOLD"),
}
_CONF_BADGE = {"HIGH": "badge-danger", "MEDIUM": "badge-warning", "LOW": "badge-secondary"}
_PROC_COLOR = {
    "IMPORT NOW": ("#d4edda", "#155724"),
    "HOLD":       ("#fff3cd", "#856404"),
    "WAIT":       ("#f8d7da", "#721c24"),
}
_URGENCY_BADGE = {"URGENT": "badge-danger", "NORMAL": "badge-success", "LOW": "badge-secondary"}
_DEMAND_BAR = {5: "#dc3545", 4: "#fd7e14", 3: "#ffc107", 2: "#6c757d", 1: "#adb5bd"}


def generate_report(
    signals: List[TradeSignal],
    leads: List[BuyerLead],
    spike_count: int = 0,
    china_signal: Optional[ChinaProcurementSignal] = None,
    demand_signal: Optional[DemandSignal] = None,
    spec_alerts: Optional[List[SpeculationAlert]] = None,
    snapshots: Optional[List[IntradaySnapshot]] = None,
    supplier_actions: Optional[List[SupplierAction]] = None,
    api_outlooks: Optional[List[APIPriceOutlook]] = None,
) -> str:
    spec_alerts      = spec_alerts      or []
    snapshots        = snapshots        or []
    supplier_actions = supplier_actions or []
    api_outlooks     = api_outlooks     or []

    today = datetime.now().strftime("%Y-%m-%d")
    ts    = datetime.now().strftime("%Y-%m-%d %H:%M IST")
    fname = REPORT_DIR / f"daily_{today.replace('-', '')}.html"

    buy_cnt  = sum(1 for s in signals if s.signal == "BUY")
    sell_cnt = sum(1 for s in signals if s.signal == "SELL")

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{config.COMPANY_NAME} — API Intelligence {today}</title>
  <link rel="stylesheet"
        href="https://cdn.jsdelivr.net/npm/bootstrap@4.6.2/dist/css/bootstrap.min.css">
  <style>
    body          {{ font-family:'Segoe UI',sans-serif; background:#f0f2f5; font-size:.93rem; }}
    .navbar       {{ background:#1a3a5c !important; }}
    .card         {{ border-radius:10px; box-shadow:0 2px 10px rgba(0,0,0,.07); margin-bottom:1.2rem; }}
    .sec-title    {{ font-size:1rem; font-weight:700; color:#1a3a5c;
                     border-bottom:2px solid #1a3a5c; padding-bottom:3px; margin-bottom:10px; }}
    .stat-card    {{ border-left:5px solid #1a3a5c; }}
    .china-card   {{ border:3px solid #c00; }}
    .india-card   {{ border:3px solid #ff7b00; }}
    .proc-meter   {{ height:20px; border-radius:6px; background:#e9ecef; overflow:hidden; }}
    .proc-fill    {{ height:100%; border-radius:6px; }}
    .demand-bar   {{ height:12px; border-radius:3px; display:inline-block; }}
    .spec-high    {{ background:#f8d7da; border-left:4px solid #dc3545; padding:6px 10px; margin-bottom:6px; border-radius:4px; }}
    .spec-medium  {{ background:#fff3cd; border-left:4px solid #ffc107; padding:6px 10px; margin-bottom:6px; border-radius:4px; }}
    .nse-up       {{ color:#155724; font-weight:600; }}
    .nse-down     {{ color:#721c24; font-weight:600; }}
    .nse-flat     {{ color:#6c757d; }}
    th            {{ white-space:nowrap; font-size:.85rem; }}
    td            {{ font-size:.85rem; vertical-align:middle !important; }}
    .no-print     {{ }}
    @media print {{
      .no-print   {{ display:none !important; }}
      body        {{ background:#fff; font-size:.82rem; }}
      .card       {{ box-shadow:none; border:1px solid #ccc !important; break-inside:avoid; }}
      .navbar     {{ background:#1a3a5c !important; -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
      .proc-fill, [style*="background:"] {{ -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
    }}
  </style>
</head>
<body>
<nav class="navbar navbar-dark mb-3 px-3">
  <span class="navbar-brand font-weight-bold">
    {config.COMPANY_NAME} &nbsp;|&nbsp; Antibiotic API Intelligence &nbsp;|&nbsp; {config.COMPANY_CITY}
  </span>
  <span class="text-white-50 small mr-3">{ts}</span>
  <div class="no-print">
    <button onclick="window.print()"
            style="background:#28a745;color:#fff;border:none;padding:6px 14px;
                   border-radius:6px;font-weight:600;cursor:pointer;margin-right:6px;">
      &#128438; Save as PDF
    </button>
    <button onclick="copyReportPath()"
            style="background:#007bff;color:#fff;border:none;padding:6px 14px;
                   border-radius:6px;font-weight:600;cursor:pointer;"
            id="copyBtn">
      &#128203; Copy File Path
    </button>
  </div>
</nav>
<script>
function copyReportPath() {{
  var path = window.location.href;
  navigator.clipboard.writeText(path).then(function() {{
    var btn = document.getElementById('copyBtn');
    btn.innerText = 'Copied!';
    btn.style.background = '#28a745';
    setTimeout(function() {{
      btn.innerText = '📋 Copy File Path';
      btn.style.background = '#007bff';
    }}, 2000);
  }});
}}
</script>

<div class="container-fluid px-3">

  <!-- ── KPI Row ── -->
  <div class="row mb-3">
    {_kpi("BUY Signals",        buy_cnt,           "#28a745")}
    {_kpi("SELL Signals",       sell_cnt,          "#dc3545")}
    {_kpi("NSE Alerts Today",   len(spec_alerts),  "#fd7e14")}
    {_kpi("Buyer Leads",        len(leads),        "#007bff")}
  </div>

  <!-- ── China Import Decision ── -->
  {_china_card(china_signal)}

  <!-- ── API Price Outlook ── -->
  {_api_price_card(api_outlooks)}

  <!-- ── Supplier Contact Board ── -->
  {_supplier_card(supplier_actions, china_signal)}

  <!-- ── Indian Market ── -->
  {_india_card(demand_signal, spec_alerts, snapshots)}

  <!-- ── Global Trade Signals ── -->
  <div class="card">
    <div class="card-header"><span class="sec-title">Global Trade Signals — Buy Cheap / Sell High</span></div>
    <div class="card-body p-0">
      <table class="table table-hover mb-0">
        <thead class="thead-dark">
          <tr><th>Signal</th><th>Conf</th><th>Indicator</th><th>Current</th><th>30d Chg</th><th>Reasoning</th></tr>
        </thead>
        <tbody>{_signal_rows(signals)}</tbody>
      </table>
    </div>
  </div>

  <!-- ── Buyer Leads ── -->
  <div class="card">
    <div class="card-header d-flex justify-content-between align-items-center">
      <span class="sec-title mb-0">Potential Buyers — Companies with Antibiotic Approvals</span>
      <span class="badge badge-primary">{len(leads)}</span>
    </div>
    <div class="card-body p-0">
      <div style="max-height:380px;overflow-y:auto;">
        <table class="table table-sm mb-0">
          <thead class="thead-light">
            <tr><th>Company</th><th>Drug</th><th>API</th><th>App #</th><th>Date</th></tr>
          </thead>
          <tbody>{_lead_rows(leads)}</tbody>
        </table>
      </div>
    </div>
  </div>

  <p class="text-muted small mb-4">
    Data: Yahoo Finance · World Bank · UN Comtrade · openFDA · NSE (via yfinance).
    Signals are market intelligence — not financial advice.
    Generated by <strong>{config.COMPANY_NAME}</strong> at {ts}.
  </p>
</div>
</body>
</html>"""

    fname.write_text(html, encoding="utf-8")
    print(f"[report] Saved: {fname}")
    return str(fname)


# ─── China Procurement Card ───────────────────────────────────────────────────

def _china_card(sig: Optional[ChinaProcurementSignal]) -> str:
    if sig is None:
        return ""
    bg, fg   = _PROC_COLOR.get(sig.recommendation, ("#fff", "#000"))
    ub       = _URGENCY_BADGE.get(sig.urgency, "badge-secondary")
    score    = sig.score
    fill_c   = "#28a745" if score >= 60 else ("#ffc107" if score >= 40 else "#dc3545")

    for_li   = "".join(f"<li>&#10003; {r}</li>" for r in sig.reasons_for) \
               or "<li>No strong import factors today.</li>"
    against_li = "".join(f"<li>&#10007; {r}</li>" for r in sig.reasons_against) \
                 or "<li>No strong hold factors today.</li>"

    holiday_banner = ""
    if sig.upcoming_holiday and sig.holiday_deadline:
        holiday_banner = (
            f'<div class="alert alert-warning py-2 mb-0 mt-2">'
            f'<strong>&#128197; {sig.upcoming_holiday}</strong> — '
            f'order by <strong>{sig.holiday_deadline}</strong> '
            f'(includes 6-week sea freight to Mumbai).</div>'
        )

    currency = f'<span class="badge badge-info ml-2">{sig.currency_note}</span>' \
               if sig.currency_note else ""

    return f"""
  <div class="card china-card">
    <div class="card-header d-flex align-items-center" style="background:{bg};color:{fg};">
      <strong style="font-size:1.1rem;">&#127464;&#127475; China Import Decision</strong>
      <span class="ml-3" style="font-size:1.3rem;font-weight:900;">{sig.recommendation}</span>
      <span class="badge {ub} ml-2">{sig.urgency}</span>
      {currency}
      <span class="ml-auto small" style="color:{fg};">Score: {score}/100</span>
    </div>
    <div class="card-body">
      <div class="row">
        <div class="col-md-2 text-center">
          <div class="proc-meter"><div class="proc-fill" style="width:{score}%;background:{fill_c};"></div></div>
          <h2 style="color:{fill_c};">{score}<small style="font-size:.6rem;">/100</small></h2>
          <small class="text-muted">≥70 Import · 40 Hold · &lt;40 Wait</small>
        </div>
        <div class="col-md-5">
          <p class="font-weight-bold text-success mb-1">&#9650; Reasons to Import Now</p>
          <ul class="text-success pl-3" style="font-size:.85rem;">{for_li}</ul>
        </div>
        <div class="col-md-5">
          <p class="font-weight-bold text-danger mb-1">&#9660; Reasons to Hold / Wait</p>
          <ul class="text-danger pl-3" style="font-size:.85rem;">{against_li}</ul>
        </div>
      </div>
      {holiday_banner}
    </div>
  </div>"""


# ─── India Market Card ────────────────────────────────────────────────────────

def _india_card(
    demand: Optional[DemandSignal],
    spec_alerts: List[SpeculationAlert],
    snapshots: List[IntradaySnapshot],
) -> str:
    demand_html = ""
    if demand:
        bars = ""
        for api, level in sorted(
            {k: v for k, v in
             {**{a: 0 for a in demand.low_demand},
              **{a: 3 for a in demand.high_demand},
              **{a: 5 for a in demand.peak_demand}}.items()}.items()
        ):
            pass  # just use demand.nppa_snapshot keys for a cleaner table
        # Demand bar table
        from analysis.india_demand import _SEASONAL
        month_demand = _SEASONAL.get(demand.month, {})
        rows = ""
        for api, level in sorted(month_demand.items(), key=lambda x: -x[1]):
            color = _DEMAND_BAR.get(level, "#adb5bd")
            label = {5: "PEAK", 4: "HIGH", 3: "MED", 2: "LOW", 1: "VERY LOW"}.get(level, "")
            rows += (f"<tr><td><strong>{api.title()}</strong></td>"
                     f"<td><div class='demand-bar' style='width:{level*18}px;background:{color};'></div>"
                     f"&nbsp;<small style='color:{color};'>{label}</small></td></tr>")

        demand_html = f"""
        <div class="col-md-4">
          <p class="font-weight-bold mb-1">&#127820; Season: {demand.season_name}</p>
          <p class="text-muted small mb-2">{demand.season_description[:120]}</p>
          <table class="table table-sm table-borderless mb-1">{rows}</table>
          <div class="alert alert-info py-2 mt-1" style="font-size:.82rem;">
            <strong>Action:</strong> {demand.action_note}
          </div>
        </div>"""

    # Speculation alerts
    spec_html = ""
    if spec_alerts:
        items = ""
        for a in spec_alerts[:8]:
            cls = "spec-high" if a.severity == "HIGH" else "spec-medium"
            icon = "&#128308;" if a.severity == "HIGH" else "&#128992;"
            chg_color = "nse-up" if a.pct_change > 0 else "nse-down"
            items += f"""
            <div class="{cls}">
              {icon} <strong>{a.symbol}</strong>
              <span class="{chg_color}">{a.pct_change:+.1f}%</span>
              &nbsp;Vol&times;{a.volume_ratio:.1f} &nbsp;|&nbsp; {a.trigger}<br>
              <small class="text-muted"><em>{a.implication[:110]}</em></small>
            </div>"""
        spec_html = f"""
        <div class="col-md-4">
          <p class="font-weight-bold mb-1">&#9889; Intraday Speculation Alerts</p>
          {items}
        </div>"""
    else:
        spec_html = """
        <div class="col-md-4">
          <p class="font-weight-bold mb-1">&#9889; Intraday Speculation Alerts</p>
          <p class="text-muted small">No significant moves yet today.</p>
        </div>"""

    # NSE snapshot table
    snap_rows = ""
    if snapshots:
        for s in sorted(snapshots, key=lambda x: abs(x.pct_from_prev_close), reverse=True)[:12]:
            chg_cls = "nse-up" if s.pct_from_prev_close > 0 else ("nse-down" if s.pct_from_prev_close < 0 else "nse-flat")
            vol_cls = "text-danger font-weight-bold" if s.volume_ratio >= 2 else ""
            grp_badge = ('<span class="badge badge-warning">API</span>'
                         if s.group == "API_PRODUCER"
                         else '<span class="badge badge-info">Buyer</span>')
            snap_rows += f"""
            <tr>
              <td>{grp_badge} <strong>{s.symbol.replace('.NS','')}</strong></td>
              <td>&#8377;{s.current_price:.1f}</td>
              <td class="{chg_cls}">{s.pct_from_prev_close:+.1f}%</td>
              <td class="{vol_cls}">×{s.volume_ratio:.1f}</td>
              <td><small class="text-muted">{s.timestamp}</small></td>
            </tr>"""

    nse_html = f"""
        <div class="col-md-4">
          <p class="font-weight-bold mb-1">&#128200; NSE Pharma Snapshot</p>
          <div style="max-height:300px;overflow-y:auto;">
          <table class="table table-sm table-borderless mb-0">
            <thead><tr><th>Stock</th><th>Price</th><th>Chg</th><th>Vol</th><th>Time</th></tr></thead>
            <tbody>{snap_rows if snap_rows else '<tr><td colspan="5" class="text-muted">No intraday data yet.</td></tr>'}</tbody>
          </table>
          </div>
          <small class="text-muted">API = competitor/benchmark &nbsp;|&nbsp; Buyer = your customer</small>
        </div>"""

    return f"""
  <div class="card india-card">
    <div class="card-header" style="background:#fff3e0;">
      <span class="sec-title mb-0" style="color:#b34700;">&#127988; Indian Market Intelligence</span>
    </div>
    <div class="card-body">
      <div class="row">
        {demand_html}
        {spec_html}
        {nse_html}
      </div>
    </div>
  </div>"""


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _kpi(label: str, value: int, color: str) -> str:
    return f"""
    <div class="col-6 col-md-3 mb-2">
      <div class="card stat-card" style="border-left-color:{color};">
        <div class="card-body py-2">
          <h2 class="mb-0" style="color:{color};">{value}</h2>
          <div class="text-muted small">{label}</div>
        </div>
      </div>
    </div>"""


def _signal_rows(signals: List[TradeSignal]) -> str:
    if not signals:
        return ('<tr><td colspan="6" class="text-center text-muted py-3">'
                'Signals accumulate after a few daily runs.</td></tr>')
    rows = []
    for s in signals:
        bg, fg, lbl = _SIGNAL_COLOR.get(s.signal, ("#fff", "#000", s.signal))
        pct  = f"{s.price_pct_30d:+.1f}%" if s.price_pct_30d is not None else "—"
        bdge = _CONF_BADGE.get(s.confidence, "badge-secondary")
        rows.append(
            f'<tr>'
            f'<td><span style="background:{bg};color:{fg};padding:2px 7px;border-radius:4px;font-weight:700;">{lbl}</span></td>'
            f'<td><span class="badge {bdge}">{s.confidence}</span></td>'
            f'<td><small><strong>{s.symbol}</strong><br><span class="text-muted">{s.name[:50]}</span></small></td>'
            f'<td>{s.current_price:.3f}</td>'
            f'<td>{pct}</td>'
            f'<td><small>{s.reason[:85]}</small></td>'
            f'</tr>'
        )
    return "\n".join(rows)


def _lead_rows(leads: List[BuyerLead]) -> str:
    if not leads:
        return '<tr><td colspan="5" class="text-center text-muted">No leads yet.</td></tr>'
    return "\n".join(
        f'<tr><td><strong>{l.company_name}</strong></td>'
        f'<td>{l.drug_name or "—"}</td>'
        f'<td><span class="badge badge-info">{l.active_ingredient}</span></td>'
        f'<td><small class="text-muted">{l.application_number}</small></td>'
        f'<td><small>{l.approval_date or "—"}</small></td></tr>'
        for l in leads[:200]
    )


# ─── API Price Outlook ────────────────────────────────────────────────────────

_DIR_STYLE = {
    "RISING":  ("#f8d7da", "#721c24", "&#8679; RISING",  "#dc3545"),
    "FALLING": ("#d4edda", "#155724", "&#8681; FALLING", "#28a745"),
    "STABLE":  ("#fff3cd", "#856404", "&#8596; STABLE",  "#ffc107"),
}


def _api_price_card(outlooks: List[APIPriceOutlook]) -> str:
    if not outlooks:
        return ""

    cards = ""
    for o in outlooks:
        bg, fg, dir_lbl, bar_color = _DIR_STYLE.get(o.direction, _DIR_STYLE["STABLE"])
        conf_badge = {"HIGH": "badge-danger", "MEDIUM": "badge-warning",
                      "LOW": "badge-secondary"}.get(o.confidence, "badge-secondary")

        est = f"{o.est_change_pct:+.0f}%" if o.est_change_pct else "—"

        up_li   = "".join(f"<li>&#9650; {s}</li>" for s in o.signals_up)   or "<li>No upward signals.</li>"
        down_li = "".join(f"<li>&#9660; {s}</li>" for s in o.signals_down) or "<li>No downward signals.</li>"

        sup_badges = " ".join(
            f'<span class="badge badge-secondary">{s}</span>' for s in o.suppliers
        )

        cards += f"""
        <div class="col-md-6 mb-3">
          <div class="card h-100" style="border:2px solid {bar_color};">
            <div class="card-header d-flex align-items-center"
                 style="background:{bg};color:{fg};">
              <strong style="font-size:1.05rem;">&#128138; {o.api_name}</strong>
              <span class="ml-3" style="font-size:1.2rem;font-weight:900;">{dir_lbl}</span>
              <span class="badge {conf_badge} ml-2">{o.confidence}</span>
              <span class="ml-auto font-weight-bold">Est: {est} in 2–4 wks</span>
            </div>
            <div class="card-body py-2">

              <div class="alert py-2 mb-2"
                   style="background:{bg};color:{fg};font-size:.87rem;border:none;">
                <strong>Action:</strong> {o.action}
              </div>

              <div class="row">
                <div class="col-6">
                  <p class="font-weight-bold text-danger mb-1" style="font-size:.82rem;">
                    &#9650; Signals pushing price UP
                  </p>
                  <ul style="font-size:.78rem;color:#721c24;padding-left:16px;">{up_li}</ul>
                </div>
                <div class="col-6">
                  <p class="font-weight-bold text-success mb-1" style="font-size:.82rem;">
                    &#9660; Signals pushing price DOWN
                  </p>
                  <ul style="font-size:.78rem;color:#155724;padding-left:16px;">{down_li}</ul>
                </div>
              </div>

              <div class="mt-1">
                <small class="text-muted">Your suppliers: </small>{sup_badges}
              </div>
            </div>
          </div>
        </div>"""

    return f"""
  <div class="card mb-0" style="border:2px solid #6f42c1;">
    <div class="card-header" style="background:#6f42c1;color:#fff;">
      <strong style="font-size:1rem;">&#128200; Azithromycin &amp; Clarithromycin — Price Outlook</strong>
      <small class="ml-2 text-white-50">Based on fermentation inputs, formulator demand &amp; China supply signals</small>
    </div>
    <div class="card-body">
      <div class="row">{cards}</div>
    </div>
  </div>"""


# ─── Supplier Contact Board ───────────────────────────────────────────────────

_ACTION_STYLE = {
    "CALL TODAY":   ("border-left:4px solid #28a745;background:#d4edda;", "#155724", "&#128222; CALL TODAY"),
    "SEND INQUIRY": ("border-left:4px solid #007bff;background:#cce5ff;", "#004085", "&#128231; SEND INQUIRY"),
    "MONITOR":      ("border-left:4px solid #ffc107;background:#fff3cd;", "#856404", "&#128065; MONITOR"),
    "HOLD":         ("border-left:4px solid #6c757d;background:#f8f9fa;", "#495057", "&#9208; HOLD"),
}

_RISK_BADGE = {
    "SINGLE SOURCE": ("badge-danger",  "SINGLE SOURCE ⚠"),
    "DUAL SOURCE":   ("badge-warning", "DUAL SOURCE"),
    "MULTIPLE":      ("badge-success", "MULTIPLE SOURCES"),
}


def _supplier_card(actions: List[SupplierAction], china_signal) -> str:
    if not actions:
        return ""

    api_summary = get_api_summary(actions)

    # API coverage badges
    api_badges = ""
    for api, data in sorted(api_summary.items()):
        risk_cls, risk_lbl = _RISK_BADGE.get(data["risk"], ("badge-secondary", data["risk"]))
        api_badges += (
            f'<span class="badge {risk_cls} mr-2 mb-1">'
            f'{api}: {data["count"]} supplier{"s" if data["count"]>1 else ""}'
            f'</span>'
        )

    # Supplier rows
    rows = ""
    for a in actions:
        style, color, action_lbl = _ACTION_STYLE.get(a.action, _ACTION_STYLE["MONITOR"])
        apis_html = " ".join(f'<span class="badge badge-info">{api}</span>' for api in a.apis)

        tel_html = f'<a href="tel:{a.tel}" style="color:{color};font-weight:600;">{a.tel}</a>' \
                   if a.tel else '<span class="text-muted">—</span>'

        risk_html = ""
        if a.risk_note:
            risk_html = f'<br><small class="text-danger"><strong>&#9888; {a.risk_note[:90]}</strong></small>'

        comp_html = ""
        if a.competitive_note:
            comp_html = f'<br><small class="text-primary">&#128200; {a.competitive_note[:90]}</small>'

        rows += f"""
        <div class="p-3 mb-2 rounded" style="{style}">
          <div class="row align-items-start">
            <div class="col-md-1 text-center">
              <span style="color:{color};font-weight:800;font-size:1rem;">{action_lbl}</span>
            </div>
            <div class="col-md-3">
              <strong style="color:{color};">{a.short_name}</strong>
              <div class="mt-1">{apis_html}</div>
              <small class="text-muted d-block mt-1">{a.address[:65]}...</small>
            </div>
            <div class="col-md-2">
              <div class="mb-1">{tel_html}</div>
              {'<small class="text-muted">Fax: ' + a.fax + '</small>' if a.fax else ''}
              {'<br><small class="text-muted">Contact: ' + a.contact_person + '</small>' if a.contact_person else ''}
            </div>
            <div class="col-md-6">
              <small style="color:{color};">{a.action_reason}</small>
              {risk_html}
              {comp_html}
            </div>
          </div>
        </div>"""

    signal_badge = ""
    if china_signal:
        bc = {"IMPORT NOW": "#28a745", "HOLD": "#856404", "WAIT": "#dc3545"}.get(
            china_signal.recommendation, "#6c757d")
        signal_badge = (
            f'<span class="ml-2" style="color:{bc};font-weight:700;">'
            f'{china_signal.recommendation} (score {china_signal.score}/100)</span>'
        )

    return f"""
  <div class="card" style="border:2px solid #1a3a5c;">
    <div class="card-header d-flex align-items-center" style="background:#1a3a5c;color:#fff;">
      <strong style="font-size:1rem;">&#127381; My China Supplier Contact Board</strong>
      {signal_badge}
      <span class="ml-auto">{api_badges}</span>
    </div>
    <div class="card-body py-2 px-3">
      {rows}
      <p class="text-muted small mb-0 mt-2">
        Add supplier contact persons and emails in
        <code>data/my_suppliers.json</code> — they will appear here.
      </p>
    </div>
  </div>"""
