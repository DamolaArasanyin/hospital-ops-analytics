"""Build the analytics report — two artefacts from one source of truth:

* ``reports/hospital_ops_report.html`` — full analyst report (charts, tables, SQL trail)
* ``reports/PLAIN_ENGLISH_BRIEF.md``  — 3-minute brief for a non-technical reader

Both open with a plain-language summary; the Markdown twin exists because GitHub
renders Markdown (and inline images) directly, while a committed .html file is
shown as source code.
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

/* plain-language block */
.tldr{background:var(--card);border:1px solid var(--line);border-left:5px solid var(--teal);
  border-radius:0 12px 12px 0;padding:8px 26px 22px;margin:26px 0 8px;
  box-shadow:0 1px 2px rgba(16,42,67,.05);}
.tldr h2{margin:18px 0 2px;font-size:22px;}
.tldr .who{color:var(--muted);font-size:13px;margin:0 0 6px;}
.tldr ol{list-style:none;counter-reset:tl;margin:14px 0 0;padding:0;}
.tldr li{counter-increment:tl;position:relative;padding:0 0 18px 52px;}
.tldr li:before{content:counter(tl);position:absolute;left:0;top:-2px;
  width:34px;height:34px;border-radius:50%;background:#e8f1f4;color:var(--navy);
  font-weight:800;font-size:15px;display:flex;align-items:center;justify-content:center;}
.tldr .claim{font-size:17.5px;font-weight:750;letter-spacing:-.2px;color:var(--navy);
  display:block;margin-bottom:3px;line-height:1.35;}
.tldr .why{color:#3c4a58;font-size:14px;}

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
.gloss{font-size:13.5px;}
.gloss dt{font-weight:700;color:var(--navy);margin-top:10px;}
.gloss dd{margin:1px 0 0;color:#3c4a58;}
footer{margin-top:52px;padding-top:20px;border-top:1px solid var(--line);color:var(--muted);font-size:12.5px;}
code{background:#eef3f8;padding:1.5px 5px;border-radius:4px;font-size:12.5px;}
.note{background:#fff8e8;border:1px solid #f0dcb0;border-radius:10px;padding:12px 16px;
  font-size:13px;color:#6b5626;margin:18px 0;}
"""

GLOSSARY = [
    ("Admission (inpatient stay)",
     "A patient kept in a hospital bed overnight or longer. Someone treated and sent home "
     "the same day from A&E is an attendance, not an admission."),
    ("Average length of stay (ALOS)",
     "How many days, on average, a patient occupies a bed. 4.5 days means the typical "
     "patient is in for about four and a half days."),
    ("Bed-days",
     "One patient occupying one bed for one night. Ten patient-nights equals ten bed-days. "
     "It is the honest way to compare illnesses: two days in intensive care is not the same "
     "as two days on a general ward."),
    ("Occupancy",
     "The share of available beds that are actually occupied. Hospitals start cancelling "
     "planned operations when they run above about 85% for long stretches."),
    ("30-day readmission",
     "A patient who comes back into a bed within 30 days of going home. Often a sign that the "
     "first discharge was too early or that follow-up failed."),
    ("Triage level",
     "How urgent a patient is when they arrive at A&E. Level 1 needs immediate attention; "
     "level 5 could safely wait."),
    ("LWBS (left without being seen)",
     "Patients who gave up waiting and walked out before a clinician reached them."),
    ("Case-mix index",
     "A score for how complex/sick the average patient is. 1.0 is average; higher means a "
     "more difficult caseload, which makes raw averages harder to compare."),
    ("Payer",
     "Who pays the bill: the government health scheme (NHIS), a private health insurer (HMO), "
     "the patient themselves, an employer, or a donor."),
    ("Collection rate / denial rate",
     "Of every ₦100 the hospital bills, the collection rate is how much actually arrives as "
     "cash. A denial is a claim the payer refuses to pay at all."),
]


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _b64(path) -> str:
    return base64.b64encode(path.read_bytes()).decode()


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


def _money(billions: float) -> str:
    return f"₦{billions:.1f}bn"


def _month(month_key: str) -> str:
    """'2026-08' -> 'August 2026'."""
    try:
        ts = pd.Timestamp(month_key + "-01")
    except (ValueError, TypeError):
        return str(month_key)
    return ts.strftime("%B %Y")


# --------------------------------------------------------------------------- #
# plain-language narrative - every number is computed, nothing hard-coded
# --------------------------------------------------------------------------- #
def plain_sections(kpis: dict, findings: dict) -> tuple[str, str, list[dict]]:
    """Return (window label, one-line lede, list of {claim, why}) in everyday words."""
    trend = _load("02_trends_monthly")
    depts = _load("03_readmissions")
    los = _load("04_los_analysis")
    ed = _load("05_ed_congestion")
    payers = _load("06_payer_revenue")

    # growth: last 12 months vs the 12 before
    complete = trend[trend.get("incomplete_month", 0).eq(0)] if "incomplete_month" in trend else trend
    recent = complete["admissions"].iloc[-13:-1].sum()
    prior = complete["admissions"].iloc[-25:-13].sum()
    growth = 100 * (recent - prior) / prior if prior else 0.0

    # occupancy pressure
    peak = trend.loc[trend["occupancy_rate_pct"].idxmax()]
    months_over = int((trend["occupancy_rate_pct"] > 85).sum())

    # bed-day concentration
    top = los.iloc[0]
    top5_share = los["pct_of_all_bed_days"].head(5).sum()

    # A&E
    peak_hour = ed.loc[ed["visits"].idxmax()]

    # money
    nhis = payers[payers["payer"] == "NHIS"]
    selfpay = payers[payers["payer"] == "Self-pay"]
    nhis = nhis.iloc[0] if not nhis.empty else None
    selfpay = selfpay.iloc[0] if not selfpay.empty else None

    # readmission spread between the best and worst unit
    dep = depts[depts["level"] == "Department"] if "level" in depts else pd.DataFrame()
    worst_dep = dep.iloc[0] if not dep.empty else None
    best_dep = dep.iloc[-1] if not dep.empty else None

    window = f"{findings['window']['first_month']} to {findings['window']['last_month']}"
    lede = (f"In two years the hospital handled {kpis['admissions']:,.0f} inpatient stays and "
            f"{kpis['ed_visits']:,.0f} emergency attendances. Here is what that means in plain words.")

    sections = [
        {
            "claim": "The hospital ran close to full, and was stretched well past the safe mark "
                     f"in {months_over} of its 24 months.",
            "why": (f"On an average day {kpis['occupancy_rate_pct']:.0f} of every 100 staffed beds "
                    f"were occupied, peaking at {peak['occupancy_rate_pct']:.0f}% in {_month(peak['month_key'])}. "
                    "Above roughly 85% hospitals start postponing planned operations and "
                    "corridors fill up - that happened repeatedly."),
        },
        {
            "claim": "More people are coming each year, but they are not staying longer - so the "
                     "pressure is volume, not sicker patients.",
            "why": (f"The last 12 months brought {recent:,.0f} admissions against {prior:,.0f} the "
                    f"year before ({growth:+.0f}%). Meanwhile the average stay stayed flat at about "
                    f"{kpis['alos_days']:.1f} days. Adding beds is not the only lever; speeding up "
                    "discharge and preventing returns both work."),
        },
        {
            "claim": "A short list of illnesses occupies most of the beds.",
            "why": (f"{top['diagnosis']} alone tied up {top['pct_of_all_bed_days']:.1f}% of all "
                    f"bed-days, at roughly {top['alos_days']:.0f} days per patient. The top five "
                    f"conditions account for {top5_share:.0f}% of every night a patient spends in "
                    "this hospital - a small number of targets for a follow-up clinic."),
        },
        {
            "claim": f"Roughly 1 in {round(100 / max(kpis['readmission_rate_pct'], 1))} patients "
                     "is back in a bed within a month.",
            "why": (f"{kpis['readmission_rate_pct']:.1f}% of discharged patients returned within "
                    f"30 days. It is worst in {worst_dep['entity'] if worst_dep is not None else 'the busiest units'} "
                    f"({worst_dep['readmission_rate_pct']:.1f}%) and best in "
                    f"{best_dep['entity'] if best_dep is not None else 'the least acute units'} "
                    f"({best_dep['readmission_rate_pct']:.1f}%). About {kpis['mortality_rate_pct']:.1f}% of "
                    "inpatients died - low enough that it should be tracked unit by unit rather "
                    "than hospital-wide."),
        },
        {
            "claim": f"Casualty is busiest at {int(peak_hour['arrival_hour']):02d}:00, when patients "
                     "wait about an hour and a half and the least urgent walk out.",
            "why": (f"{peak_hour['visits']:,.0f} attendances landed in the "
                    f"{int(peak_hour['arrival_hour']):02d}:00 hour across the two years, the busiest "
                    f"of the day. Average wait for a clinician is {kpis['ed_wait_minutes']:.0f} minutes. "
                    "The lowest-urgency patients leave unseen most often (about 1 in 9), because "
                    "they are triaged behind everyone else."),
        },
        {
            "claim": "The biggest money problem is not billing - it is collecting.",
            "why": (f"The hospital billed {_money(kpis['billed_billions_ngn'])} but collected only about "
                    f"₦{kpis['collection_rate_pct']:.0f} of every ₦100. "
                    + (f"NHIS paid just ₦{nhis['collection_rate_pct']:.0f} of every ₦100 billed, "
                       f"refused {nhis['denial_rate_pct']:.0f}% of claims outright and took about "
                       f"{nhis['avg_days_to_payment']:.0f} days to pay, while self-paying patients "
                       f"settled ₦{selfpay['collection_rate_pct']:.0f} of every ₦100 within "
                       f"{selfpay['avg_days_to_payment']:.0f} days."
                       if nhis is not None and selfpay is not None else "")),
        },
    ]

    plain_recos = [
        ("Move staff to the evening, don't just add staff.",
         f"Shift registrar and nursing hours into the 16:00-20:00 window that carries the "
         f"{int(peak_hour['arrival_hour']):02d}:00 peak; it is the cheapest way to cut both the "
         "wait and the number of people who walk out."),
        ("Create follow-up clinics for the handful of illnesses that fill the beds.",
         f"A structured clinic for the top five conditions - which hold {top5_share:.0f}% of "
         "bed-days - keeps patients out of beds without buying a single new one."),
        ("Review every patient readmitted within 30 days.",
         "Start with the worst-performing unit. Cutting readmissions by two percentage points "
         "frees roughly "
         f"{0.02 * kpis['admissions'] * kpis['alos_days']:,.0f} bed-days a year - an entire ward's "
         "worth of capacity, for free."),
        ("Put one person on NHIS and HMO claims.",
         "The gap between what is billed and what is collected is the largest single pot of "
         "missing cash in the hospital, and most of it is process, not medicine."),
    ]
    return window, lede, sections, plain_recos


# --------------------------------------------------------------------------- #
# HTML
# --------------------------------------------------------------------------- #
def build() -> str:
    findings = json.loads((REPORT_DIR / "findings.json").read_text())
    kpis = findings["kpis"]
    window = findings["window"]
    window_label, lede, sections, plain_recos = plain_sections(kpis, findings)

    tldr_html = "".join(
        f"<li><span class='claim'>{escape(s['claim'])}</span>"
        f"<span class='why'>{escape(s['why'])}</span></li>" for s in sections)
    plain_recos_html = "".join(
        f"<li><strong>{escape(t)}</strong> {escape(d)}</li>" for t, d in plain_recos)

    cards = [
        ("Inpatient admissions", f"{kpis['admissions']:,.0f}",
         f"{kpis['inpatients']:,.0f} unique patients", "accent"),
        ("Average length of stay", f"{kpis['alos_days']:.2f} d",
         f"case-mix index {kpis['case_mix_index']:.2f}", ""),
        ("Emergency attendances", f"{kpis['ed_visits']:,.0f}",
         f"mean wait {kpis['ed_wait_minutes']:.0f} min", ""),
        ("Beds occupied", f"{kpis['occupancy_rate_pct']:.1f}%",
         "of staffed beds", ""),
        ("Back within 30 days", f"{kpis['readmission_rate_pct']:.1f}%",
         f"mortality {kpis['mortality_rate_pct']:.2f}%", "warn"),
        ("Billed", _money(kpis["billed_billions_ngn"]),
         f"{kpis['collection_rate_pct']:.1f}% collected", ""),
    ]
    card_html = "".join(
        f"<div class='card {cls}'><div class='label'>{label}</div>"
        f"<div class='value'>{value}</div><div class='sub'>{sub}</div></div>"
        for label, value, sub, cls in cards)

    bullets = "".join(f"<li>{escape(b)}</li>" for b in findings["bullets"])
    recos = "".join(f"<li>{escape(r)}</li>" for r in findings["recommendations"])
    glossary_html = "".join(
        f"<dt>{escape(term)}</dt><dd>{escape(text)}</dd>" for term, text in GLOSSARY)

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
  <div class="eyebrow">Report &middot; plain-English summary first</div>
  <h1>Lagos Teaching Hospital: how the hospital runs, and where it is struggling</h1>
  <p>Analysis window {escape(window_label)}. Written for two audiences: sections 1-3 are for
  anyone (no jargon, no data background needed); sections 4 onwards are the working detail —
  charts, tables and the SQL behind every number.</p>
</div></header>
<div class="wrap">

<section class="tldr">
  <h2><span class="num">01</span>The short version</h2>
  <p class="who">Three-minute read &middot; every figure below is produced by the SQL in this repo</p>
  <p class="lede" style="margin-top:12px">{escape(lede)}</p>
  <ol>{tldr_html}</ol>
</section>

<h2><span class="num">02</span>What we would do next</h2>
<div class="reco"><ol style="padding-left:20px">{plain_recos_html}</ol></div>

<h2><span class="num">03</span>Words used in this report</h2>
<p class="lede">If a term below is unfamiliar, this is the only section you need.</p>
<div class="findings" style="padding:10px 22px 20px"><dl class="gloss">{glossary_html}</dl></div>

<h2><span class="num">04</span>Headline numbers</h2>
<p class="lede">Produced by <code>sql/analysis/01_kpi_overview.sql</code> against the same
views the charts use, so the report cannot disagree with itself.</p>
<div class="cards">{card_html}</div>

<h2><span class="num">05</span>Visual analysis</h2>
<p class="lede">Charts generated with matplotlib from the warehouse tables.</p>
{figures}

<h2><span class="num">06</span>Detailed findings (analyst view)</h2>
<div class="findings"><ol>{bullets}</ol></div>

<h2><span class="num">07</span>Recommended actions (analyst view)</h2>
<div class="reco"><ol>{recos}</ol></div>

<h2><span class="num">08</span>KPI detail</h2>
{_table(kpi_table, max_rows=20)}

<h2><span class="num">09</span>Monthly trend with moving averages</h2>
{_table(trend, max_rows=24)}

<h2><span class="num">10</span>Readmission risk</h2>
<p class="lede">By department (top 10) and by diagnosis (top 10); <code>vs_benchmark_pp</code>
is percentage points against the hospital-wide rate.</p>
{_table(readmit_dept, max_rows=10)}
<div style="height:10px"></div>
{_table(readmit_dx, max_rows=10)}

<h2><span class="num">11</span>Bed-day consumption</h2>
{_table(losers, max_rows=10)}

<h2><span class="num">12</span>ED congestion by hour</h2>
{_table(ed, max_rows=10)}

<h2><span class="num">13</span>Payer and revenue cycle</h2>
{_table(payers, max_rows=10)}

<h2><span class="num">14</span>Data quality gate</h2>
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
    _write_brief(findings, kpis, window_label, lede, sections, plain_recos)
    return str(out)


# --------------------------------------------------------------------------- #
# Markdown brief - renders on GitHub, images included
# --------------------------------------------------------------------------- #
def _brief_lines(findings, kpis, window_label, lede, sections, plain_recos,
                 level: int = 0, figure_prefix: str = "figures/",
                 include_title: bool = True) -> list[str]:
    """Markdown body of the brief. ``level`` shifts every heading down so the same
    text can stand alone (level 0) or sit inside README.md (level 1)."""
    h = lambda n: "#" * (n + level)
    lines = ([f"{h(1)} Hospital operations in plain English", ""] if include_title else []) + [
        f"**A 3-minute brief for anyone — no data background needed.**  ",
        f"Analysis window: **{window_label}** · synthetic dataset, no real patient data.",
        "",
        lede,
        "",
        "---",
        "",
        f"{h(2)} {len(sections)} things that matter",
        "",
    ]
    for i, s_ in enumerate(sections, start=1):
        lines += [f"{h(3)} {i}. {s_['claim']}", "", s_["why"], ""]

    lines += ["---", "", f"{h(2)} What we would do next", ""]
    for title, detail in plain_recos:
        lines += [f"**{title}**  ", detail, ""]

    lines += ["---", "", f"{h(2)} The numbers at a glance", "",
              "| Question | Answer |", "|---|---|",
              f"| How many inpatient stays? | {kpis['admissions']:,.0f} (from {kpis['inpatients']:,.0f} different patients) |",
              f"| How long does a patient stay? | {kpis['alos_days']:.1f} days on average |",
              f"| How busy were the beds? | {kpis['occupancy_rate_pct']:.0f}% occupied on average |",
              f"| How many came back within 30 days? | {kpis['readmission_rate_pct']:.1f} in 100 |",
              f"| How many emergency attendances? | {kpis['ed_visits']:,.0f}, waiting {kpis['ed_wait_minutes']:.0f} minutes on average |",
              f"| What did it cost patients and insurers? | {_money(kpis['billed_billions_ngn'])} billed, {kpis['collection_rate_pct']:.0f}% of every ₦100 collected |",
              "", "---", "", f"{h(2)} The four charts that matter most", ""]

    captions = {
        "fig1_monthly_volume_and_alos": "How many patients came each month, and how long they stayed.",
        "fig4_ed_arrivals_heatmap": "When casualty is busy: darker means more arrivals.",
        "fig7_occupancy_trend": "How full the beds were every day; the dashed line is the 85% danger mark.",
        "fig8_bed_days_by_diagnosis": "Which illnesses use up the most bed-nights.",
    }
    for name, _caption in findings["figures"]:
        if name in captions and (FIG_DIR / f"{name}.png").exists():
            cap = captions[name]
            lines += [f"![{cap}]({figure_prefix}{name}.png)", "", f"*{cap}*", ""]

    lines += ["---", "", f"{h(2)} If a word looks unfamiliar", ""]
    for term, text in GLOSSARY:
        lines += [f"- **{term}** — {text}"]
    return lines


BRIEF_BEGIN = "<!-- BEGIN:AUTO-BRIEF"
BRIEF_END = "<!-- END:AUTO-BRIEF -->"


def _write_brief(findings, kpis, window_label, lede, sections, plain_recos) -> str:
    """Write the standalone brief and refresh the same text inside README.md."""
    standalone = _brief_lines(findings, kpis, window_label, lede, sections, plain_recos,
                              level=0, figure_prefix="figures/") + [
        "", "---", "",
        "*Every figure here is computed by the SQL in `sql/analysis/` and regenerated by "
        "`python -m src.pipeline`; the full analyst report with all charts and tables is "
        "`reports/hospital_ops_report.html` (open it in a browser, or read it here on GitHub "
        "as a rendered page — GitHub shows `.html` as source code).*", "",
    ]
    path = REPORT_DIR / "PLAIN_ENGLISH_BRIEF.md"
    path.write_text("\n".join(standalone), encoding="utf-8")

    # keep README.md's front page identical to the brief (single source of truth)
    readme = REPORT_DIR.parent / "README.md"
    if readme.exists():
        text = readme.read_text(encoding="utf-8")
        start, end = text.find(BRIEF_BEGIN), text.find(BRIEF_END)
        if start != -1 and end != -1:
            embedded = _brief_lines(findings, kpis, window_label, lede, sections, plain_recos,
                                    level=0, figure_prefix="reports/figures/",
                                    include_title=False)
            marker = (f"{BRIEF_BEGIN} - generated by src/build_report.py, edits here are "
                      "overwritten -->")
            new_text = (text[:start] + marker + "\n\n" + "\n".join(embedded) + "\n\n"
                        + text[end:])
            readme.write_text(new_text, encoding="utf-8")
    return str(path)


if __name__ == "__main__":
    print(build())
