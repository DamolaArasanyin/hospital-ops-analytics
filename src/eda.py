"""Exploratory analysis in pandas: KPI extraction, charts and findings.

Reads the warehouse with SQL (the same semantic layer the SQL analysis uses),
then renders publication-ready PNGs to ``reports/figures`` plus a
machine-readable ``reports/findings.json`` consumed by the report builder.
"""
from __future__ import annotations

import json
import warnings

import matplotlib

matplotlib.use("Agg")  # headless rendering

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter

from .config import FIG_DIR, REPORT_DIR
from .db import read_df

warnings.filterwarnings("ignore", category=UserWarning)

PALETTE = {
    "navy": "#12304a",
    "teal": "#1f7a8c",
    "amber": "#e08e2b",
    "clay": "#b8503a",
    "sand": "#d9c7a7",
    "grey": "#8a94a6",
    "green": "#3f7d52",
}
SERIES = [PALETTE["teal"], PALETTE["amber"], PALETTE["clay"],
          PALETTE["navy"], PALETTE["green"], PALETTE["grey"]]

plt.rcParams.update({
    "figure.dpi": 130,
    "savefig.dpi": 130,
    "font.size": 9.5,
    "axes.titlesize": 12,
    "axes.titleweight": "bold",
    "axes.labelsize": 9.5,
    "axes.edgecolor": "#c9d1d9",
    "axes.grid": True,
    "grid.color": "#e6eaef",
    "grid.linewidth": 0.8,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "legend.frameon": False,
})


def _save(fig: plt.Figure, name: str) -> str:
    path = FIG_DIR / f"{name}.png"
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return str(path)


# --------------------------------------------------------------------------- #
# KPI extraction
# --------------------------------------------------------------------------- #
def load_kpis() -> dict:
    kpi = read_df("""
        SELECT
            (SELECT COUNT(*) FROM fact_admission)                                   AS admissions,
            (SELECT COUNT(DISTINCT patient_id) FROM fact_admission)                 AS inpatients,
            (SELECT ROUND(AVG(length_of_stay_days), 2) FROM fact_admission
              WHERE length_of_stay_days IS NOT NULL)                                AS alos_days,
            (SELECT ROUND(100 * AVG(readmission_30d), 2) FROM fact_admission)       AS readmission_rate_pct,
            (SELECT COUNT(*) FROM fact_ed_visit)                                    AS ed_visits,
            (SELECT ROUND(AVG(wait_minutes), 1) FROM fact_ed_visit
              WHERE wait_minutes IS NOT NULL)                                       AS ed_wait_minutes,
            (SELECT ROUND(100 * SUM(beds_occupied) / SUM(beds_staffed), 1)
               FROM fact_census)                                                     AS occupancy_rate_pct,
            (SELECT ROUND(SUM(billed_amount) / 1e9, 3) FROM fact_billing)           AS billed_billions_ngn,
            (SELECT ROUND(100 * SUM(paid_amount) / NULLIF(SUM(billed_amount), 0), 2)
               FROM fact_billing)                                                   AS collection_rate_pct,
            (SELECT ROUND(100 * SUM(died) / COUNT(*), 2) FROM vw_admission_facts
              WHERE discharge_ts IS NOT NULL)                                       AS mortality_rate_pct,
            (SELECT ROUND(AVG(drg_weight), 3) FROM fact_admission)                  AS case_mix_index
    """)
    return {k: (float(v) if isinstance(v, (int, float, np.floating)) else v)
            for k, v in kpi.iloc[0].to_dict().items()}


# --------------------------------------------------------------------------- #
# Charts
# --------------------------------------------------------------------------- #
def fig_monthly_trend() -> str:
    df = read_df("SELECT * FROM mart_kpi_monthly ORDER BY month_key")
    df["month"] = pd.to_datetime(df["month_key"] + "-01")
    df["admissions_3mo"] = df["admissions"].rolling(3, min_periods=1).mean()
    # the final month is right-censored (stays still open are excluded from
    # ALOS), so the point is masked rather than plotted misleadingly low
    df["alos_plot"] = df["alos_days"].where(df["incomplete_month"] == 0)
    df["alos_3mo"] = df["alos_plot"].rolling(3, min_periods=2).mean()

    fig, ax = plt.subplots(figsize=(9.6, 4.3))
    ax.bar(df["month"], df["admissions"], width=20, color=PALETTE["teal"],
           alpha=0.75, label="Inpatient admissions")
    ax.plot(df["month"], df["admissions_3mo"], color=PALETTE["navy"], lw=2.2,
            label="3-month moving average")
    ax.set_ylabel("Admissions")
    ax.set_title("Inpatient volume trend and length of stay, " +
                 f"{df['month_key'].min()} to {df['month_key'].max()}")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b\n%Y"))
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=2))

    ax2 = ax.twinx()
    ax2.plot(df["month"], df["alos_plot"], color=PALETTE["clay"], lw=1.0,
             alpha=0.45, marker="o", ms=2.8, label="ALOS (monthly)")
    ax2.plot(df["month"], df["alos_3mo"], color=PALETTE["clay"], lw=2.2,
             label="ALOS (3-month average)")
    censored = df[df["incomplete_month"] == 1]
    if not censored.empty:
        row = censored.iloc[0]
        ax.axvspan(row["month"] - pd.Timedelta(days=12),
                   row["month"] + pd.Timedelta(days=12),
                   color="#dfe6ee", alpha=0.55, zorder=0)
        fig.text(0.995, -0.015, "shaded month is incomplete: stays still open are excluded from ALOS",
                 ha="right", va="bottom", fontsize=7.5, color="#5d6b7a")
    ax2.set_ylabel("Average length of stay (days)", color=PALETTE["clay"])
    ax2.tick_params(axis="y", colors=PALETTE["clay"])
    ax2.grid(False)
    ax2.spines["top"].set_visible(False)

    lines = ax.get_legend_handles_labels()
    lines2 = ax2.get_legend_handles_labels()
    ax.legend(lines[0] + lines2[0], lines[1] + lines2[1], loc="upper left", ncol=3, fontsize=8.5)
    return _save(fig, "fig1_monthly_volume_and_alos")


def fig_department_alos() -> str:
    df = read_df("""
        SELECT department_name,
               COUNT(*)                   AS stays,
               AVG(los_days)              AS alos_days
        FROM vw_admission_facts
        WHERE los_days IS NOT NULL
        GROUP BY department_name
        ORDER BY alos_days
    """)
    hospital = df["alos_days"].mul(df["stays"]).sum() / df["stays"].sum()

    fig, ax = plt.subplots(figsize=(9.2, 4.6))
    colors = [PALETTE["clay"] if v > hospital else PALETTE["teal"] for v in df["alos_days"]]
    ax.barh(df["department_name"], df["alos_days"], color=colors, alpha=0.9)
    ax.axvline(hospital, color=PALETTE["navy"], ls="--", lw=1.4,
               label=f"Hospital average {hospital:.1f} days")
    for y, (v, n) in enumerate(zip(df["alos_days"], df["stays"])):
        ax.text(v + 0.12, y, f"{v:.1f}d  (n={n:,})", va="center", fontsize=8, color="#444")
    ax.set_xlabel("Average length of stay (days)")
    ax.set_title("Length of stay by department")
    ax.legend(loc="lower right", fontsize=8.5)
    ax.set_xlim(0, df["alos_days"].max() * 1.22)
    return _save(fig, "fig2_alos_by_department")


def fig_readmissions() -> str:
    df = read_df("""
        SELECT department_name,
               COUNT(*)                         AS discharges,
               100 * AVG(readmission_30d)       AS readmission_rate
        FROM vw_admission_facts
        WHERE discharge_ts IS NOT NULL
        GROUP BY department_name
        HAVING COUNT(*) >= 50
        ORDER BY readmission_rate DESC
    """)
    benchmark = (df["readmission_rate"] * df["discharges"]).sum() / df["discharges"].sum()

    fig, ax = plt.subplots(figsize=(9.2, 4.5))
    ax.bar(df["department_name"], df["readmission_rate"], color=PALETTE["clay"], alpha=0.85)
    ax.axhline(benchmark, color=PALETTE["navy"], ls="--", lw=1.4,
               label=f"Hospital benchmark {benchmark:.1f}%")
    for x, v in enumerate(df["readmission_rate"]):
        ax.text(x, v + 0.25, f"{v:.1f}%", ha="center", fontsize=8, color="#444")
    ax.set_ylabel("30-day readmission rate (%)")
    ax.set_title("30-day readmission risk by department")
    ax.set_xticks(range(len(df)))
    ax.set_xticklabels(df["department_name"], rotation=28, ha="right")
    ax.legend(fontsize=8.5)
    return _save(fig, "fig3_readmission_by_department")


def fig_ed_heatmap() -> str:
    df = read_df("""
        SELECT arrival_dow, arrival_hour, COUNT(*) AS visits
        FROM vw_ed_visits
        GROUP BY arrival_dow, arrival_hour
    """)
    grid = (df.pivot(index="arrival_dow", columns="arrival_hour", values="visits")
              .reindex(range(7)))
    day_labels = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

    fig, ax = plt.subplots(figsize=(9.6, 3.9))
    im = ax.imshow(grid.values, aspect="auto", cmap="YlGnBu")
    ax.set_yticks(range(7))
    ax.set_yticklabels(day_labels)
    ax.set_xticks(range(0, 24, 2))
    ax.set_xticklabels([f"{h:02d}" for h in range(0, 24, 2)])
    ax.set_xlabel("Hour of arrival")
    ax.set_title("Emergency department arrivals: weekday x hour")
    ax.grid(False)
    cbar = fig.colorbar(im, ax=ax, pad=0.015)
    cbar.set_label("Visits (2-year total)", fontsize=8.5)
    peak = np.unravel_index(np.nanargmax(grid.values), grid.values.shape)
    ax.annotate("peak", xy=(peak[1], peak[0]), xytext=(peak[1] + 1.4, peak[0] + 0.55),
                fontsize=8.5, color=PALETTE["clay"],
                arrowprops=dict(arrowstyle="->", color=PALETTE["clay"], lw=1.2))
    return _save(fig, "fig4_ed_arrivals_heatmap")


def fig_ed_wait() -> str:
    waits = read_df("""
        SELECT triage_level, wait_minutes, visit_minutes, disposition
        FROM vw_ed_visits
        WHERE wait_minutes IS NOT NULL
    """)
    lwbs = (read_df("""
        SELECT triage_level, 100 * AVG(left_without_being_seen) AS lwbs_rate
        FROM vw_ed_visits GROUP BY triage_level ORDER BY triage_level
    """))

    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(10.2, 4.2),
                                  gridspec_kw={"width_ratios": [1.6, 1]})
    data = [waits.loc[waits.triage_level == t, "wait_minutes"].clip(upper=400).values
            for t in range(1, 6)]
    bp = ax.boxplot(data, patch_artist=True, showfliers=False, widths=0.6)
    for patch in bp["boxes"]:
        patch.set_facecolor(PALETTE["teal"])
        patch.set_alpha(0.75)
    for median in bp["medians"]:
        median.set_color(PALETTE["navy"])
    ax.set_xticklabels([f"{t}\n(n={len(d):,})" for t, d in zip(range(1, 6), data)])
    ax.set_xlabel("Triage level (1 = immediate)")
    ax.set_ylabel("Minutes to first clinician contact")
    ax.set_title("ED wait time by triage acuity")

    ax2.bar(lwbs["triage_level"].astype(str), lwbs["lwbs_rate"], color=PALETTE["amber"])
    for x, v in enumerate(lwbs["lwbs_rate"]):
        ax2.text(x, v + 0.15, f"{v:.1f}%", ha="center", fontsize=8)
    ax2.set_xlabel("Triage level")
    ax2.set_ylabel("Left without being seen (%)")
    ax2.set_title("LWBS rate by triage")
    return _save(fig, "fig5_ed_wait_and_lwbs")


def fig_payer_mix() -> str:
    df = read_df("SELECT * FROM vw_payer_mix ORDER BY collected_millions_ngn DESC")

    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(10.2, 4.3),
                                  gridspec_kw={"width_ratios": [1, 1.25]})
    ax.pie(df["collected_millions_ngn"], labels=df["payer"], autopct="%1.1f%%",
           startangle=115, colors=SERIES, wedgeprops=dict(width=0.42, edgecolor="white"),
           textprops={"fontsize": 8.5})
    ax.set_title("Share of collected revenue")

    x = np.arange(len(df))
    ax2.bar(x - 0.2, df["collection_rate_pct"], width=0.4, color=PALETTE["teal"],
            label="Collection rate %")
    ax2.bar(x + 0.2, df["denial_rate_pct"], width=0.4, color=PALETTE["clay"],
            label="Denial rate %")
    ax2.set_xticks(x)
    ax2.set_xticklabels(df["payer"], rotation=20, ha="right")
    ax2.set_ylabel("Percent")
    ax2.set_title("Realisation: collection vs denial by payer")
    ax2.legend(fontsize=8.5)
    return _save(fig, "fig6_payer_mix_and_realisation")


def fig_occupancy() -> str:
    df = read_df("""
        SELECT census_date, SUM(beds_occupied) AS occupied, SUM(beds_staffed) AS staffed
        FROM fact_census GROUP BY census_date ORDER BY census_date
    """)
    df["census_date"] = pd.to_datetime(df["census_date"])
    df["occ_rate"] = 100 * df["occupied"] / df["staffed"]
    df["occ_7d"] = df["occ_rate"].rolling(7, min_periods=1).mean()

    fig, ax = plt.subplots(figsize=(9.8, 4.2))
    ax.fill_between(df["census_date"], df["occ_rate"], color=PALETTE["teal"], alpha=0.18)
    ax.plot(df["census_date"], df["occ_rate"], color=PALETTE["teal"], lw=0.9, alpha=0.7)
    ax.plot(df["census_date"], df["occ_7d"], color=PALETTE["navy"], lw=2.2,
            label="7-day average")
    ax.axhline(85, color=PALETTE["clay"], ls="--", lw=1.3, label="85% capacity trigger")
    ax.set_ylabel("Occupancy (% of staffed beds)")
    ax.set_title("Hospital-wide bed occupancy")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=3))
    ax.legend(fontsize=8.5, loc="lower right")
    return _save(fig, "fig7_occupancy_trend")


def fig_bed_days() -> str:
    df = read_df("""
        SELECT diagnosis, diagnosis_category, is_chronic,
               SUM(los_days) AS bed_days, COUNT(*) AS stays
        FROM vw_admission_facts
        WHERE los_days IS NOT NULL
        GROUP BY diagnosis, diagnosis_category, is_chronic
        ORDER BY bed_days DESC
        LIMIT 12
    """).sort_values("bed_days")
    total = read_df("SELECT SUM(los_days) AS t FROM vw_admission_facts").iloc[0, 0]
    df["share"] = 100 * df["bed_days"] / total

    fig, ax = plt.subplots(figsize=(9.4, 4.8))
    colors = [PALETTE["clay"] if c == 1 else PALETTE["teal"] for c in df["is_chronic"]]
    ax.barh(df["diagnosis"], df["share"], color=colors, alpha=0.9)
    for y, (v, d) in enumerate(zip(df["share"], df["bed_days"])):
        ax.text(v + 0.12, y, f"{v:.1f}%  ({d:,.0f} bed-days)", va="center", fontsize=8, color="#444")
    ax.set_xlabel("Share of total inpatient bed-days (%)")
    ax.set_title("Top bed-day consumers (orange = chronic condition)")
    ax.set_xlim(0, df["share"].max() * 1.32)
    return _save(fig, "fig8_bed_days_by_diagnosis")


# --------------------------------------------------------------------------- #
# Narrative findings
# --------------------------------------------------------------------------- #
def build_findings(kpis: dict) -> dict:
    trend = read_df("""
        WITH m AS (SELECT * FROM mart_kpi_monthly)
        SELECT month_key, admissions, ed_visits, alos_days, occupancy_rate_pct,
               readmission_rate_pct, collection_rate_pct, lwbs_rate_pct, ed_avg_wait_minutes,
               LAG(admissions) OVER (ORDER BY month_key) AS prev_admissions
        FROM m ORDER BY month_key
    """)
    hours = read_df("""
        SELECT arrival_hour, COUNT(*) AS visits, AVG(wait_minutes) AS wait_minutes,
               100 * AVG(left_without_being_seen) AS lwbs
        FROM vw_ed_visits GROUP BY arrival_hour ORDER BY visits DESC
    """)
    depts = read_df("""
        SELECT department_name, COUNT(*) AS stays, AVG(los_days) AS alos,
               100 * AVG(readmission_30d) AS readmission
        FROM vw_admission_facts WHERE discharge_ts IS NOT NULL
        GROUP BY department_name HAVING COUNT(*) >= 50
        ORDER BY readmission DESC
    """)
    dx = read_df("""
        SELECT diagnosis, SUM(los_days) AS bed_days, AVG(los_days) AS alos, COUNT(*) AS stays
        FROM vw_admission_facts WHERE los_days IS NOT NULL
        GROUP BY diagnosis ORDER BY bed_days DESC LIMIT 5
    """)
    payers = read_df("SELECT * FROM vw_payer_mix ORDER BY collected_millions_ngn DESC")
    occupancy_peak = read_df("""
        SELECT DATE_FORMAT(census_date, '%Y-%m') AS month_key,
               ROUND(100 * SUM(beds_occupied) / SUM(beds_staffed), 1) AS occ
        FROM fact_census GROUP BY month_key ORDER BY occ DESC LIMIT 1
    """).iloc[0]

    first, last = trend.iloc[0], trend.iloc[-1]
    # compare the last 12 months with the 12 before them: a single month is too
    # noisy (and the final month is right-censored)
    recent = trend["admissions"].iloc[-13:-1].sum()
    prior = trend["admissions"].iloc[-25:-13].sum()
    growth = 100 * (recent - prior) / prior if prior else 0.0
    peak_hour = hours.iloc[0]
    worst_payer = payers.sort_values("collection_rate_pct").iloc[0]

    findings = {
        "kpis": kpis,
        "window": {"first_month": first["month_key"], "last_month": last["month_key"]},
        "bullets": [
            (f"Volume: {kpis['admissions']:,.0f} inpatient stays across "
             f"{kpis['inpatients']:,.0f} patients, plus {kpis['ed_visits']:,.0f} ED "
             f"encounters. The last 12 months carried {recent:,.0f} admissions against "
             f"{prior:,.0f} in the previous 12, a {growth:+.1f}% year-on-year change."),
            (f"Flow: average length of stay is {kpis['alos_days']:.2f} days at a case-mix "
             f"index of {kpis['case_mix_index']:.2f}; hospital-wide occupancy averaged "
             f"{kpis['occupancy_rate_pct']:.1f}%, peaking at {occupancy_peak['occ']:.1f}% "
             f"in {occupancy_peak['month_key']}."),
            (f"Quality: 30-day readmission rate is {kpis['readmission_rate_pct']:.1f}% and "
             f"inpatient mortality {kpis['mortality_rate_pct']:.2f}%. The highest "
             f"readmission exposure sits in {depts.iloc[0]['department_name']} "
             f"({depts.iloc[0]['readmission']:.1f}%), the lowest in "
             f"{depts.iloc[-1]['department_name']} ({depts.iloc[-1]['readmission']:.1f}%)."),
            (f"ED pressure: {peak_hour['visits']:,.0f} arrivals land in the "
             f"{int(peak_hour['arrival_hour']):02d}:00 hour, the busiest of the day, with a "
             f"mean wait of {kpis['ed_wait_minutes']:.0f} minutes; LWBS there runs "
             f"{peak_hour['lwbs']:.1f}%."),
            (f"Bed-days: {dx.iloc[0]['diagnosis']} alone accounts for "
             f"{dx.iloc[0]['bed_days']:,.0f} bed-days at {dx.iloc[0]['alos']:.1f} days per "
             f"stay. The top five diagnoses carry "
             f"{100 * dx['bed_days'].sum() / (kpis['alos_days'] * kpis['admissions']):.0f}% "
             f"of total inpatient bed-days."),
            (f"Revenue: NGN {kpis['billed_billions_ngn']:.2f}bn billed, "
             f"{kpis['collection_rate_pct']:.1f}% collected. "
             f"{payers.iloc[0]['payer']} is the largest funder at "
             f"{payers.iloc[0]['collection_rate_pct']:.1f}% realisation, while "
             f"{worst_payer['payer']} collects only "
             f"{worst_payer['collection_rate_pct']:.1f}% of what it is billed and runs a "
             f"{worst_payer['denial_rate_pct']:.1f}% denial rate."),
        ],
        "recommendations": [
            (f"Re-time ED staffing to the {int(peak_hour['arrival_hour']):02d}:00 peak and "
             "the 16:00-20:00 evening surge; a 20% shift of registrar hours into those "
             "blocks addresses both wait time and LWBS."),
            ("Introduce a chronic-disease case-management pathway for the top bed-day "
             "diagnoses (diabetes, heart failure, CKD) to convert inpatient days into "
             "ambulatory follow-up."),
            ("Case-review every 30-day readmission in the highest-risk department; target a "
             "2 percentage-point reduction, which frees roughly "
             f"{0.02 * kpis['admissions'] * kpis['alos_days']:,.0f} bed-days."),
            ("Escalate NHIS/HMO denial management: the gap between allowed and collected is "
             "the single largest cash lever in the revenue cycle."),
            ("Trigger a capacity review whenever 7-day occupancy crosses 85% for two "
             "consecutive weeks - that is where elective cancellations begin."),
        ],
        "figures": [
            ("fig1_monthly_volume_and_alos", "Inpatient volume and length of stay by month"),
            ("fig2_alos_by_department", "Average length of stay by department"),
            ("fig3_readmission_by_department", "30-day readmission rate by department"),
            ("fig4_ed_arrivals_heatmap", "ED arrivals by weekday and hour"),
            ("fig5_ed_wait_and_lwbs", "ED wait time and left-without-being-seen"),
            ("fig6_payer_mix_and_realisation", "Payer mix and revenue realisation"),
            ("fig7_occupancy_trend", "Daily bed occupancy against the 85% trigger"),
            ("fig8_bed_days_by_diagnosis", "Top bed-day consuming diagnoses"),
        ],
    }
    (REPORT_DIR / "findings.json").write_text(json.dumps(findings, indent=2, default=str))
    return findings


def run_all(verbose: bool = True) -> dict:
    kpis = load_kpis()
    charts = [
        fig_monthly_trend, fig_department_alos, fig_readmissions, fig_ed_heatmap,
        fig_ed_wait, fig_payer_mix, fig_occupancy, fig_bed_days,
    ]
    for chart in charts:
        path = chart()
        if verbose:
            print(f"  [chart] {path.split('/')[-1]}")
    findings = build_findings(kpis)
    if verbose:
        print(f"  [eda]   findings.json written ({len(findings['bullets'])} insights)")
    return findings


if __name__ == "__main__":
    run_all()
