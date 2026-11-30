"""
Assumptions table and the results_summary.md text. No Streamlit here.
"""

from datetime import date

import pandas as pd

import calculations as calc
import config

FAO56 = "FAO-56 (Allen et al. 1998), Ch. 6"


def _label(value: float, official_default: float) -> str:
    """REAL while the official default is used; USER VALUE once changed in the sidebar."""
    return "REAL" if abs(value - official_default) < 1e-9 else "USER VALUE"


def is_default_schedule(s: calc.PlanSettings) -> bool:
    """True when the monthly schedule still has the SAMPLE default values."""
    sched = s.monthly_allowance_l_s_ha or {}
    return bool(sched) and all(abs(sched.get(m, -1) - v) < 1e-9 for m, v in
                               config.DEFAULT_MONTHLY_ALLOWANCE_L_S_HA.items() if m in sched)


def baseline_row(s: calc.PlanSettings, totals: dict) -> tuple:
    """The baseline line of the assumptions table (depends on the baseline type used)."""
    used = totals["baseline_type_used"]
    if used == "peak":
        l_s_ha = totals["baseline_l_s_ha"]
        (m1, d1), (m2, d2) = config.PEAK_PERIOD
        return ("Baseline: fixed schedule (peak-sized, upper bound)",
                f"{l_s_ha:.2f} (= {calc.l_s_ha_to_m3_ha_day(l_s_ha):.1f} m³/ha/day)", "l/s/ha",
                "SAMPLE",
                f"{config.PEAK_BASELINE_LABEL} Average need at the pump, "
                f"{d1} {date(2000, m1, 1):%b} – {d2} {date(2000, m2, 1):%b}, on every irrigation day.")
    if used == "monthly" and s.monthly_allowance_l_s_ha:
        sched = ", ".join(f"{date(2000, m, 1):%b} {v:.2f}"
                          for m, v in sorted(s.monthly_allowance_l_s_ha.items()))
        if is_default_schedule(s):
            return ("Baseline: monthly schedule", sched, "l/s/ha", "SAMPLE",
                    config.MONTHLY_BASELINE_LABEL)
        return ("Baseline: monthly schedule", sched, "l/s/ha", "USER VALUE",
                "Edited in the sidebar; a real pilot uses the station's own meter data")
    note = "Design allowance 0.40 l/s/ha from a cited study"
    if s.baseline_type == "peak":
        note += " (used because the dates contain no peak-period days)"
    return ("Baseline: flat design norm",
            f"{s.design_allowance_l_s_ha:.2f} (= "
            f"{calc.l_s_ha_to_m3_ha_day(s.design_allowance_l_s_ha):.2f} m³/ha/day)",
            "l/s/ha", "ASSUMPTION", note)


def baseline_sentence(s: calc.PlanSettings, totals: dict) -> str:
    """One sentence naming the baseline in use, for the summary."""
    used = totals["baseline_type_used"]
    if used == "peak":
        l_s_ha = totals["baseline_l_s_ha"]
        return (f"fixed schedule (peak-sized, upper bound), {l_s_ha:.2f} l/s/ha "
                f"({calc.l_s_ha_to_m3_ha_day(l_s_ha):.1f} m³/ha per day). "
                f"{config.PEAK_BASELINE_LABEL}")
    if used == "monthly":
        sched = ", ".join(f"{date(2000, m, 1):%b} {v:.2f}"
                          for m, v in sorted((s.monthly_allowance_l_s_ha or {}).items()))
        if is_default_schedule(s):
            return f"monthly schedule ({sched} l/s/ha). {config.MONTHLY_BASELINE_LABEL}"
        return f"monthly schedule edited by the user ({sched} l/s/ha)."
    return f"flat design norm, {s.design_allowance_l_s_ha:.2f} l/s/ha (ASSUMPTION)."


def assumptions_table(s: calc.PlanSettings, location: dict, totals: dict,
                      water_value: float) -> pd.DataFrame:
    """Every input in use, with unit, label (REAL / SAMPLE / ASSUMPTION) and source."""
    l_ini, l_dev, l_mid, l_late = s.stage_days

    rows = [
        ("Weather: ET0 and rain", "daily", "mm/day", "REAL",
         "Open-Meteo Historical Weather API (et0_fao_evapotranspiration, precipitation_sum)"),
        ("Location", f"{location['lat']:.2f}, {location['lon']:.2f}", "lat, lon", "SAMPLE",
         f"Default {config.DEFAULT_LOCATION_NAME}"),
        ("Period", f"{location['start']} to {location['end']}", "dates", "SAMPLE", "Default 2026 season"),
        ("Crop", config.CROP_NAME, "", "SAMPLE", "Main crop of the region"),
        ("Planting date", f"{s.planting_date}", "date", "ASSUMPTION", "Typical mid-April sowing"),
        ("Kc initial", f"{s.kc_ini:.2f}", "–", "REAL", f"{FAO56}, Table 12 (cotton 0.35)"),
        ("Kc mid-season", f"{s.kc_mid:.2f}", "–", "REAL",
         f"{FAO56}, Table 12 (cotton 1.15–1.20; upper end for dry climate)"),
        ("Kc end", f"{s.kc_end:.2f}", "–", "REAL", f"{FAO56}, Table 12 (cotton 0.70–0.50)"),
        ("Stage lengths", f"{l_ini} / {l_dev} / {l_mid} / {l_late}", "days", "REAL",
         f"{FAO56}, Table 11 (cotton, Egypt; Pakistan; Calif.)"),
        ("Effective rain factor", f"{s.rain_eff_factor:.2f}", "share of rain", "ASSUMPTION",
         "Simple fixed factor; pilot should refine"),
        ("Groundwater & soil contribution", f"{s.gw_contribution:.0%}", "share of need",
         "ASSUMPTION", f"Net need = max(0, ETc − effective rain) × (1 − contribution). "
                       f"{config.GW_SOIL_NOTE}"),
        ("Irrigated area", f"{s.area_ha:,.0f}", "ha", "SAMPLE", "Illustrative station service area"),
        ("Field application efficiency", f"{s.field_eff:.2f}", "–", "ASSUMPTION", "Furrow irrigation"),
        ("Canal conveyance efficiency", f"{s.canal_eff:.2f}", "–", "ASSUMPTION",
         "Mix of lined and unlined canals (unlined canals alone lose ≈36 %, brief)"),
        baseline_row(s, totals),
        ("Pump lift", f"{s.lift_m:.0f}", "m", "SAMPLE", "Illustrative station head"),
        ("Pump efficiency", f"{s.pump_eff:.2f}", "–", "ASSUMPTION", "Older pump-motor set, wire-to-water"),
        ("Energy per m³", f"{calc.energy_per_m3(s.lift_m, s.pump_eff):.3f}", "kWh/m³", "–",
         "Calculated: lift ÷ (367 × efficiency)"),
        ("Electricity tariff", f"{s.tariff_uzs:,.0f}", "UZS/kWh",
         _label(s.tariff_uzs, config.TARIFF_UZS_PER_KWH),
         "Base tariff for legal entities incl. VAT from 1 June 2026 (Cabinet of Ministers "
         "Resolution No. 243, 15 May 2026); pumping stations may have a special tariff"),
        ("Exchange rate", f"{s.usd_rate:,.0f}", "UZS per USD",
         _label(s.usd_rate, config.USD_RATE_UZS),
         f"Central Bank of Uzbekistan official rate, {config.USD_RATE_DATE}"),
        ("Grid emission factor", f"{s.emission_kg_per_kwh:.3f}", "kg CO₂/kWh",
         _label(s.emission_kg_per_kwh, config.GRID_EMISSION_KG_PER_KWH),
         "UNFCCC CDM standardized baseline ASB0003 v01.0 (2013), combined margin for "
         "non-wind/solar projects; official but based on 2007–2011 data"),
        ("Water value (FIX)", f"{water_value:.3f}", "USD/m³", "SAMPLE", "Small illustrative value"),
        ("Canal sections (FIX)", "5 sections", "table", "SAMPLE", "Illustrative losses and repair costs"),
    ]
    return pd.DataFrame(rows, columns=["Parameter", "Value", "Unit", "Type", "Source / note"])


def summary_markdown(t: dict, s: calc.PlanSettings, assumptions: pd.DataFrame,
                     weather_note: str, top_fix: dict | None) -> str:
    """Text for results_summary.md, ready to paste into the proposal."""
    lines = [
        "# PumpBrain — season results summary",
        "",
        f"_Generated {date.today()}. {config.DISCLAIMER}_",
        "",
        f"Weather: {weather_note}",
        "",
        f"## PLAN module: season totals for one sample station of {s.area_ha:,.0f} ha",
        "",
        f"Baseline: {baseline_sentence(s, t)}",
        "",
        "| Result | Value |",
        "|---|---|",
        f"| Irrigation days | {t['irrigation_days']} days |",
        f"| Net crop need | {t['net_need_m3_per_ha']:,.0f} m³/ha |",
        f"| Baseline pumping (today) | {t['baseline_m3_per_ha']:,.0f} m³/ha |",
        f"| Planned pumping (PumpBrain) | {t['planned_m3_per_ha']:,.0f} m³/ha |",
        f"| Water saved | {t['saved_m3']:,.0f} m³ ({t['saved_pct_of_baseline']:.1%} of baseline pumping) |",
        f"| Electricity saved | {t['saved_kwh']:,.0f} kWh (range {t['saved_kwh_low']:,.0f}–"
        f"{t['saved_kwh_high']:,.0f} kWh for pump efficiency "
        f"{config.PUMP_EFF_BEST} to {s.pump_eff:.2f}) |",
        f"| Money saved | {t['saved_uzs']:,.0f} UZS (≈ {t['saved_usd']:,.0f} USD) |",
        f"| CO₂ avoided | {t['co2_avoided_t']:,.1f} t |",
        f"| Saving days | {t['saving_days']} days |",
        f"| Shortage days (warning, not savings) | {t['shortage_days']} days |",
        f"| Total shortage gap | {t['shortage_gap_m3']:,.0f} m³ |",
        "",
        "Rule: PumpBrain never asks a station to pump more than it does today; it only cuts "
        "pumping on days when crops need less. Shortage days keep today's pumping and are "
        "reported as a warning.",
        "",
    ]
    if top_fix:
        lines += [
            "## FIX module: top-ranked canal section (SAMPLE data)",
            "",
            f"- Section: {top_fix['name']}",
            f"- Energy lost: {top_fix['energy_lost_kwh_per_year']:,.0f} kWh/year",
            f"- kWh saved per USD of repair: {top_fix['kwh_saved_per_usd']:.2f}",
            f"- Payback: {calc.format_payback(top_fix['payback_years'])}",
            "",
        ]
    lines += ["## Assumptions used", "", "| Parameter | Value | Unit | Type | Source / note |",
              "|---|---|---|---|---|"]
    for row in assumptions.itertuples(index=False):
        lines.append("| " + " | ".join(str(v) for v in row) + " |")
    lines += ["", f"_{config.DISCLAIMER}_", ""]
    return "\n".join(lines)
