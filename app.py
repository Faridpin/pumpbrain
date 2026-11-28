"""
PumpBrain — finding wasted electricity in pumped irrigation (hackathon demo).

Run:  streamlit run app.py

Layout of this file:
  1. Sidebar: every assumption (defaults from config.py)
  2. Calculations (calculations.py) on real weather (data_sources.py)
  3. Four tabs: Overview, Plan, Fix, Assumptions & Sources
"""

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


@st.cache_data(show_spinner="Loading weather data…")
def get_weather(lat: float, lon: float, start: date, end: date):
    """Cached wrapper: the API is called once per location/period."""
    return load_weather(lat, lon, start, end)


def fmt(value: float, decimals: int = 0) -> str:
    """Number with thousands separators, e.g. 1,234,567."""
    return f"{value:,.{decimals}f}"


# ===========================================================================
# 1. SIDEBAR — all assumptions
# ===========================================================================
sb = st.sidebar
sb.title("Assumptions")
sb.caption("Values marked **SAMPLE** are illustrative, not measured data.")

with sb.expander("📍 Location and season (real weather)", expanded=False):
    lat = st.number_input("Latitude (°)", -90.0, 90.0, config.DEFAULT_LAT, 0.1, format="%.2f")
    lon = st.number_input("Longitude (°)", -180.0, 180.0, config.DEFAULT_LON, 0.1, format="%.2f")
    latest = date.today() - timedelta(days=6)  # the archive lags a few days behind
    start = st.date_input("Start date", config.DEFAULT_START, max_value=latest)
    end = st.date_input("End date", min(config.DEFAULT_END, latest), max_value=latest)
    st.caption(f"Default: {config.DEFAULT_LOCATION_NAME}. Weather from Open-Meteo.")
if end <= start:
    st.error("End date must be after the start date.")
    st.stop()

with sb.expander("🌱 Crop: cotton (FAO-56)", expanded=False):
    default_planting = date(start.year, config.DEFAULT_PLANTING_DATE.month,
                            config.DEFAULT_PLANTING_DATE.day)
    planting = st.date_input("Planting date (ASSUMPTION)", default_planting,
                             key=f"planting_{start.year}")
    c1, c2, c3 = st.columns(3)
    kc_ini = c1.number_input("Kc ini", 0.1, 1.5, config.KC_INI, 0.05)
    kc_mid = c2.number_input("Kc mid", 0.1, 1.5, config.KC_MID, 0.05)
    kc_end = c3.number_input("Kc end", 0.1, 1.5, config.KC_END, 0.05)
    c1, c2, c3, c4 = st.columns(4)
    l_ini = c1.number_input("Initial (d)", 1, 200, config.STAGE_INI_DAYS)
    l_dev = c2.number_input("Develop. (d)", 1, 200, config.STAGE_DEV_DAYS)
    l_mid = c3.number_input("Mid (d)", 1, 200, config.STAGE_MID_DAYS)
    l_late = c4.number_input("Late (d)", 1, 200, config.STAGE_LATE_DAYS)
    st.caption("Kc: FAO-56 Table 12. Stage lengths: FAO-56 Table 11.")

with sb.expander("💧 Water and efficiencies", expanded=True):
    area = st.number_input("Irrigated area (ha) · SAMPLE", 100, 500_000,
                           config.IRRIGATED_AREA_HA, 500)
    rain_eff = st.slider("Effective rain factor (share of rain used)", 0.0, 1.0,
                         config.RAIN_EFF_FACTOR, 0.05)
    field_eff = st.slider("Field application efficiency", 0.3, 1.0, config.FIELD_EFFICIENCY, 0.01)
    canal_eff = st.slider("Canal conveyance efficiency", 0.3, 1.0, config.CANAL_EFFICIENCY, 0.01)

with sb.expander("📏 Baseline: today's pumping", expanded=True):
    baseline_mode = st.radio("Baseline type", ["Flat", "Monthly"], horizontal=True,
                             format_func=lambda m: {"Flat": "Flat design norm",
                                                    "Monthly": "Monthly schedule"}[m])
    flat_allowance = st.number_input("Design allowance (l/s/ha)", 0.05, 3.0,
                                     config.DESIGN_ALLOWANCE_L_S_HA, 0.01, format="%.2f")
    monthly = None
    if baseline_mode == "Monthly":
        months = sorted({d.month for d in pd.date_range(start, end)})
        sched = pd.DataFrame({"Month": [date(2000, m, 1).strftime("%B") for m in months],
                              "l/s/ha": [flat_allowance] * len(months)})
        edited = st.data_editor(sched, hide_index=True, width="stretch",
                                disabled=["Month"], key=f"monthly_{start}_{end}",
                                column_config={"l/s/ha": st.column_config.NumberColumn(
                                    min_value=0.0, max_value=5.0, step=0.01, format="%.2f")})
        monthly = {m: float(v) for m, v in zip(months, edited["l/s/ha"].fillna(flat_allowance))}
        st.caption("SAMPLE until you enter the station's real monthly schedule "
                   "(starts filled with the flat norm).")
    st.caption(f"{flat_allowance:.2f} l/s/ha = {calc.l_s_ha_to_m3_ha_day(flat_allowance):.2f} m³/ha/day.")

with sb.expander("⚡ Pump, tariff and CO₂", expanded=True):
    lift = st.number_input("Pump lift (m) · SAMPLE", 1.0, 300.0, config.PUMP_LIFT_M, 1.0)
    pump_eff = st.slider("Pump efficiency (wire-to-water)", 0.3, 0.9, config.PUMP_EFFICIENCY, 0.01)
    tariff = st.number_input("Tariff (UZS/kWh)", 1, 10_000, config.TARIFF_UZS_PER_KWH, 50,
                             help="Default: official base tariff for legal entities incl. VAT, "
                                  "from 1 June 2026 (Resolution No. 243).")
    usd_rate = st.number_input("Exchange rate (UZS per USD)", 1, 100_000, config.USD_RATE_UZS, 10,
                               help=f"Default: Central Bank of Uzbekistan rate, {config.USD_RATE_DATE}.")
    emission = st.number_input("Grid emission factor (kg CO₂/kWh)", 0.0, 1.5,
                               config.GRID_EMISSION_KG_PER_KWH, 0.01, format="%.3f",
                               help="Default: UNFCCC standardized baseline ASB0003 for Uzbekistan "
                                    "(combined margin, 2013).")
    st.caption("Defaults for tariff, exchange rate and CO₂ factor are official figures "
               "(see Assumptions & Sources).")
    water_value = st.number_input("Water value for FIX (USD/m³) · SAMPLE", 0.0, 1.0,
                                  config.WATER_VALUE_USD_PER_M3, 0.005, format="%.3f")
    st.caption(f"Energy per m³ = {lift:.0f} ÷ (367 × {pump_eff:.2f}) = "
               f"{calc.energy_per_m3(lift, pump_eff):.3f} kWh/m³")

settings = calc.PlanSettings(
    planting_date=planting, stage_days=(int(l_ini), int(l_dev), int(l_mid), int(l_late)),
    kc_ini=kc_ini, kc_mid=kc_mid, kc_end=kc_end, rain_eff_factor=rain_eff, area_ha=area,
    field_eff=field_eff, canal_eff=canal_eff, design_allowance_l_s_ha=flat_allowance,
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

# ===========================================================================
# 3. PAGE
# ===========================================================================
st.title("💧 PumpBrain")
st.markdown("##### Finding wasted electricity in pumped irrigation")
if "not reachable" in weather_note:
    st.warning(f"📴 {weather_note}")
else:
    st.caption(f"🌦️ {weather_note} Location {lat:.2f}, {lon:.2f}; {start} to {end}.")

if totals["irrigation_days"] == 0:
    st.error("The crop season does not overlap the selected dates. Check the planting date.")
    st.stop()

tab_overview, tab_plan, tab_fix, tab_sources = st.tabs(
    ["Overview", "Plan: pump to crop need", "Fix: canal repairs", "Assumptions & Sources"])

# ---------------------------------------------------------------------------
# FIX tab (built first: the Overview and the summary use its top section)
# ---------------------------------------------------------------------------
with tab_fix:
    st.subheader("Which canal section should be repaired first?")
    st.markdown(
        "Water lost **after a pump** has already cost electricity to lift. "
        "So a small leak downstream of a pump can be worth more than a big leak on a "
        "gravity canal. Edit the table (all values are **SAMPLE** data) and compare rankings."
    )
    tariff_usd = tariff / usd_rate
    sample_df = pd.DataFrame(config.SAMPLE_CANAL_SECTIONS).drop(columns="water_value_usd_per_m3")
    sections = st.data_editor(
        sample_df, num_rows="dynamic", hide_index=True, width="stretch", key="sections",
        column_config={
            "name": st.column_config.TextColumn("Section", width="large"),
            "length_km": st.column_config.NumberColumn("Length (km)", min_value=0.0, format="%.1f"),
            "loss_m3_per_year": st.column_config.NumberColumn("Loss (m³/year)", min_value=0, format="localized"),
            "is_after_pump": st.column_config.CheckboxColumn("After a pump?"),
            "cumulative_lift_m": st.column_config.NumberColumn("Lift before it (m)", min_value=0.0),
            "pump_efficiency": st.column_config.NumberColumn("Pump efficiency", min_value=0.05,
                                                             max_value=1.0, format="%.2f"),
            "repair_cost_usd": st.column_config.NumberColumn("Repair cost (USD)", min_value=0, format="localized"),
        },
    )
    # Clean rows added in the editor (empty cells -> safe defaults)
    sections = sections.copy()
    sections["name"] = sections["name"].fillna("New section").astype(str)
    sections["is_after_pump"] = sections["is_after_pump"].fillna(False).astype(bool)
    sections["pump_efficiency"] = sections["pump_efficiency"].fillna(config.PUMP_EFFICIENCY)
    for col in ["length_km", "loss_m3_per_year", "cumulative_lift_m", "repair_cost_usd"]:
        sections[col] = sections[col].fillna(0.0)
    sections["water_value_usd_per_m3"] = water_value

    fix = calc.compute_fix_table(sections, tariff_usd) if len(sections) else None
    top_fix = None
    if fix is None:
        st.info("Add at least one canal section.")
    else:
        c1, c2 = st.columns([1, 2])
        mode = c1.radio("Ranking mode", calc.RANK_MODES, index=0)
        weight = c2.slider("Combined mode: weight on energy (rest on water)", 0.0, 1.0, 0.7, 0.05,
                           disabled=(mode != "Combined"))
        ranked = calc.rank_sections(fix, mode, weight)
        top_fix = ranked.iloc[0].to_dict()

        # Result table
        show = pd.DataFrame({
            "Rank": ranked["rank"],
            "Section": ranked["name"],
            "Energy lost (kWh/year)": ranked["energy_lost_kwh_per_year"].round(0),
            "Annual cost of loss (USD/year)": ranked["annual_cost_usd"].round(0),
            "kWh saved per USD": ranked["kwh_saved_per_usd"].round(3),
            "m³ saved per USD": ranked["m3_saved_per_usd"].round(2),
            "Payback": [calc.format_payback(y) for y in ranked["payback_years"]],
            "Score (0–1)": ranked["score"].round(2),
        })
        st.dataframe(show, hide_index=True, width="stretch",
                     column_config={c: st.column_config.NumberColumn(format="localized") for c in
                                    ["Energy lost (kWh/year)", "Annual cost of loss (USD/year)"]})

        # Why the top section wins
        top = ranked.iloc[0]
        biggest = fix.loc[fix["loss_m3_per_year"].idxmax()]
        if top["is_after_pump"] and top["name"] != biggest["name"]:
            st.success(
                f"**Why {top['name']} wins:** every m³ lost there was already lifted "
                f"{top['cumulative_lift_m']:.0f} m, which cost {top['kwh_per_m3']:.3f} kWh. "
                f"It loses only {fmt(top['loss_m3_per_year'])} m³/year, but each USD of repair saves "
                f"{top['kwh_saved_per_usd']:.2f} kWh every year. "
                f"{biggest['name']} loses more water ({fmt(biggest['loss_m3_per_year'])} m³/year), "
                f"but {'it is gravity-fed, so fixing it saves no electricity' if not biggest['is_after_pump'] else 'it saves less energy per dollar'}."
            )
        else:
            st.info(f"**Top section: {top['name']}** — score {top['score']:.2f}, "
                    f"payback {calc.format_payback(top['payback_years'])}.")

        # Side by side: ranking without vs with energy
        st.markdown("#### How the ranking changes when energy is counted")
        with_mode = "Energy only" if mode == "Water only" else mode
        water_rank = calc.rank_sections(fix, "Water only")
        energy_rank = calc.rank_sections(fix, with_mode, weight)
        left, right = st.columns(2)
        left.plotly_chart(charts.ranking_chart(water_rank, "m3_saved_per_usd",
                                               "Without energy: water only",
                                               "m³/year saved per USD"),
                          width="stretch", config=charts.PNG_CONFIG)
        if with_mode == "Energy only":
            right_fig = charts.ranking_chart(energy_rank, "kwh_saved_per_usd",
                                             "With energy: energy only",
                                             "kWh/year saved per USD", ",.3f")
        else:
            right_fig = charts.ranking_chart(energy_rank, "score",
                                             f"With energy: combined ({weight:.0%} energy)",
                                             "Combined score (0–1)")
        right.plotly_chart(right_fig, width="stretch", config=charts.PNG_CONFIG)

        moves = water_rank[["name", "rank"]].merge(energy_rank[["name", "rank"]], on="name",
                                                   suffixes=(" without energy", " with energy"))
        moves["Change"] = [("▲ " if d > 0 else "▼ " if d < 0 else "– ") + (str(abs(d)) if d else "")
                           for d in moves["rank without energy"] - moves["rank with energy"]]
        st.dataframe(moves.rename(columns={"name": "Section"}).sort_values("rank with energy"),
                     hide_index=True, width="stretch")
        st.caption(f"Tariff used: {tariff:,} UZS/kWh ÷ {usd_rate:,} UZS/USD = {tariff_usd:.4f} USD/kWh "
                   f"(same sidebar values as PLAN). Scores are scaled so the best section = 1.")

# ---------------------------------------------------------------------------
# results_summary.md (used by the download buttons)
# ---------------------------------------------------------------------------
assumptions = report.assumptions_table(settings, location, baseline_mode, water_value)
summary_md = report.summary_markdown(totals, settings, assumptions, weather_note, top_fix)


def save_summary_locally():
    """Also write results_summary.md next to app.py (skipped on read-only disks)."""
    try:
        (Path(__file__).parent / "results_summary.md").write_text(summary_md, encoding="utf-8")
    except OSError:
        pass


def summary_button(key: str):
    st.download_button("📄 Download results_summary.md", summary_md, file_name="results_summary.md",
                       mime="text/markdown", key=key, on_click=save_summary_locally)


# ---------------------------------------------------------------------------
# OVERVIEW tab
# ---------------------------------------------------------------------------
with tab_overview:
    st.markdown(
        "Irrigation pumping stations in Uzbekistan use about **7 billion kWh per year**. "
        "Much of it is wasted: stations pump on fixed norms instead of what crops need, "
        "and water leaks out of canals after it has been lifted. PumpBrain compares three "
        "numbers for a station's service area — water crops **need**, water **pumped**, and water "
        "**delivered** — then (1) plans daily pumping to follow crop need, without ever pumping "
        "more than today, and (2) ranks canal repairs by electricity saved per dollar."
    )
    st.caption(f"Season results: real weather ({start} to {end}) + **SAMPLE** station values "
               f"({fmt(area)} ha, {lift:.0f} m lift) and the official {tariff:,} UZS/kWh tariff. Illustrative, not measured.")

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Water saved (million m³)", f"{totals['saved_m3'] / 1e6:,.2f}", border=True,
              help="Baseline pumping minus planned pumping, summed over the season.")
    k2.metric("Electricity saved (MWh)", fmt(totals["saved_kwh"] / 1000), border=True,
              help=f"Saved water × {totals['kwh_per_m3']:.3f} kWh/m³")
    k3.metric("Money saved (million UZS)", f"{totals['saved_uzs'] / 1e6:,.0f}", border=True,
              help="Electricity saved × tariff (official 2026 tariff for legal entities)")
    k4.metric("CO₂ avoided (t)", f"{totals['co2_avoided_t']:,.0f}", border=True,
              help="Electricity saved × grid emission factor (UNFCCC baseline for Uzbekistan)")
    k1.caption(f"{totals['saved_m3'] / totals['baseline_m3']:.1%} of baseline pumping")
    k2.caption(f"{fmt(totals['saved_kwh'])} kWh")
    k3.caption(f"≈ {fmt(totals['saved_usd'])} USD")
    k4.caption(f"at {emission:.3f} kg CO₂/kWh")

    st.warning(
        f"⚠ **{totals['shortage_days']} shortage days** (of {totals['irrigation_days']} irrigation days): "
        f"crops may need more water than the norm gives. Total gap "
        f"{totals['shortage_gap_m3'] / 1e6:,.1f} million m³. These days keep today's pumping; "
        "they are a warning, not savings."
    )

    left, right = st.columns([3, 2])
    left.plotly_chart(charts.water_balance_chart(totals), width="stretch", config=charts.PNG_CONFIG)
    with right:
        st.markdown("**How to read this**")
        st.markdown(
            f"- **Pumped**: today's norm vs PumpBrain's plan.\n"
            f"- **Delivered**: what reaches the fields after canal losses "
            f"(canal efficiency {canal_eff:.0%}).\n"
            f"- **Crop net need**: water the crop needs at the root zone. Fields also lose water "
            f"during application (field efficiency {field_eff:.0%}), so delivered water must be "
            f"*above* this line to fully meet need.\n"
            f"- Savings come from **{totals['saving_days']} low-need days** "
            f"(spring, autumn, after rain)."
        )
        summary_button("dl_overview")

# ---------------------------------------------------------------------------
# PLAN tab
# ---------------------------------------------------------------------------
with tab_plan:
    st.subheader("Module 1 · PLAN: a daily pumping plan that follows crop need")
    st.markdown("**Rule:** PumpBrain never asks a station to pump more than it does today. "
                "It only cuts pumping on days when crops need less water.")

    # Tomorrow's plan card (illustrative: last irrigation day in the data)
    last = daily[daily["in_season"]].iloc[-1]
    with st.container(border=True):
        st.markdown(f"**Tomorrow's plan** · *illustrative, based on {last['date']:%d %B %Y} "
                    "(last irrigation day in the data; a real system would use a weather forecast)*")
        if last["shortage"]:
            st.markdown(f"### Keep the norm: pump {fmt(last['planned_m3'])} m³")
            st.markdown(f"⚠ **Warning:** crops may need about **{fmt(last['shortage_gap_m3'])} m³ more** "
                        "than the norm gives.")
        else:
            st.markdown(f"### Pump {fmt(last['planned_m3'])} m³ tomorrow")
            st.markdown(f"That is **{fmt(last['saved_m3'])} m³ less** than the norm "
                        f"({fmt(last['baseline_m3'])} m³) and saves about "
                        f"**{fmt(last['saved_kwh'])} kWh**.")

    st.plotly_chart(charts.plan_chart(daily), width="stretch", config=charts.PNG_CONFIG)
    st.caption("Hover for daily values. Use the 📷 camera icon (top right of the chart) to download a PNG.")

    st.markdown("**Season totals per hectare**")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Net crop need (m³/ha)", fmt(totals["net_need_m3_per_ha"]), border=True)
    c2.metric("Recommended pumping (m³/ha)", fmt(totals["recommended_m3_per_ha"]), border=True,
              help=f"Net need ÷ (field {field_eff:.2f} × canal {canal_eff:.2f})")
    c3.metric("Baseline, today (m³/ha)", fmt(totals["baseline_m3_per_ha"]), border=True)
    c4.metric("Planned, PumpBrain (m³/ha)", fmt(totals["planned_m3_per_ha"]), border=True,
              delta=f"-{fmt(totals['baseline_m3_per_ha'] - totals['planned_m3_per_ha'])} m³/ha",
              delta_color="inverse")

    with st.expander(f"⚠ Shortage days ({totals['shortage_days']}): need above the norm"):
        short = daily[daily["shortage"]]
        if short.empty:
            st.write("No shortage days with the current settings.")
        else:
            st.dataframe(pd.DataFrame({
                "Date": short["date"].dt.date,
                "Net crop need (m³)": short["net_need_m3"].round(0),
                "Recommended pumping (m³)": short["recommended_m3"].round(0),
                "Baseline (m³)": short["baseline_m3"].round(0),
                "Gap (m³)": short["shortage_gap_m3"].round(0),
            }), hide_index=True, width="stretch",
                column_config={c: st.column_config.NumberColumn(format="localized") for c in
                               ["Net crop need (m³)", "Recommended pumping (m³)", "Baseline (m³)", "Gap (m³)"]})

    with st.expander("Daily data table"):
        cols = ["date", "et0_mm", "rain_mm", "kc", "etc_mm", "net_need_mm", "net_need_m3",
                "recommended_m3", "baseline_m3", "planned_m3", "saved_m3", "saved_kwh", "shortage"]
        numeric = dict.fromkeys(cols[1:-1], 2)  # round numbers, not the date
        st.dataframe(daily[cols].round(numeric), hide_index=True, width="stretch")

# ---------------------------------------------------------------------------
# ASSUMPTIONS & SOURCES tab
# ---------------------------------------------------------------------------
with tab_sources:
    st.subheader("Assumptions & Sources")
    st.info(f"**{config.DISCLAIMER}**")
    st.markdown(
        "**The core rule:** PumpBrain never asks a station to pump more than it does today — it only "
        "cuts pumping on days when crops need less, and on days when they need more it keeps today's "
        "pumping and shows a shortage warning."
    )
    st.table(assumptions.set_index("Parameter"))  # static table: every row visible
    st.caption("REAL = published source or live data · SAMPLE = illustrative value · "
               "ASSUMPTION = working value a pilot must confirm. Table shows the values currently in use.")

    st.markdown("#### What a pilot must measure")
    st.markdown(
        f"- **Efficiencies.** Recommended pumping = net need ÷ (field × canal efficiency) = net need ÷ "
        f"{field_eff * canal_eff:.2f}, so it is about {1 / (field_eff * canal_eff):.1f}× the net need. "
        "A pilot must check whether the 0.40 l/s/ha norm already includes those losses. If it does, "
        "dividing again would overstate need (and understate savings).\n"
        "- **The real baseline.** A flat 0.40 l/s/ha is 3.46 mm/day of water. Mid-summer cotton needs "
        "roughly 7–8 mm/day *net* in the Fergana Valley, so a flat norm shows shortages all summer. "
        "Real stations follow a monthly schedule; enter it under *Baseline → Monthly schedule*, or "
        "better, use the station's own meter data.\n"
        "- **Savings in kWh.** Verify with the pump's electricity meter, while confirming farmers "
        "receive the same water.\n"
        "- **Effective rain** and **ET0**: Open-Meteo ET0 is model-based (reanalysis); a local weather "
        "station would improve it."
    )
    st.markdown("#### Formulas")
    st.markdown(
        "- ETc = Kc × ET0 (mm/day); Kc follows the FAO-56 four-stage curve, linear in the development "
        "and late stages (FAO-56 Eq. 66)\n"
        "- Net need = max(0, ETc − rain factor × rain); 1 mm over 1 ha = 10 m³\n"
        "- Baseline = allowance (l/s/ha) × 86.4 × area (0.40 l/s/ha = 34.56 m³/ha/day)\n"
        "- Planned = min(recommended, baseline); saved = baseline − planned\n"
        "- Energy per m³ = lift ÷ (367 × pump efficiency), from E = ρ·g·H ÷ (η·3.6×10⁶)\n"
        "- FIX: kWh/year = loss × energy per m³ (0 on gravity sections); payback = repair cost ÷ "
        "annual cost of loss"
    )
    st.markdown("#### Sources")
    st.markdown(
        "- Allen, R.G. et al. (1998). *Crop evapotranspiration*, FAO Irrigation and Drainage Paper 56, "
        "Chapter 6, Tables 11–12. https://www.fao.org/4/x0490e/x0490e0b.htm\n"
        "- Open-Meteo Historical Weather API. https://open-meteo.com/en/docs/historical-weather-api\n"
        "- Electricity tariff: Cabinet of Ministers of Uzbekistan, Resolution No. 243 of 15 May 2026 "
        "(base tariff for legal entities 1,100 UZS/kWh incl. VAT from 1 June 2026).\n"
        f"- Exchange rate: Central Bank of Uzbekistan official rate, {config.USD_RATE_DATE}. https://cbu.uz\n"
        "- Grid emission factor: UNFCCC CDM standardized baseline ASB0003 v01.0, *Grid emission factor "
        "for the Republic of Uzbekistan* (2013), Table 1. "
        "https://cdm.unfccc.int/methodologies/standard_base/Standardized_Baseline_PSB005_ver01.0.pdf\n"
        "- Background figures (7 billion kWh/year, 0.40 vs 0.21 l/s/ha, 36 % canal losses) as quoted in "
        "the project brief; cite the original studies in the proposal."
    )
    summary_button("dl_sources")
