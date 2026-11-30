"""
PumpBrain — finding wasted electricity in pumped irrigation (hackathon demo).

Run:  streamlit run app.py

Layout of this file:
  1. Sidebar: every assumption (defaults from config.py)
  2. Calculations (calculations.py) on real weather (data_sources.py)
  3. Header + four tabs: Overview, Plan, Fix, Assumptions & Sources
Look and feel: .streamlit/config.toml (theme) and charts.py (chart style).
"""

from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

import calculations as calc
import charts
import config
import report
from data_sources import load_weather

st.set_page_config(page_title="PumpBrain", page_icon="💧", layout="wide")


@st.cache_data(ttl=600, show_spinner="Loading weather data…")
def get_weather(lat: float, lon: float, start: date, end: date):
    """Cached for 10 minutes: fast reruns, and an offline result is retried later."""
    return load_weather(lat, lon, start, end)


# --- number formats (one style everywhere) ----------------------------------
def fmt(value: float, decimals: int = 0) -> str:
    """Number with thousands separators, e.g. 1,234,567."""
    return f"{value:,.{decimals}f}"


def tag(label: str) -> str:
    """Small grey data tag for widget labels, e.g. SAMPLE / ASSUMPTION / REAL."""
    return f":gray[{label}]"


def kpi_card(col, label: str, value: str, unit: str, detail: str = "", help: str | None = None):
    """
    KPI card: a short label (never cut off, even on medium screens), the big number,
    then its unit and one detail line inside the same bordered card.
    """
    with col.container(border=True):
        st.metric(label, value, help=help)
        st.caption(f"**{unit}**" + (f"  \n{detail}" if detail else ""))


def chart_title(text: str, note: str = ""):
    """Chart titles state the message; shown above the chart, not inside it."""
    st.markdown(f"##### {text}")
    if note:
        st.caption(note)


def nice_date(d: date) -> str:
    return f"{d.day} {d:%b %Y}"


def nice_day(d: date) -> str:
    return f"{d.day} {d:%b}"


# ===========================================================================
# 1. SIDEBAR — all assumptions, grouped
# ===========================================================================
sb = st.sidebar
sb.header("Assumptions")
sb.caption("Grey tags show where each value comes from: REAL (published or live data), "
           "ASSUMPTION (to confirm in a pilot) or SAMPLE (illustrative).")

with sb.expander("Location & season", expanded=False):
    lat = st.number_input("Latitude (°)", -90.0, 90.0, config.DEFAULT_LAT, 0.1, format="%.2f")
    lon = st.number_input("Longitude (°)", -180.0, 180.0, config.DEFAULT_LON, 0.1, format="%.2f")
    latest = date.today() - timedelta(days=6)  # the archive lags a few days behind
    start = st.date_input("Start date", config.DEFAULT_START, max_value=latest)
    end = st.date_input("End date", min(config.DEFAULT_END, latest), max_value=latest)
    st.caption(f"Default: {config.DEFAULT_LOCATION_NAME}. Weather: Open-Meteo (REAL).")
if end <= start:
    st.error("End date must be after the start date.")
    st.stop()

with sb.expander("Crop: cotton (FAO-56)", expanded=False):
    default_planting = date(start.year, config.DEFAULT_PLANTING_DATE.month,
                            config.DEFAULT_PLANTING_DATE.day)
    planting = st.date_input(f"Planting date {tag('ASSUMPTION')}", default_planting,
                             key=f"planting_{start.year}")
    c1, c2, c3 = st.columns(3)
    kc_ini = c1.number_input("Kc initial", 0.1, 1.5, config.KC_INI, 0.05)
    kc_mid = c2.number_input("Kc mid", 0.1, 1.5, config.KC_MID, 0.05)
    kc_end = c3.number_input("Kc end", 0.1, 1.5, config.KC_END, 0.05)
    c1, c2 = st.columns(2)
    l_ini = c1.number_input("Initial (days)", 1, 200, config.STAGE_INI_DAYS)
    l_dev = c2.number_input("Development (days)", 1, 200, config.STAGE_DEV_DAYS)
    l_mid = c1.number_input("Mid-season (days)", 1, 200, config.STAGE_MID_DAYS)
    l_late = c2.number_input("Late season (days)", 1, 200, config.STAGE_LATE_DAYS)
    st.caption("REAL: Kc from FAO-56 Table 12, stage lengths from Table 11.")

with sb.expander("Water & efficiencies", expanded=True):
    area = st.number_input(f"Irrigated area (ha) {tag('SAMPLE')}", 100, 500_000,
                           config.IRRIGATED_AREA_HA, 500)
    rain_eff = st.slider(f"Rain the crop can use (share) {tag('ASSUMPTION')}", 0.0, 1.0,
                         config.RAIN_EFF_FACTOR, 0.05)
    gw_pct = st.slider(f"Groundwater & soil contribution (%) {tag('ASSUMPTION')}", 0, 80,
                       int(round(config.GW_SOIL_CONTRIBUTION * 100)), 5,
                       help="Share of the crop's water from shallow groundwater and soil "
                            "moisture. Net irrigation need = max(0, ETc − effective rain) × "
                            f"(1 − contribution). {config.GW_SOIL_NOTE}")
    field_eff = st.slider(f"Field efficiency {tag('ASSUMPTION')}", 0.3, 1.0,
                          config.FIELD_EFFICIENCY, 0.01)
    canal_eff = st.slider(f"Canal efficiency {tag('ASSUMPTION')}", 0.3, 1.0,
                          config.CANAL_EFFICIENCY, 0.01,
                          help="Default: mix of lined and unlined canals.")

BASELINE_NAMES = {"monthly": "Monthly schedule",
                  "peak": "Fixed schedule (peak-sized, upper bound)",
                  "flat": "Flat design norm"}

with sb.expander("Baseline: today's pumping", expanded=True):
    baseline_mode = st.radio("Type", list(BASELINE_NAMES), index=0,
                             format_func=BASELINE_NAMES.get)
    peak_info = st.empty()  # filled after the calculation (needs the weather)
    flat_allowance = config.DESIGN_ALLOWANCE_L_S_HA
    if baseline_mode == "flat":
        flat_allowance = st.number_input(f"Design allowance (l/s/ha) {tag('ASSUMPTION')}",
                                         0.05, 3.0, config.DESIGN_ALLOWANCE_L_S_HA, 0.01,
                                         format="%.2f")
    monthly = dict(config.DEFAULT_MONTHLY_ALLOWANCE_L_S_HA)  # also used by the comparison table
    if baseline_mode == "monthly":
        months = sorted({d.month for d in pd.date_range(start, end)})
        default_sched = config.DEFAULT_MONTHLY_ALLOWANCE_L_S_HA
        sched = pd.DataFrame({"Month": [date(2000, m, 1).strftime("%B") for m in months],
                              "l/s/ha": [default_sched.get(m, flat_allowance) for m in months]})
        edited = st.data_editor(sched, hide_index=True, width="stretch",
                                disabled=["Month"], key=f"monthly_{start}_{end}",
                                column_config={"l/s/ha": st.column_config.NumberColumn(
                                    "Allowance (l/s/ha)", min_value=0.0, max_value=5.0,
                                    step=0.01, format="%.2f")})
        monthly = {m: float(v) for m, v in
                   zip(months, edited["l/s/ha"].fillna(flat_allowance))}
        st.caption("1 l/s/ha = 86.4 m³/ha per day. Edit to enter a station's real schedule.")
    if baseline_mode == "flat":
        st.caption(f"{flat_allowance:.2f} l/s/ha = "
                   f"{calc.l_s_ha_to_m3_ha_day(flat_allowance):.2f} m³/ha per day")

with sb.expander("Pump", expanded=True):
    lift = st.number_input(f"Pump lift (m) {tag('SAMPLE')}", 1.0, 300.0, config.PUMP_LIFT_M, 1.0)
    pump_eff = st.slider(f"Pump efficiency {tag('ASSUMPTION')}", 0.3, 0.9,
                         config.PUMP_EFFICIENCY, 0.01)
    st.caption(f"Energy per m³ = {lift:.0f} ÷ (367 × {pump_eff:.2f}) = "
               f"{calc.energy_per_m3(lift, pump_eff):.3f} kWh/m³")

with sb.expander("Prices & CO₂", expanded=True):
    tariff = st.number_input(f"Tariff (UZS/kWh) {tag('REAL')}", 1, 10_000,
                             config.TARIFF_UZS_PER_KWH, 50,
                             help="Official base tariff for legal entities incl. VAT, "
                                  "from 1 June 2026 (Resolution No. 243).")
    usd_rate = st.number_input(f"Exchange rate (UZS/USD) {tag('REAL')}", 1, 100_000,
                               config.USD_RATE_UZS, 10,
                               help=f"Central Bank of Uzbekistan rate, {config.USD_RATE_DATE}.")
    emission = st.number_input(f"Grid CO₂ factor (kg/kWh) {tag('REAL')}", 0.0, 1.5,
                               config.GRID_EMISSION_KG_PER_KWH, 0.01, format="%.3f",
                               help="UNFCCC standardized baseline ASB0003 for Uzbekistan "
                                    "(combined margin, 2013).")
    water_value = st.number_input(f"Water value, Fix tab (USD/m³) {tag('SAMPLE')}", 0.0, 1.0,
                                  config.WATER_VALUE_USD_PER_M3, 0.005, format="%.3f")

settings = calc.PlanSettings(
    planting_date=planting, stage_days=(int(l_ini), int(l_dev), int(l_mid), int(l_late)),
    kc_ini=kc_ini, kc_mid=kc_mid, kc_end=kc_end, rain_eff_factor=rain_eff,
    gw_contribution=gw_pct / 100, area_ha=area,
    field_eff=field_eff, canal_eff=canal_eff, baseline_type=baseline_mode,
    design_allowance_l_s_ha=flat_allowance,
    monthly_allowance_l_s_ha=monthly, lift_m=lift, pump_eff=pump_eff, tariff_uzs=tariff,
    usd_rate=usd_rate, emission_kg_per_kwh=emission,
)
location = dict(lat=lat, lon=lon, start=start, end=end)

# ===========================================================================
# 2. CALCULATIONS
# ===========================================================================
try:
    weather, weather_note = get_weather(lat, lon, start, end)
except RuntimeError as error:
    st.error(str(error))
    st.stop()

daily = calc.compute_daily_plan(weather, settings)
totals = calc.season_totals(daily, settings)

# One-line description of the baseline in use (sidebar, Overview, summary)
peak_from, peak_to = (date(2000, m, d) for m, d in config.PEAK_PERIOD)
peak_span = f"{nice_day(peak_from)} – {nice_day(peak_to)}"  # "1 Jun – 31 Aug"
if totals["baseline_type_used"] == "peak":
    baseline_text = (f"{config.PEAK_BASELINE_LABEL} "
                     f"({totals['baseline_l_s_ha']:.2f} l/s/ha = average need at the pump, "
                     f"{peak_span}.)")
    peak_info.caption(f":gray[{config.PEAK_BASELINE_LABEL}]  \n"
                      f"= **{totals['baseline_l_s_ha']:.2f} l/s/ha** "
                      f"({calc.l_s_ha_to_m3_ha_day(totals['baseline_l_s_ha']):,.1f} m³/ha per day): "
                      f"average need at the pump, {peak_span}, on every irrigation day.")
elif baseline_mode == "peak":  # no summer days in the data -> flat fallback
    baseline_text = f"Flat design norm {flat_allowance:.2f} l/s/ha (no {peak_span} days in the data)."
    peak_info.caption(f":orange[No {peak_span} days in the selected dates: using the flat "
                      f"{flat_allowance:.2f} l/s/ha norm instead.]")
elif baseline_mode == "monthly":
    baseline_text = (config.MONTHLY_BASELINE_LABEL if report.is_default_schedule(settings)
                     else "Monthly schedule edited in the sidebar (USER VALUE).")
    peak_info.caption(f":gray[{baseline_text}]")
else:
    baseline_text = f"Flat design norm {flat_allowance:.2f} l/s/ha (ASSUMPTION)."
offline = "not reachable" in weather_note
used_default = "saved default" in weather_note  # offline AND nothing saved for this choice

# ===========================================================================
# 3. HEADER (describes the data actually used, not just the sidebar choice)
# ===========================================================================
if used_default:
    shown_lat, shown_lon = config.DEFAULT_LAT, config.DEFAULT_LON
else:
    shown_lat, shown_lon = lat, lon
is_default_place = (round(shown_lat, 2), round(shown_lon, 2)) == (config.DEFAULT_LAT, config.DEFAULT_LON)
place = (f"{config.DEFAULT_LOCATION_NAME} ({shown_lat:.2f}° N, {shown_lon:.2f}° E)"
         if is_default_place else f"{shown_lat:.2f}°, {shown_lon:.2f}°")
data_start, data_end = weather["date"].min().date(), weather["date"].max().date()
source = "Open-Meteo, saved copy" if offline else "Open-Meteo (live)"

st.title("PumpBrain")
st.markdown("Finding wasted electricity in pumped irrigation")
st.caption(f"Weather: {source} · {place} · Season {nice_date(data_start)} – {nice_date(data_end)}")
if used_default:
    st.warning("Offline, and no saved weather for the selected location and dates. "
               "Showing the saved default instead: "
               f"{config.DEFAULT_LOCATION_NAME}, {nice_date(data_start)} – {nice_date(data_end)}.",
               icon=":material/cloud_off:")
elif offline:
    st.caption(f":orange[Offline: {weather_note}]")

if totals["irrigation_days"] == 0:
    st.error("The crop season does not overlap the weather dates "
             f"({nice_date(data_start)} – {nice_date(data_end)}). Check the planting date.")
    st.stop()

tab_overview, tab_plan, tab_fix, tab_sources = st.tabs(
    ["Overview", "Plan", "Fix", "Assumptions & Sources"])

# ---------------------------------------------------------------------------
# FIX tab (built first: the Overview and the summary use its top section)
# ---------------------------------------------------------------------------
with tab_fix:
    st.subheader("Fix: which canal section to repair first")
    st.markdown("Water lost **after a pump** has already cost electricity to lift. "
                "So a small leak below a pump can be worth more than a big leak on a gravity canal.")
    st.caption("All canal data below are SAMPLE values. Edit the table to try your own.")

    tariff_usd = tariff / usd_rate
    sample_df = pd.DataFrame(config.SAMPLE_CANAL_SECTIONS).drop(columns="water_value_usd_per_m3")
    sections = st.data_editor(
        sample_df, num_rows="dynamic", hide_index=True, width="stretch", key="sections",
        column_config={
            "name": st.column_config.TextColumn("Section", width="large"),
            "length_km": st.column_config.NumberColumn("Length (km)", min_value=0.0, format="%.1f"),
            "loss_m3_per_year": st.column_config.NumberColumn("Loss (m³/year)", min_value=0,
                                                              format="localized"),
            "is_after_pump": st.column_config.CheckboxColumn("After a pump"),
            "cumulative_lift_m": st.column_config.NumberColumn("Lift before it (m)", min_value=0.0,
                                                               format="%.0f"),
            "pump_efficiency": st.column_config.NumberColumn("Pump efficiency", min_value=0.05,
                                                             max_value=1.0, format="%.2f"),
            "repair_cost_usd": st.column_config.NumberColumn("Repair cost (USD)", min_value=1,
                                                             format="localized"),
        },
    )
    # Skip incomplete rows (no loss, or no repair cost) and fill safe defaults
    sections, skipped = calc.clean_sections(sections, config.PUMP_EFFICIENCY)
    sections["water_value_usd_per_m3"] = water_value
    if skipped:
        st.caption(f":orange[{skipped} row(s) skipped: each section needs a loss and a "
                   "repair cost above 0 USD.]")

    fix = calc.compute_fix_table(sections, tariff_usd) if len(sections) else None
    top_fix = None
    if fix is None:
        st.info("Add at least one complete canal section.")
    else:
        c1, c2 = st.columns([1, 2])
        mode = c1.radio("Rank by", calc.RANK_MODES, index=0)
        weight = c2.slider("Combined: weight on energy (rest on water)", 0.0, 1.0, 0.7, 0.05,
                           disabled=(mode != "Combined"))
        ranked = calc.rank_sections(fix, mode, weight)
        top_fix = ranked.iloc[0].to_dict()

        # Result table: numbers right-aligned with separators; top section highlighted
        show = pd.DataFrame({
            "Rank": ranked["rank"],
            "Section": ranked["name"],
            "Energy lost (kWh/yr)": ranked["energy_lost_kwh_per_year"],
            "Cost of loss (USD/yr)": ranked["annual_cost_usd"],
            "kWh saved per USD": ranked["kwh_saved_per_usd"],
            "m³ saved per USD": ranked["m3_saved_per_usd"],
            "Payback (years)": ranked["payback_years"].where(ranked["payback_years"] < 1e9),
            "Score (0–1)": ranked["score"],
        })
        styled = (show.style
                  .format({"Energy lost (kWh/yr)": "{:,.0f}", "Cost of loss (USD/yr)": "{:,.0f}",
                           "kWh saved per USD": "{:,.3f}", "m³ saved per USD": "{:,.2f}",
                           "Payback (years)": "{:,.1f}", "Score (0–1)": "{:.2f}"},
                          na_rep="never")
                  .apply(lambda row: ["background-color: #eaf2fc; font-weight: 600"] * len(row)
                         if row.name == 0 else [""] * len(row), axis=1))
        st.dataframe(styled, hide_index=True, width="stretch")
        st.caption("Highlighted row = top-ranked section. Payback “never” = the loss costs nothing "
                   "(gravity section with no water value).")

        # Why the top section wins (2–3 sentences)
        top = ranked.iloc[0]
        biggest = fix.loc[fix["loss_m3_per_year"].idxmax()]
        if top["is_after_pump"] and top["section_id"] != biggest["section_id"]:
            reason = ("it is gravity-fed, so fixing it saves no electricity"
                      if not biggest["is_after_pump"] else "it saves less energy per dollar")
            st.success(
                f"**Why {top['name']} ranks first:** every m³ lost there was already lifted "
                f"{top['cumulative_lift_m']:.0f} m ({top['kwh_per_m3']:.3f} kWh/m³). "
                f"Each USD of repair saves {top['kwh_saved_per_usd']:.2f} kWh every year. "
                f"{biggest['name']} loses more water ({fmt(biggest['loss_m3_per_year'])} m³/yr), "
                f"but {reason}.", icon=":material/check_circle:")
        else:
            st.info(f"**Top section: {top['name']}** · score {top['score']:.2f} · payback "
                    f"{calc.format_payback(top['payback_years'])}.", icon=":material/info:")

        # Side by side: ranking without vs with energy
        with_mode = "Energy only" if mode == "Water only" else mode
        water_rank = calc.rank_sections(fix, "Water only")
        energy_rank = calc.rank_sections(fix, with_mode, weight)
        moved_up = water_rank.iloc[0]["section_id"] != energy_rank.iloc[0]["section_id"]
        st.divider()
        chart_title(f"Counting energy moves {energy_rank.iloc[0]['name']} to the top" if moved_up
                    else "The ranking with and without energy",
                    "Left: water only. Right: with energy counted. Blue = section after a pump.")
        left, right = st.columns(2)
        with left:
            st.markdown("**Without energy** · water saved per USD")
            st.plotly_chart(charts.ranking_chart(water_rank, "m3_saved_per_usd",
                                                 "m³/yr per USD"),
                            width="stretch", config=charts.PNG_CONFIG)
        with right:
            if with_mode == "Energy only":
                st.markdown("**With energy** · electricity saved per USD")
                fig = charts.ranking_chart(energy_rank, "kwh_saved_per_usd",
                                           "kWh/yr per USD", ",.3f")
            else:
                st.markdown(f"**With energy** · combined score ({weight:.0%} energy)")
                fig = charts.ranking_chart(energy_rank, "score", "Score (0–1)")
            st.plotly_chart(fig, width="stretch", config=charts.PNG_CONFIG)

        # Join on the unique section_id (two sections may share a name)
        moves = water_rank[["section_id", "name", "rank"]].merge(
            energy_rank[["section_id", "rank"]], on="section_id",
            suffixes=(" without energy", " with energy")).drop(columns="section_id")
        moves["Change"] = [("▲ " if d > 0 else "▼ " if d < 0 else "– ") + (str(abs(d)) if d else "")
                           for d in moves["rank without energy"] - moves["rank with energy"]]
        st.dataframe(moves.rename(columns={"name": "Section", "rank without energy": "Rank without energy",
                                           "rank with energy": "Rank with energy"})
                     .sort_values("Rank with energy"), hide_index=True, width="stretch")
        st.caption(f"Tariff used: {tariff:,} UZS/kWh ÷ {usd_rate:,} UZS/USD = "
                   f"{tariff_usd:.4f} USD/kWh (same values as the Plan tab). "
                   "Scores are scaled so the best section = 1.")

# ---------------------------------------------------------------------------
# results_summary.md (used by the download buttons)
# ---------------------------------------------------------------------------
assumptions = report.assumptions_table(settings, location, totals, water_value)
summary_md = report.summary_markdown(totals, settings, assumptions, weather_note, top_fix)


def save_summary_locally(text: str):
    """Also write results_summary.md next to app.py (skipped on read-only disks)."""
    try:
        (Path(__file__).parent / "results_summary.md").write_text(text, encoding="utf-8")
    except OSError:
        pass


def summary_button(key: str):
    # args= passes the exact text that was downloaded to the save callback
    st.download_button("Download results_summary.md", summary_md, file_name="results_summary.md",
                       mime="text/markdown", key=key, on_click=save_summary_locally,
                       args=(summary_md,), icon=":material/download:")


def disclaimer():
    st.info(config.DISCLAIMER, icon=":material/info:")


# ---------------------------------------------------------------------------
# OVERVIEW tab
# ---------------------------------------------------------------------------
with tab_overview:
    st.markdown(
        "Irrigation pumps in Uzbekistan use about **7 billion kWh a year**, and much of it is wasted. "
        "PumpBrain compares the water crops **need**, the water **pumped** and the water "
        "**delivered**, then plans pumping to follow need and ranks canal repairs by energy saved."
    )
    st.markdown(f"**Season results for one sample station of {fmt(area)} ha**")
    st.caption(f"Real weather + SAMPLE station values ({lift:.0f} m lift). "
               f"Baseline: {baseline_text} Illustrative, not measured.")

    pct_saved = totals["saved_pct_of_baseline"]
    best = config.PUMP_EFF_BEST
    k1, k2, k3, k4 = st.columns(4)
    kpi_card(k1, "Water saved", fmt(totals["saved_m3"] / 1e6, 2), "million m³",
             f"{pct_saved:.1%} of baseline",
             help="Baseline pumping minus planned pumping, summed over the season.")
    kpi_card(k2, "Energy saved", fmt(totals["saved_kwh"] / 1000), "MWh electricity",
             f"range {fmt(totals['saved_kwh_low'] / 1000)}–{fmt(totals['saved_kwh_high'] / 1000)} MWh",
             help=f"Water saved × {totals['kwh_per_m3']:.3f} kWh/m³ (pump efficiency "
                  f"{pump_eff:.2f} from the sidebar). The range runs from a good pump "
                  f"(efficiency {best}) to the sidebar efficiency.")
    kpi_card(k3, "Money saved", fmt(totals["saved_uzs"] / 1e6), "million UZS",
             f"≈ {fmt(totals['saved_usd'])} USD", help="Electricity saved × tariff")
    kpi_card(k4, "CO₂ avoided", fmt(totals["co2_avoided_t"]), "t CO₂",
             f"at {emission:.3f} kg/kWh", help="Electricity saved × grid emission factor")

    if totals["shortage_days"]:
        st.warning(
            f"**{totals['shortage_days']} of {totals['irrigation_days']} days: crops may need more "
            f"water than the baseline gives** (gap {fmt(totals['shortage_gap_m3'] / 1e6, 1)} million m³). "
            "PumpBrain keeps today's pumping on these days. They are a warning, not a saving.",
            icon=":material/warning:")
    else:
        st.caption("No shortage days: the baseline covers crop need on every irrigation day.")

    chart_title(f"PumpBrain pumps {pct_saved:.0%} less water over the season" if totals["saved_m3"]
                else "No savings with these settings: crop need is above the baseline every day",
                "Season totals. Delivered = pumped × canal efficiency.")
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.plotly_chart(charts.water_balance_chart(totals), width="stretch",
                        config=charts.PNG_CONFIG)
    with right:
        st.markdown(
            f"- Savings come from **{totals['saving_days']} low-need days** "
            "(spring, autumn, after rain).\n"
            f"- Canals deliver **{canal_eff:.0%}** of what is pumped.\n"
            f"- Fields use **{field_eff:.0%}** of what is delivered, so delivered water must be "
            "**above** the crop-need line to fully meet need."
        )
        summary_button("dl_overview")
    disclaimer()

# ---------------------------------------------------------------------------
# PLAN tab
# ---------------------------------------------------------------------------
with tab_plan:
    st.subheader("Plan: pump what the crop needs")
    st.markdown("PumpBrain never asks a station to pump more than today. "
                "It only cuts pumping on days when crops need less water.")

    # Tomorrow's plan card (illustrative: last irrigation day in the data)
    last = daily[daily["in_season"]].iloc[-1]
    with st.container(border=True):
        st.caption(f"TOMORROW'S PLAN · illustrative, based on {last['date']:%d %B %Y} "
                   "(last crop day in the data; a real system would use a forecast)")
        if last["shortage"]:
            st.markdown(f"#### Keep the baseline: pump {fmt(last['planned_m3'])} m³")
            st.markdown(f":orange[**Warning:**] crops may need about "
                        f"**{fmt(last['shortage_gap_m3'])} m³ more** than the baseline gives.")
        else:
            st.markdown(f"#### Pump {fmt(last['planned_m3'])} m³")
            st.markdown(f"That is **{fmt(last['saved_m3'])} m³ less** than the baseline "
                        f"({fmt(last['baseline_m3'])} m³) and saves about "
                        f"**{fmt(last['saved_kwh'])} kWh**.")

    chart_title(f"PumpBrain cuts pumping on {totals['saving_days']} low-need days"
                + (" and keeps the baseline when crops need more" if totals["shortage_days"] else "")
                if totals["saving_days"] else "No low-need days: PumpBrain keeps today's pumping",
                "Hover for daily values. Camera icon (top right of the chart) = download PNG.")
    st.plotly_chart(charts.plan_chart(daily), width="stretch", config=charts.PNG_CONFIG)

    st.markdown("**Season totals per hectare**")
    c1, c2, c3, c4 = st.columns(4)
    kpi_card(c1, "Net crop need", fmt(totals["net_need_m3_per_ha"]), "m³/ha",
             "at the root zone")
    kpi_card(c2, "Need at pump", fmt(totals["recommended_m3_per_ha"]), "m³/ha",
             "incl. losses",
             help=f"Net need ÷ (field {field_eff:.2f} × canal {canal_eff:.2f})")
    kpi_card(c3, "Baseline", fmt(totals["baseline_m3_per_ha"]), "m³/ha", "today's pumping")
    kpi_card(c4, "PumpBrain plan", fmt(totals["planned_m3_per_ha"]), "m³/ha",
             f"{fmt(totals['baseline_m3_per_ha'] - totals['planned_m3_per_ha'])} less")

    with st.expander(f"Shortage days ({totals['shortage_days']}): need above the baseline",
                     icon=":material/warning:"):
        short = daily[daily["shortage"]]
        if short.empty:
            st.write("No shortage days with the current settings.")
        else:
            m3_cols = ["Net crop need (m³)", "Need at the pump (m³)", "Baseline (m³)", "Gap (m³)"]
            st.dataframe(pd.DataFrame({
                "Date": short["date"].dt.date,
                m3_cols[0]: short["net_need_m3"].round(0),
                m3_cols[1]: short["recommended_m3"].round(0),
                m3_cols[2]: short["baseline_m3"].round(0),
                m3_cols[3]: short["shortage_gap_m3"].round(0),
            }), hide_index=True, width="stretch",
                column_config={c: st.column_config.NumberColumn(format="localized") for c in m3_cols})

    with st.expander("Daily data table", icon=":material/table:"):
        table = pd.DataFrame({
            "Date": daily["date"].dt.date,
            "ET0 (mm)": daily["et0_mm"], "Rain (mm)": daily["rain_mm"], "Kc": daily["kc"],
            "ETc (mm)": daily["etc_mm"], "Net need (mm)": daily["net_need_mm"],
            "Net need (m³)": daily["net_need_m3"].round(0),
            "Need at pump (m³)": daily["recommended_m3"].round(0),
            "Baseline (m³)": daily["baseline_m3"].round(0),
            "Plan (m³)": daily["planned_m3"].round(0),
            "Saved (m³)": daily["saved_m3"].round(0),
            "Saved (kWh)": daily["saved_kwh"].round(0),
            "Shortage": daily["shortage"],
        })
        cfg = {c: st.column_config.NumberColumn(format="%.2f")
               for c in ["ET0 (mm)", "Rain (mm)", "Kc", "ETc (mm)", "Net need (mm)"]}
        cfg.update({c: st.column_config.NumberColumn(format="localized")
                    for c in ["Net need (m³)", "Need at pump (m³)", "Baseline (m³)", "Plan (m³)",
                              "Saved (m³)", "Saved (kWh)"]})
        st.dataframe(table, hide_index=True, width="stretch", column_config=cfg)

# ---------------------------------------------------------------------------
# ASSUMPTIONS & SOURCES tab
# ---------------------------------------------------------------------------
with tab_sources:
    st.subheader("Assumptions & Sources")
    disclaimer()
    st.markdown("**Core rule:** PumpBrain never asks a station to pump more than today. On days "
                "when crops need more, it keeps today's pumping and shows a shortage warning.")
    st.table(assumptions.set_index("Parameter"))  # static table: every row visible
    st.caption("REAL = published source or live data · SAMPLE = illustrative · "
               "ASSUMPTION = to confirm in a pilot · USER VALUE = changed in the sidebar.")

    st.markdown("#### Why this baseline")
    st.markdown(
        "Stations pump on a fixed schedule, not to daily crop need. The default baseline is a "
        "SAMPLE monthly schedule about 33% above crop need, in line with Fergana field trials where "
        "ET-based scheduling saved 25–34% of water. **Results depend strongly on the baseline**, so "
        "all three are shown below with the same weather and settings. The peak-sized schedule is "
        "an upper-bound scenario; the flat 0.40 l/s/ha norm is below summer need."
    )
    st.caption(config.MONTHLY_BASELINE_LABEL)
    compare = []
    for kind in ("monthly", "peak", "flat"):
        s_k = replace(settings, baseline_type=kind)
        t_k = calc.season_totals(calc.compute_daily_plan(weather, s_k), s_k)
        compare.append({
            "Baseline": BASELINE_NAMES[kind],
            "Baseline (l/s/ha)": t_k["baseline_l_s_ha"],
            "Baseline (m³/ha)": round(t_k["baseline_m3_per_ha"]),
            "Water saved (million m³)": t_k["saved_m3"] / 1e6,
            "Saved (% of baseline)": 100 * t_k["saved_pct_of_baseline"],
            "Electricity saved (MWh)": round(t_k["saved_kwh"] / 1000),
            "Saving days": t_k["saving_days"],
            "Shortage days": t_k["shortage_days"],
        })
    st.dataframe(pd.DataFrame(compare), hide_index=True, width="stretch", column_config={
        "Baseline (l/s/ha)": st.column_config.NumberColumn(format="%.2f"),
        "Baseline (m³/ha)": st.column_config.NumberColumn(format="localized"),
        "Water saved (million m³)": st.column_config.NumberColumn(format="%.1f"),
        "Saved (% of baseline)": st.column_config.NumberColumn(format="%.1f%%"),
        "Electricity saved (MWh)": st.column_config.NumberColumn(format="localized"),
    })

    st.markdown("#### What a pilot must measure")
    st.markdown(
        f"- **Efficiencies.** Need at the pump = net need ÷ {field_eff * canal_eff:.2f} "
        f"(about {1 / (field_eff * canal_eff):.1f}× net need). Measure real field and canal losses.\n"
        f"- **Groundwater & soil contribution** ({gw_pct}% here). Depends on water-table depth; "
        "check with local hydromodule data or soil-moisture readings.\n"
        "- **The real baseline.** Replace the SAMPLE monthly schedule with the station's own "
        "pumping records or meter data.\n"
        "- **kWh saved.** Verify with the pump's electricity meter while farmers get the same water.\n"
        "- **Weather.** Open-Meteo ET0 is model-based; a local weather station would improve it."
    )
    st.markdown("#### Formulas")
    st.markdown(
        "- ETc = Kc × ET0 (mm/day); Kc follows the FAO-56 four-stage curve (Eq. 66)\n"
        "- Net need = max(0, ETc − rain factor × rain) × (1 − groundwater & soil contribution); "
        "1 mm over 1 ha = 10 m³\n"
        "- Baseline = allowance (l/s/ha) × 86.4 × area (1 l/s/ha = 86.4 m³/ha/day); monthly: "
        f"allowance of that month; peak-sized: average need at the pump over {peak_span}\n"
        "- Plan = min(need at the pump, baseline); saved = baseline − plan\n"
        "- Energy per m³ = lift ÷ (367 × pump efficiency)\n"
        "- Fix: kWh/yr = loss × energy per m³ (0 on gravity sections); payback = repair cost ÷ "
        "annual cost of loss"
    )
    st.markdown("#### Sources")
    st.markdown(
        "- Allen, R.G. et al. (1998). *Crop evapotranspiration*, FAO Irrigation and Drainage Paper 56, "
        "Ch. 6, Tables 11–12. https://www.fao.org/4/x0490e/x0490e0b.htm\n"
        "- Open-Meteo Historical Weather API. https://open-meteo.com/en/docs/historical-weather-api\n"
        "- Tariff: Cabinet of Ministers of Uzbekistan, Resolution No. 243 of 15 May 2026 "
        "(1,100 UZS/kWh incl. VAT for legal entities from 1 June 2026).\n"
        f"- Exchange rate: Central Bank of Uzbekistan, {config.USD_RATE_DATE}. https://cbu.uz\n"
        "- Grid CO₂ factor: UNFCCC CDM standardized baseline ASB0003 v01.0 for Uzbekistan (2013), "
        "Table 1. https://cdm.unfccc.int/methodologies/standard_base/Standardized_Baseline_PSB005_ver01.0.pdf\n"
        f"- Groundwater & soil contribution: {config.GW_SOIL_NOTE} (as provided for the project; "
        "cite the hydromodule-zone study in the proposal).\n"
        "- Default baseline: Fergana field trials where ET-based scheduling saved 25–34% of water "
        "(as provided for the project; cite the trial report in the proposal).\n"
        "- Background figures (7 billion kWh/yr, 0.40 vs 0.21 l/s/ha, 36 % canal losses): as quoted in "
        "the project brief; cite the original studies in the proposal."
    )
    summary_button("dl_sources")
