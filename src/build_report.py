"""Build the HTML analytics report.

Everything is inlined - CSS and base64-encoded PNGs - so the report renders
correctly in a sandboxed preview, in an email attachment, or offline.
"""
from __future__ import annotations

import base64
import json
from html import escape

import pandas as pd

from .config import FIG_DIR, REPORT_DIR, RESULT_DIR

CSS = """
:root{
  --navy:#12304a; --ink:#1c2530; --muted:#5d6b7a; --line:#e2e8ef;
  --teal:#1f7a8c; --amber:#e08e2b; --clay:#b8503a; --green:#3f7d52;
  --bg:#f6f8fb; --card:#ffffff;
}
*{box-sizing:border-box;}
body{margin:0;background:var(--bg);color:var(--ink);
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Roboto,Helvetica,Arial,sans-serif;
  font-size:15px;line-height:1.55;}
.wrap{max-width:1120px;margin:0 auto;padding:0 28px 72px;}
header{background:linear-gradient(135deg,#0d2437 0%,#17415f 55%,#1f7a8c 100%);
  color:#fff;padding:46px 0 40px;margin-bottom:34px;}
header .wrap{padding-bottom:0;}
.eyebrow{text-transform:uppercase;letter-spacing:.16em;font-size:11.5px;
  color:#9fd0d9;font-weight:700;margin-bottom:10px;}
h1{margin:0 0 12px;font-size:33px;line-height:1.18;letter-spacing:-.4px;}
header p{margin:0;color:#cfe3ea;max-width:760px;font-size:14.5px;}
h2{font-size:20px;margin:44px 0 6px;letter-spacing:-.2px;}
h2 .num{color:var(--teal);font-weight:800;margin-right:8px;}
.lede{color:var(--muted);margin:0 0 18px;font-size:14px;}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(196px,1fr));gap:14px;margin:18px 0 6px;}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 17px;
  box-shadow:0 1px 2px rgba(16,42,67,.05);}
.card .label{font-size:11px;text-transform:uppercase;letter-spacing:.1em;color:var(--muted);font-weight:700;}
.card .value{font-size:26px;font-weight:800;letter-spacing:-.6px;margin:6px 0 2px;color:var(--navy);}
.card .sub{font-size:12.5px;color:var(--muted);}
.card.accent{border-top:3px solid var(--teal);}
.card.warn{border-top:3px solid var(--clay);}
.findings{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:6px 22px 18px;}
.findings ol{margin:14px 0 0;padding-left:22px;}
.findings li{margin-bottom:11px;}
figure{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px;
  margin:20px 0;box-shadow:0 1px 2px rgba(16,42,67,.05);}
figure img{width:100%;height:auto;display:block;border-radius:6px;}
figcaption{font-size:12.5px;color:var(--muted);margin-top:9px;padding-left:2px;}
table{width:100%;border-collapse:collapse;font-size:12.8px;background:var(--card);
  border:1px solid var(--line);border-radius:10px;overflow:hidden;}
th,td{padding:8px 11px;text-align:left;border-bottom:1px solid var(--line);white-space:nowrap;}
th{background:#eef3f8;font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:var(--navy);}
tr:last-child td{border-bottom:none;}
tbody tr:nth-child(even){background:#fbfcfe;}
.tablewrap{overflow-x:auto;border-radius:10px;margin:14px 0 4px;}
.pass{color:var(--green);font-weight:700;}
.fail{color:var(--clay);font-weight:700;}
.reco{background:#f0f7f9;border-left:4px solid var(--teal);border-radius:0 10px 10px 0;
  padding:14px 20px;margin:16px 0;}
.reco ol{margin:8px 0 0;padding-left:20px;}
footer{margin-top:52px;padding-top:20px;border-top:1px solid var(--line);color:var(--muted);font-size:12.5px;}
code{background:#eef3f8;padding:1.5px 5px;border-radius:4px;font-size:12.5px;}
"""


def _b64(path) -> str:
    return base64.b64encode(path.read_bytes()).decode()


def _fmt(value) -> str:
    if pd.isna(value):
        return "-"
    if isinstance(value, float):
        return f"{value:,.2f}"
    return escape(str(value))


def _cell(value) -> str:
    """Render one table cell: dashes for nulls, thousands separators for numbers."""
    if isinstance(value, str):
        return escape(value)
    try:
        if pd.isna(value):
            return "-"
    except (TypeError, ValueError):
        pass
    if isinstance(value, bool):
        return escape(str(value))
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        if value.is_integer() and abs(value) < 1e15:
            return f"{int(value):,}"
        return f"{value:,.2f}"
    return escape(str(value))


def _table(df: pd.DataFrame, max_rows: int = 14) -> str:
    view = df.head(max_rows)
    head = "".join(f"<th>{escape(str(c))}</th>" for c in view.columns)
    rows = []
    for _, row in view.iterrows():
        cells = []
        for c in view.columns:
            val = row[c]
            cls = f' class="{val.lower()}"' if str(val) in ("PASS", "FAIL") else ""
            cells.append(f"<td{cls}>{_cell(val)}</td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    more = ""
    if len(df) > max_rows:
        more = (f"<p class='lede' style='margin:8px 0 0'>"
                f"Showing {max_rows} of {len(df):,} rows - full output in "
                f"<code>reports/sql_results/</code>.</p>")
    return f"<div class='tablewrap'><table><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>{more}"


def _load(name: str) -> pd.DataFrame:
    path = RESULT_DIR / f"{name}.csv"
    return pd.read_csv(path) if path.exists() else pd.DataFrame()


def build() -> str:
    findings = json.loads((REPORT_DIR / "findings.json").read_text())
    kpis = findings["kpis"]
    window = findings["window"]

    cards = [
        ("Inpatient admissions", f"{kpis['admissions']:,.0f}",
         f"{kpis['inpatients']:,.0f} unique patients", "accent"),
        ("Average length of stay", f"{kpis['alos_days']:.2f} d",
         f"case-mix index {kpis['case_mix_index']:.2f}", ""),
        ("ED encounters", f"{kpis['ed_visits']:,.0f}",
         f"mean wait {kpis['ed_wait_minutes']:.0f} min", ""),
        ("Bed occupancy", f"{kpis['occupancy_rate_pct']:.1f}%",
         "of staffed beds", ""),
        ("30-day readmissions", f"{kpis['readmission_rate_pct']:.1f}%",
         f"mortality {kpis['mortality_rate_pct']:.2f}%", "warn"),
        ("Revenue", f"NGN {kpis['billed_billions_ngn']:.2f}bn",
         f"{kpis['collection_rate_pct']:.1f}% collected", ""),
    ]
    card_html = "".join(
        f"<div class='card {cls}'><div class='label'>{label}</div>"
        f"<div class='value'>{value}</div><div class='sub'>{sub}</div></div>"
        for label, value, sub, cls in cards)

    bullets = "".join(f"<li>{escape(b)}</li>" for b in findings["bullets"])
    recos = "".join(f"<li>{escape(r)}</li>" for r in findings["recommendations"])

    fig_html = []
    for name, caption in findings["figures"]:
        path = FIG_DIR / f"{name}.png"
        if path.exists():
            fig_html.append(
                f"<figure><img alt='{escape(caption)}' src='data:image/png;base64,{_b64(path)}'>"
                f"<figcaption>{escape(caption)}</figcaption></figure>")
    figures = "".join(fig_html)

    kpi_table = _load("01_kpi_overview").T.reset_index()
    kpi_table.columns = ["KPI", "Value"]
    trend = _load("02_trends_monthly")[[
        "month_key", "admissions", "ed_visits", "alos_days", "occupancy_rate_pct",
        "readmission_rate_pct", "admissions_mom_pct", "collected_millions_ngn"
    ]].rename(columns={
        "month_key": "Month", "admissions": "Admissions", "ed_visits": "ED visits",
        "alos_days": "ALOS", "occupancy_rate_pct": "Occupancy %",
        "readmission_rate_pct": "Readmit %", "admissions_mom_pct": "MoM %",
        "collected_millions_ngn": "Collected (NGN m)"})
    readmit = _load("03_readmissions")
    readmit_dept = readmit[readmit["level"] == "Department"].drop(columns=["level"]).head(10)
    readmit_dx = readmit[readmit["level"] == "Diagnosis"].drop(columns=["level"]).head(10)
    losers = _load("04_los_analysis")[[
        "diagnosis", "discharges", "alos_days", "total_bed_days",
        "pct_of_all_bed_days", "los_segment", "ops_recommendation"]].head(10)
    ed = _load("05_ed_congestion")[[
        "hour_block", "visits", "avg_wait_minutes", "lwbs_rate_pct",
        "admit_rate_pct", "staffing_signal"]].sort_values("visits", ascending=False).head(10)
    payers = _load("06_payer_revenue")[[
        "payer", "admissions", "collected_millions_ngn", "share_of_revenue_pct",
        "cumulative_share_pct", "collection_rate_pct", "denial_rate_pct", "finance_action"]]
    dq = _load("09_data_quality")
    failed = 0 if dq.empty else int((dq["verdict"] != "PASS").sum())

    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hospital Operations Analytics - {escape(window['first_month'])} to {escape(window['last_month'])}</title>
<style>{CSS}</style></head>
<body>
<header><div class="wrap">
  <div class="eyebrow">Data analysis report &middot; MySQL warehouse</div>
  <h1>Lagos Teaching Hospital: operations, flow and revenue analytics</h1>
  <p>Analysis window {escape(window['first_month'])} to {escape(window['last_month'])}.
  Built from a MySQL star schema (3 dimensions, 4 fact tables, 2 refreshable marts)
  with 9 analytical SQL queries, a pandas EDA layer and this reproducible report.</p>
</div></header>
<div class="wrap">

<h2><span class="num">01</span>Headline performance</h2>
<p class="lede">Every number below is produced by <code>sql/analysis/01_kpi_overview.sql</code>
against the semantic layer, so the SQL, the charts and this report cannot disagree.</p>
<div class="cards">{card_html}</div>

<h2><span class="num">02</span>What the data says</h2>
<div class="findings"><ol>{bullets}</ol></div>

<h2><span class="num">03</span>Recommended actions</h2>
<div class="reco"><ol>{recos}</ol></div>

<h2><span class="num">04</span>Visual analysis</h2>
<p class="lede">Charts generated with matplotlib from the same warehouse tables.</p>
{figures}

<h2><span class="num">05</span>KPI detail</h2>
{_table(kpi_table, max_rows=20)}

<h2><span class="num">06</span>Monthly trend with moving averages</h2>
{_table(trend, max_rows=24)}

<h2><span class="num">07</span>Readmission risk</h2>
<p class="lede">By department (top 10) and by diagnosis (top 10); <code>vs_benchmark_pp</code>
is percentage points against the hospital-wide rate.</p>
{_table(readmit_dept, max_rows=10)}
<div style="height:10px"></div>
{_table(readmit_dx, max_rows=10)}

<h2><span class="num">08</span>Bed-day consumption</h2>
{_table(losers, max_rows=10)}

<h2><span class="num">09</span>ED congestion by hour</h2>
{_table(ed, max_rows=10)}

<h2><span class="num">10</span>Payer and revenue cycle</h2>
{_table(payers, max_rows=10)}

<h2><span class="num">11</span>Data quality gate</h2>
<p class="lede">{len(dq)} automated checks; {len(dq) - failed} passed, {failed} failed.
Reporting is only published when this list is clean.</p>
{_table(dq, max_rows=20)}

<footer>
  Generated by <code>python -m src.pipeline</code> &middot; deterministic seed, fully
  reproducible &middot; synthetic patient data, no real PHI.
</footer>
</div></body></html>"""

    out = REPORT_DIR / "hospital_ops_report.html"
    out.write_text(html, encoding="utf-8")
    return str(out)


if __name__ == "__main__":
    print(build())
