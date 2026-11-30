"""
PumpBrain calculations — pure functions only (no Streamlit, no network).

Units used everywhere:
  ET0, ETc, rain, need ........ mm/day
  volumes ..................... m3 (per day unless the name says otherwise)
  energy ...................... kWh
  1 mm of water over 1 ha = 10 m3
"""

from dataclasses import dataclass, asdict, field
from datetime import date

import numpy as np
import pandas as pd

import config

M3_PER_MM_PER_HA = 10.0          # 1 mm over 10,000 m2 = 10 m3
SECONDS_PER_DAY_DIV_1000 = 86.4  # 1 l/s for one day = 86.4 m3
ENERGY_CONSTANT = 367.0          # 3.6e6 J/kWh / (1000 kg/m3 * 9.81 m/s2) ≈ 367


# ---------------------------------------------------------------------------
# Small unit helpers
# ---------------------------------------------------------------------------
def mm_to_m3(mm: float, area_ha: float) -> float:
    """Water depth (mm) over an area (ha) -> volume (m3)."""
    return mm * M3_PER_MM_PER_HA * area_ha


def l_s_ha_to_m3_ha_day(flow_l_s_ha: float) -> float:
    """Continuous flow allowance (l/s per ha) -> m3 per ha per day."""
    return flow_l_s_ha * SECONDS_PER_DAY_DIV_1000


def energy_per_m3(lift_m: float, pump_efficiency: float) -> float:
    """
    Electricity needed to lift 1 m3 of water (kWh/m3).
    From E = rho * g * H / (eta * 3.6e6)  ->  H / (367 * eta).
    """
    return lift_m / (ENERGY_CONSTANT * pump_efficiency)


# ---------------------------------------------------------------------------
# Crop coefficient curve (FAO-56, single Kc, Eq. 66)
# ---------------------------------------------------------------------------
def kc_for_day(day_number: int, stage_days: tuple, kc_ini: float,
               kc_mid: float, kc_end: float) -> float:
    """
    Kc on a given day of the growing season.

    day_number: 1 = planting day, as in FAO-56 Eq. 66 (i in 1..season length).
    stage_days: (initial, development, mid, late) lengths in days.
    Returns 0.0 outside the growing season.

    FAO-56 Eq. 66: Kc_i = Kc_prev + (i - sum(L_prev)) / L_stage * (Kc_next - Kc_prev)
    """
    l_ini, l_dev, l_mid, l_late = stage_days
    end_ini = l_ini
    end_dev = end_ini + l_dev
    end_mid = end_dev + l_mid
    end_late = end_mid + l_late

    if day_number < 1 or day_number > end_late:
        return 0.0  # crop not in the field
    if day_number <= end_ini:
        return kc_ini
    if day_number <= end_dev:
        return kc_ini + (day_number - end_ini) / l_dev * (kc_mid - kc_ini)
    if day_number <= end_mid:
        return kc_mid
    return kc_mid + (day_number - end_mid) / l_late * (kc_end - kc_mid)


# ---------------------------------------------------------------------------
# PLAN module settings
# ---------------------------------------------------------------------------
@dataclass
class PlanSettings:
    """All inputs of the PLAN module. Defaults come from config.py."""
    planting_date: date = config.DEFAULT_PLANTING_DATE
    stage_days: tuple = (config.STAGE_INI_DAYS, config.STAGE_DEV_DAYS,
                         config.STAGE_MID_DAYS, config.STAGE_LATE_DAYS)
    kc_ini: float = config.KC_INI
    kc_mid: float = config.KC_MID
    kc_end: float = config.KC_END
    rain_eff_factor: float = config.RAIN_EFF_FACTOR
    # Share of crop water from shallow groundwater + soil moisture (0–0.8)
    gw_contribution: float = config.GW_SOIL_CONTRIBUTION
    area_ha: float = config.IRRIGATED_AREA_HA
    field_eff: float = config.FIELD_EFFICIENCY
    canal_eff: float = config.CANAL_EFFICIENCY
    # Baseline type: "monthly" (fixed monthly schedule, default), "peak" (fixed
    # schedule sized for peak demand, upper bound) or "flat" (design allowance)
    baseline_type: str = config.DEFAULT_BASELINE_TYPE
    design_allowance_l_s_ha: float = config.DESIGN_ALLOWANCE_L_S_HA
    # Monthly schedule {month number: l/s/ha}, used when baseline_type == "monthly".
    # Months not listed use design_allowance_l_s_ha.
    monthly_allowance_l_s_ha: dict | None = field(
        default_factory=lambda: dict(config.DEFAULT_MONTHLY_ALLOWANCE_L_S_HA))
    lift_m: float = config.PUMP_LIFT_M
    pump_eff: float = config.PUMP_EFFICIENCY
    tariff_uzs: float = config.TARIFF_UZS_PER_KWH
    usd_rate: float = config.USD_RATE_UZS
    emission_kg_per_kwh: float = config.GRID_EMISSION_KG_PER_KWH

    def as_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# PLAN module: daily table
# ---------------------------------------------------------------------------
BASELINE_TYPES = ("peak", "flat", "monthly")
EPS_M3 = 1e-6  # m3; differences smaller than this count as "equal" (float noise)


def baseline_allowance(dates: pd.Series, s: PlanSettings) -> pd.Series:
    """Flat or monthly design allowance (l/s/ha) for each date."""
    flat = pd.Series(float(s.design_allowance_l_s_ha), index=dates.index)
    if s.baseline_type != "monthly" or not s.monthly_allowance_l_s_ha:
        return flat
    by_month = pd.to_datetime(dates).dt.month.map(s.monthly_allowance_l_s_ha)
    return by_month.astype(float).fillna(flat)


def peak_period_mask(dates: pd.Series, in_season: pd.Series,
                     period: tuple = config.PEAK_PERIOD) -> pd.Series:
    """True on irrigation days inside the peak period (default 1 June – 31 August)."""
    (m1, d1), (m2, d2) = period
    month_day = dates.dt.month * 100 + dates.dt.day
    return in_season & (month_day >= m1 * 100 + d1) & (month_day <= m2 * 100 + d2)


def peak_sized_allowance(recommended_m3: pd.Series, peak: pd.Series,
                         area_ha: float) -> float | None:
    """
    Fixed schedule sized for peak demand, in l/s/ha:
    AVERAGE recommended pumping per ha per day over the peak-period days.
    Returns None if the data has no irrigation days in the peak period.
    """
    if not peak.any():
        return None
    m3_per_ha_day = recommended_m3[peak].mean() / area_ha
    return m3_per_ha_day / SECONDS_PER_DAY_DIV_1000


def compute_daily_plan(weather: pd.DataFrame, s: PlanSettings) -> pd.DataFrame:
    """
    Build the day-by-day pumping plan.

    weather: DataFrame with columns date, et0_mm, rain_mm (one row per day).
    Returns a copy with one column per calculation step (see names below).
    """
    df = weather[["date", "et0_mm", "rain_mm"]].copy()
    df["date"] = pd.to_datetime(df["date"])

    # Day of the growing season (1 = planting day), then Kc for that day
    planting = pd.Timestamp(s.planting_date)
    df["season_day"] = (df["date"] - planting).dt.days + 1
    df["kc"] = [kc_for_day(d, s.stage_days, s.kc_ini, s.kc_mid, s.kc_end)
                for d in df["season_day"]]
    df["in_season"] = df["kc"] > 0  # "irrigation days"

    # Crop water need (mm/day). Everything is 0 outside the growing season.
    df["etc_mm"] = df["kc"] * df["et0_mm"]
    df["eff_rain_mm"] = np.where(df["in_season"], s.rain_eff_factor * df["rain_mm"], 0.0)
    # Shallow groundwater and soil moisture supply part of the crop's water
    df["net_need_mm"] = ((df["etc_mm"] - df["eff_rain_mm"]).clip(lower=0.0)
                         * (1.0 - s.gw_contribution))

    # Volumes (m3/day) for the whole service area
    df["net_need_m3"] = df["net_need_mm"] * M3_PER_MM_PER_HA * s.area_ha
    df["recommended_m3"] = df["net_need_m3"] / (s.field_eff * s.canal_eff)
    # Baseline = today's pumping
    df["peak_period"] = peak_period_mask(df["date"], df["in_season"])
    df["allowance_l_s_ha"] = baseline_allowance(df["date"], s)  # flat / monthly
    if s.baseline_type == "peak":
        # Fixed schedule sized for peak demand (constant on every irrigation day).
        # Without peak-period days in the data, fall back to the flat norm.
        peak_l_s_ha = peak_sized_allowance(df["recommended_m3"], df["peak_period"], s.area_ha)
        if peak_l_s_ha is not None:
            df["allowance_l_s_ha"] = peak_l_s_ha
    baseline_per_day = df["allowance_l_s_ha"] * SECONDS_PER_DAY_DIV_1000 * s.area_ha
    df["baseline_m3"] = np.where(df["in_season"], baseline_per_day, 0.0)

    # Core rule: never pump MORE than today. Only cut on low-need days.
    df["planned_m3"] = np.minimum(df["recommended_m3"], df["baseline_m3"])
    df["saved_m3"] = df["baseline_m3"] - df["planned_m3"]  # always >= 0

    # Shortage warning: crops seem to need more than the baseline gives.
    # Reported separately; it does NOT change the savings.
    df["shortage"] = df["in_season"] & (df["recommended_m3"] - df["baseline_m3"] > EPS_M3)
    df["shortage_gap_m3"] = np.where(df["shortage"],
                                     df["recommended_m3"] - df["baseline_m3"], 0.0)

    # Water that reaches the fields after canal losses
    df["baseline_delivered_m3"] = df["baseline_m3"] * s.canal_eff
    df["planned_delivered_m3"] = df["planned_m3"] * s.canal_eff

    # Energy, money, CO2
    kwh_per_m3 = energy_per_m3(s.lift_m, s.pump_eff)
    df["baseline_kwh"] = df["baseline_m3"] * kwh_per_m3
    df["planned_kwh"] = df["planned_m3"] * kwh_per_m3
    df["saved_kwh"] = df["saved_m3"] * kwh_per_m3
    return df


def season_totals(df: pd.DataFrame, s: PlanSettings) -> dict:
    """Season sums and headline numbers from the daily plan table."""
    season = df[df["in_season"]]
    area = s.area_ha
    saved_m3 = df["saved_m3"].sum()
    baseline_m3 = df["baseline_m3"].sum()
    saved_kwh = df["saved_kwh"].sum()
    saved_uzs = saved_kwh * s.tariff_uzs
    # Electricity range: good pump (0.8) vs the sidebar efficiency (ordered low -> high)
    kwh_best_pump = saved_m3 * energy_per_m3(s.lift_m, config.PUMP_EFF_BEST)
    kwh_low, kwh_high = sorted((kwh_best_pump, saved_kwh))
    peak_days = int(df["peak_period"].sum())
    if s.baseline_type == "peak":
        type_used = "peak" if peak_days else "flat"  # no summer days -> flat fallback
    else:
        type_used = s.baseline_type
    baseline_l_s_ha = season["allowance_l_s_ha"].mean() if len(season) else 0.0

    # Peak day = the irrigation day with the highest recommended pumping
    if len(season):
        peak = season.loc[season["recommended_m3"].idxmax()]
        peak_date = peak["date"].date()
        peak_recommended = peak["recommended_m3"]
        peak_net_need = peak["net_need_m3"]
        peak_baseline = peak["baseline_m3"]
    else:
        peak_date, peak_recommended, peak_net_need, peak_baseline = None, 0.0, 0.0, 0.0

    return {
        "irrigation_days": int(df["in_season"].sum()),
        "total_et0_mm": season["et0_mm"].sum(),
        "total_etc_mm": season["etc_mm"].sum(),
        "total_rain_mm": season["rain_mm"].sum(),
        "total_eff_rain_mm": season["eff_rain_mm"].sum(),
        "net_need_mm": season["net_need_mm"].sum(),
        "net_need_m3_per_ha": df["net_need_m3"].sum() / area,
        "recommended_m3_per_ha": df["recommended_m3"].sum() / area,
        "baseline_m3_per_ha": df["baseline_m3"].sum() / area,
        "planned_m3_per_ha": df["planned_m3"].sum() / area,
        "net_need_m3": df["net_need_m3"].sum(),
        "recommended_m3": df["recommended_m3"].sum(),
        "baseline_m3": df["baseline_m3"].sum(),
        "planned_m3": df["planned_m3"].sum(),
        "baseline_delivered_m3": df["baseline_delivered_m3"].sum(),
        "planned_delivered_m3": df["planned_delivered_m3"].sum(),
        "saved_m3": saved_m3,
        "saved_pct_of_baseline": saved_m3 / baseline_m3 if baseline_m3 > 0 else 0.0,
        "baseline_kwh": df["baseline_kwh"].sum(),
        "planned_kwh": df["planned_kwh"].sum(),
        "saved_kwh": saved_kwh,
        "saved_kwh_low": kwh_low,
        "saved_kwh_high": kwh_high,
        "baseline_type_used": type_used,
        "baseline_l_s_ha": baseline_l_s_ha,
        "peak_days": peak_days,
        "saved_uzs": saved_uzs,
        "saved_usd": saved_uzs / s.usd_rate,
        "co2_avoided_t": saved_kwh * s.emission_kg_per_kwh / 1000.0,
        "saving_days": int((df["saved_m3"] > EPS_M3).sum()),
        "shortage_days": int(df["shortage"].sum()),
        "shortage_gap_m3": df["shortage_gap_m3"].sum(),
        "peak_date": peak_date,
        "peak_net_need_m3": peak_net_need,
        "peak_recommended_m3": peak_recommended,
        "peak_baseline_m3": peak_baseline,
        "kwh_per_m3": energy_per_m3(s.lift_m, s.pump_eff),
    }


# ---------------------------------------------------------------------------
# FIX module: canal sections ranked by savings per dollar
# ---------------------------------------------------------------------------
RANK_MODES = ("Energy only", "Water only", "Combined")


def clean_sections(sections: pd.DataFrame, default_pump_eff: float) -> tuple[pd.DataFrame, int]:
    """
    Tidy the editable canal table before ranking.

    - Rows without a loss or without a repair cost above 0 cannot be ranked
      per dollar, so they are skipped (and counted).
    - Empty names get "Section N"; empty numbers get safe defaults.
    - Adds section_id, a unique key (names may repeat).
    Returns (clean table, number of skipped rows).
    """
    df = sections.copy()
    for col in ["loss_m3_per_year", "repair_cost_usd", "length_km", "cumulative_lift_m",
                "pump_efficiency"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    complete = df["loss_m3_per_year"].notna() & (df["repair_cost_usd"] > 0)
    skipped = int((~complete).sum())
    df = df[complete].reset_index(drop=True)

    names = df["name"].fillna("").astype(str).str.strip()
    df["name"] = [n if n else f"Section {i + 1}" for i, n in enumerate(names)]
    df["is_after_pump"] = df["is_after_pump"].fillna(False).astype(bool)
    df["pump_efficiency"] = df["pump_efficiency"].where(df["pump_efficiency"] > 0, default_pump_eff)
    df["length_km"] = df["length_km"].fillna(0.0)
    df["cumulative_lift_m"] = df["cumulative_lift_m"].fillna(0.0)
    df["section_id"] = np.arange(len(df))
    return df, skipped


def compute_fix_table(sections: pd.DataFrame, tariff_usd_per_kwh: float) -> pd.DataFrame:
    """
    Add energy, cost and payback columns to the canal-section table.

    tariff_usd_per_kwh = tariff_uzs / usd_rate (same sidebar values as PLAN).
    payback_years is +inf when the annual cost of the loss is 0 ("never").
    """
    df = sections.copy()
    after_pump = df["is_after_pump"].astype(bool)

    # Energy already spent lifting each lost m3 (0 on gravity sections)
    df["kwh_per_m3"] = np.where(
        after_pump,
        df["cumulative_lift_m"] / (ENERGY_CONSTANT * df["pump_efficiency"]),
        0.0,
    )
    df["energy_lost_kwh_per_year"] = df["loss_m3_per_year"] * df["kwh_per_m3"]
    df["annual_cost_usd"] = (df["energy_lost_kwh_per_year"] * tariff_usd_per_kwh
                             + df["loss_m3_per_year"] * df["water_value_usd_per_m3"])

    cost = df["repair_cost_usd"].replace(0, np.nan)  # avoid divide-by-zero
    df["kwh_saved_per_usd"] = (df["energy_lost_kwh_per_year"] / cost).fillna(0.0)
    df["m3_saved_per_usd"] = (df["loss_m3_per_year"] / cost).fillna(0.0)

    annual = df["annual_cost_usd"]
    df["payback_years"] = np.where(annual > 0,
                                   df["repair_cost_usd"] / annual.where(annual > 0, 1.0),
                                   np.inf)
    return df


def _scale_0_1(values: pd.Series) -> pd.Series:
    """Divide by the largest value so the best section scores 1 and zero stays 0."""
    top = values.max()
    if top is None or not np.isfinite(top) or top <= 0:
        return pd.Series(0.0, index=values.index)
    return values / top


def rank_sections(fix_df: pd.DataFrame, mode: str, energy_weight: float = 0.5) -> pd.DataFrame:
    """
    Score and sort sections (best first).

    mode: "Energy only" -> kWh saved per USD
          "Water only"  -> m3 saved per USD
          "Combined"    -> energy_weight * energy score + (1 - energy_weight) * water score
    Both scores are scaled to 0–1 before combining.
    """
    if mode not in RANK_MODES:
        raise ValueError(f"Unknown ranking mode: {mode}")
    df = fix_df.copy()
    df["energy_score"] = _scale_0_1(df["kwh_saved_per_usd"])
    df["water_score"] = _scale_0_1(df["m3_saved_per_usd"])
    if mode == "Energy only":
        df["score"] = df["energy_score"]
    elif mode == "Water only":
        df["score"] = df["water_score"]
    else:
        df["score"] = energy_weight * df["energy_score"] + (1 - energy_weight) * df["water_score"]
    df = df.sort_values("score", ascending=False, kind="stable").reset_index(drop=True)
    df["rank"] = np.arange(1, len(df) + 1)
    return df


def format_payback(years: float) -> str:
    """Payback for display: 'never' when there is no annual saving."""
    if years is None or not np.isfinite(years):
        return "never"
    return f"{years:.1f} years"
