"""Tests for calculations.py. Run from the pumpbrain folder:  pytest"""

from datetime import date

import numpy as np
import pandas as pd
import pytest

import calculations as calc
import config


# ---------------------------------------------------------------------------
# Unit conversions
# ---------------------------------------------------------------------------
def test_design_allowance_conversion():
    assert calc.l_s_ha_to_m3_ha_day(0.40) == pytest.approx(34.56)


def test_energy_per_m3():
    assert calc.energy_per_m3(50, 0.6) == pytest.approx(0.227, abs=0.001)


def test_one_mm_over_one_ha_is_10_m3():
    assert calc.mm_to_m3(1, 1) == pytest.approx(10.0)


# ---------------------------------------------------------------------------
# Kc curve (FAO-56 Eq. 66)
# ---------------------------------------------------------------------------
STAGES = (30, 50, 60, 55)


def kc(day):
    return calc.kc_for_day(day, STAGES, 0.35, 1.20, 0.70)


def test_kc_stage_boundaries():
    assert kc(0) == 0.0                 # before planting
    assert kc(1) == pytest.approx(0.35)
    assert kc(30) == pytest.approx(0.35)    # end of initial stage
    assert kc(80) == pytest.approx(1.20)    # end of development stage
    assert kc(140) == pytest.approx(1.20)   # end of mid-season stage
    assert kc(195) == pytest.approx(0.70)   # last day of late season
    assert kc(196) == 0.0               # after harvest


def test_kc_linear_interpolation():
    # halfway through development: 30 + 25 = day 55
    assert kc(55) == pytest.approx((0.35 + 1.20) / 2)
    # one fifth through late season: 140 + 11 = day 151
    assert kc(151) == pytest.approx(1.20 + 11 / 55 * (0.70 - 1.20))


# ---------------------------------------------------------------------------
# PLAN module
# ---------------------------------------------------------------------------
def make_weather(et0, rain, start="2026-04-01"):
    dates = pd.date_range(start, periods=len(et0), freq="D")
    return pd.DataFrame({"date": dates, "et0_mm": et0, "rain_mm": rain})


def simple_settings(**overrides):
    """One-stage-style settings with Kc = 1 so the numbers are easy to check."""
    s = calc.PlanSettings(
        planting_date=date(2026, 4, 3),
        stage_days=(2, 1, 2, 1),          # season = 3 Apr to 8 Apr
        kc_ini=1.0, kc_mid=1.0, kc_end=1.0,
        rain_eff_factor=0.75, area_ha=100,
        gw_contribution=0.0,               # irrigation supplies all net need
        field_eff=0.5, canal_eff=0.5,      # recommended = 4 x net need
        baseline_type="flat",              # flat norm: easy numbers
        design_allowance_l_s_ha=0.40,      # baseline = 3,456 m3/day for 100 ha
    )
    for key, value in overrides.items():
        setattr(s, key, value)
    return s


def test_net_need_never_negative_and_zero_outside_season():
    # 10 days, heavy rain on some days, season covers days 3..8 only
    weather = make_weather(et0=[5] * 10, rain=[0, 0, 50, 0, 20, 0, 0, 0, 0, 0])
    df = calc.compute_daily_plan(weather, simple_settings())
    assert (df["net_need_mm"] >= 0).all()
    outside = ~df["in_season"]
    assert outside.sum() == 4
    for col in ["net_need_m3", "recommended_m3", "baseline_m3", "planned_m3", "saved_m3"]:
        assert (df.loc[outside, col] == 0).all(), col


def test_planned_never_above_baseline_and_saved_never_negative():
    rng = np.random.default_rng(0)
    weather = make_weather(et0=rng.uniform(0, 12, 60), rain=rng.uniform(0, 20, 60))
    s = simple_settings(stage_days=(10, 15, 20, 10))
    df = calc.compute_daily_plan(weather, s)
    assert (df["planned_m3"] <= df["baseline_m3"] + 1e-9).all()
    assert (df["saved_m3"] >= 0).all()


def test_shortage_day_adds_zero_savings():
    # Day 3 (in season): ET0 = 10 mm -> net 10 mm -> 10,000 m3 net -> 40,000 m3 recommended
    weather = make_weather(et0=[0, 0, 10, 0, 0, 0, 0, 0], rain=[0] * 8)
    df = calc.compute_daily_plan(weather, simple_settings())
    day = df.iloc[2]
    assert day["recommended_m3"] == pytest.approx(40_000)
    assert day["baseline_m3"] == pytest.approx(3_456)
    assert bool(day["shortage"])
    assert day["saved_m3"] == 0
    assert day["planned_m3"] == pytest.approx(day["baseline_m3"])
    assert day["shortage_gap_m3"] == pytest.approx(40_000 - 3_456)


def test_low_need_day_saves_baseline_minus_recommended():
    # Day 3: ET0 = 0.5 mm -> 500 m3 net -> 2,000 m3 recommended < 3,456 baseline
    weather = make_weather(et0=[0, 0, 0.5, 0, 0, 0, 0, 0], rain=[0] * 8)
    df = calc.compute_daily_plan(weather, simple_settings())
    day = df.iloc[2]
    assert day["recommended_m3"] == pytest.approx(2_000)
    assert not bool(day["shortage"])
    assert day["saved_m3"] == pytest.approx(3_456 - 2_000)


def test_monthly_baseline_schedule():
    # Season runs 3 Apr - 8 Apr; give April 0.80 l/s/ha instead of the flat 0.40
    weather = make_weather(et0=[0] * 8, rain=[0] * 8)
    s = simple_settings(baseline_type="monthly", monthly_allowance_l_s_ha={4: 0.80})
    df = calc.compute_daily_plan(weather, s)
    in_season = df[df["in_season"]]
    assert np.allclose(in_season["baseline_m3"], 0.80 * 86.4 * 100)
    assert (df.loc[~df["in_season"], "baseline_m3"] == 0).all()


def test_monthly_baseline_falls_back_to_flat_norm():
    weather = make_weather(et0=[0] * 8, rain=[0] * 8)
    s = simple_settings(baseline_type="monthly", monthly_allowance_l_s_ha={7: 0.90})  # no April
    df = calc.compute_daily_plan(weather, s)
    assert np.allclose(df.loc[df["in_season"], "baseline_m3"], 3_456)


# ---------------------------------------------------------------------------
# Peak-sized baseline (fixed schedule sized for 1 June – 31 August demand)
# ---------------------------------------------------------------------------
def summer_weather():
    """1 Apr – 30 Sep. ET0 2 mm off-peak; June 4, July 8, August 6 mm. No rain."""
    dates = pd.date_range("2026-04-01", "2026-09-30", freq="D")
    et0 = np.select([dates.month == 6, dates.month == 7, dates.month == 8], [4.0, 8.0, 6.0], 2.0)
    return pd.DataFrame({"date": dates, "et0_mm": et0, "rain_mm": 0.0})


def peak_settings():
    # Kc = 1 for the whole 183-day season (1 Apr – 30 Sep); recommended = 40 x ET0 m3/ha/day
    return simple_settings(baseline_type="peak", planting_date=date(2026, 4, 1),
                           stage_days=(40, 40, 50, 53))


def test_peak_sized_baseline_is_average_peak_need_on_every_irrigation_day():
    s = peak_settings()
    df = calc.compute_daily_plan(summer_weather(), s)
    peak_avg_mm = (30 * 4 + 31 * 8 + 31 * 6) / 92             # 6.02 mm/day
    expected_m3_ha_day = peak_avg_mm * 10 / (0.5 * 0.5)         # need at the pump
    season = df[df["in_season"]]
    assert len(season) == 183
    assert np.allclose(season["baseline_m3"], expected_m3_ha_day * s.area_ha)  # constant
    assert np.allclose(season["allowance_l_s_ha"], expected_m3_ha_day / 86.4)
    totals = calc.season_totals(df, s)
    assert totals["baseline_type_used"] == "peak"
    assert totals["peak_days"] == 92
    assert totals["shortage_days"] == 31                       # only July is above average
    assert totals["saving_days"] == 183 - 31
    assert (df["planned_m3"] <= df["baseline_m3"] + 1e-9).all()


def test_peak_sized_baseline_falls_back_to_flat_without_summer_days():
    s = simple_settings(baseline_type="peak")                  # season 3–8 April only
    df = calc.compute_daily_plan(make_weather(et0=[3] * 8, rain=[0] * 8), s)
    assert np.allclose(df.loc[df["in_season"], "baseline_m3"], 3_456)
    assert calc.season_totals(df, s)["baseline_type_used"] == "flat"


def test_peak_sized_never_pumps_more_than_baseline_random_weather():
    rng = np.random.default_rng(1)
    dates = pd.date_range("2026-04-01", "2026-10-31", freq="D")
    weather = pd.DataFrame({"date": dates, "et0_mm": rng.uniform(0, 10, len(dates)),
                            "rain_mm": rng.uniform(0, 15, len(dates))})
    for kind in calc.BASELINE_TYPES:                            # real defaults, each baseline
        s = calc.PlanSettings(baseline_type=kind)
        df = calc.compute_daily_plan(weather, s)
        assert (df["planned_m3"] <= df["baseline_m3"] + 1e-9).all(), kind
        assert (df["saved_m3"] >= 0).all(), kind
        assert (df.loc[df["shortage"], "saved_m3"] == 0).all(), kind  # shortages never save


def test_kwh_range_low_is_pump_eff_0_8_high_is_sidebar_eff():
    s = peak_settings()                                         # sidebar efficiency 0.6
    t = calc.season_totals(calc.compute_daily_plan(summer_weather(), s), s)
    assert t["saved_kwh_low"] == pytest.approx(t["saved_m3"] * s.lift_m / (367 * 0.8))
    assert t["saved_kwh_high"] == pytest.approx(t["saved_kwh"])  # = sidebar efficiency
    assert t["saved_kwh_low"] < t["saved_kwh_high"]
    assert t["saved_pct_of_baseline"] == pytest.approx(t["saved_m3"] / t["baseline_m3"])


def test_kwh_range_stays_ordered_when_sidebar_pump_is_better_than_0_8():
    s = peak_settings()
    s.pump_eff = 0.9
    t = calc.season_totals(calc.compute_daily_plan(summer_weather(), s), s)
    assert t["saved_kwh_low"] == pytest.approx(t["saved_kwh"])
    assert t["saved_kwh_high"] == pytest.approx(t["saved_m3"] * s.lift_m / (367 * 0.8))


# ---------------------------------------------------------------------------
# Groundwater & soil contribution and the default monthly baseline
# ---------------------------------------------------------------------------
def test_groundwater_contribution_scales_net_need():
    weather = make_weather(et0=[0, 0, 6, 6, 6, 6, 6, 6], rain=[0, 0, 0, 4, 0, 0, 0, 0])
    full = calc.compute_daily_plan(weather, simple_settings(gw_contribution=0.0))
    half = calc.compute_daily_plan(weather, simple_settings(gw_contribution=0.5))
    # net need = max(0, ETc - effective rain) x (1 - contribution)
    assert np.allclose(half["net_need_mm"], full["net_need_mm"] * 0.5)
    assert half.loc[3, "net_need_mm"] == pytest.approx((6 - 0.75 * 4) * 0.5)
    assert np.allclose(half["recommended_m3"], full["recommended_m3"] * 0.5)


def test_default_baseline_is_the_sample_monthly_schedule():
    s = calc.PlanSettings()
    assert s.baseline_type == "monthly"
    assert s.monthly_allowance_l_s_ha == config.DEFAULT_MONTHLY_ALLOWANCE_L_S_HA
    dates = pd.date_range("2026-04-01", "2026-10-31", freq="D")
    weather = pd.DataFrame({"date": dates, "et0_mm": 5.0, "rain_mm": 0.0})
    df = calc.compute_daily_plan(weather, s)
    july = df[(df["date"].dt.month == 7)]
    assert np.allclose(july["baseline_m3"], 1.22 * 86.4 * s.area_ha)
    assert (df.loc[~df["in_season"], "baseline_m3"] == 0).all()   # before 15 Apr: no pumping


def test_config_defaults_for_calibration():
    assert config.IRRIGATED_AREA_HA == 2_000
    assert config.PUMP_LIFT_M == 40
    assert config.FIELD_EFFICIENCY == 0.65 and config.CANAL_EFFICIENCY == 0.75
    assert config.GW_SOIL_CONTRIBUTION == 0.50


def test_season_totals_counts():
    weather = make_weather(et0=[0, 0, 10, 0.5, 0, 0, 0, 0], rain=[0] * 8)
    s = simple_settings()
    totals = calc.season_totals(calc.compute_daily_plan(weather, s), s)
    assert totals["irrigation_days"] == 6
    assert totals["shortage_days"] == 1
    assert totals["saving_days"] == 5
    # saved kWh = saved m3 x energy per m3
    assert totals["saved_kwh"] == pytest.approx(
        totals["saved_m3"] * calc.energy_per_m3(s.lift_m, s.pump_eff))


# ---------------------------------------------------------------------------
# FIX module
# ---------------------------------------------------------------------------
TARIFF_USD = config.TARIFF_UZS_PER_KWH / config.USD_RATE_UZS


def sample_fix():
    return calc.compute_fix_table(pd.DataFrame(config.SAMPLE_CANAL_SECTIONS), TARIFF_USD)


def test_gravity_section_has_zero_energy():
    df = sample_fix()
    gravity = df[~df["is_after_pump"]]
    assert len(gravity) >= 1
    assert (gravity["energy_lost_kwh_per_year"] == 0).all()


def test_payback_with_zero_annual_cost_is_never():
    sections = pd.DataFrame([dict(
        name="no value", length_km=1, loss_m3_per_year=1000, is_after_pump=False,
        cumulative_lift_m=0, pump_efficiency=0.6, repair_cost_usd=5000,
        water_value_usd_per_m3=0.0)])
    df = calc.compute_fix_table(sections, TARIFF_USD)
    assert np.isinf(df.loc[0, "payback_years"])
    assert calc.format_payback(df.loc[0, "payback_years"]) == "never"


def test_post_pump_section_outranks_big_gravity_leak_on_energy():
    df = sample_fix()
    ranked = calc.rank_sections(df, "Energy only")
    rank = dict(zip(ranked["name"], ranked["rank"]))
    gravity_big = "S1 Main canal, gravity (unlined)"
    post_pump = "S2 Lift canal after Pump Station 1"
    assert rank[post_pump] < rank[gravity_big]
    # ...even though the gravity section loses 5x more water
    losses = dict(zip(df["name"], df["loss_m3_per_year"]))
    assert losses[gravity_big] > losses[post_pump]


def test_clean_sections_skips_rows_without_cost_or_loss():
    raw = pd.DataFrame(config.SAMPLE_CANAL_SECTIONS)
    raw.loc[2, "repair_cost_usd"] = 0            # free repair: cannot rank per USD
    raw.loc[3, "loss_m3_per_year"] = np.nan      # half-filled new row
    clean, skipped = calc.clean_sections(raw, 0.6)
    assert skipped == 2
    assert len(clean) == 3
    assert (clean["repair_cost_usd"] > 0).all()


def test_clean_sections_fills_names_and_unique_ids():
    raw = pd.DataFrame(config.SAMPLE_CANAL_SECTIONS)
    raw.loc[1, "name"] = raw.loc[0, "name"]      # duplicate name
    raw.loc[4, "name"] = None                    # empty name
    raw.loc[4, "pump_efficiency"] = np.nan
    clean, _ = calc.clean_sections(raw, 0.6)
    assert clean["section_id"].is_unique
    assert clean.loc[4, "name"] == "Section 5"
    assert clean.loc[4, "pump_efficiency"] == 0.6
    # rankings can be joined one-to-one on section_id even with duplicate names
    fx = calc.compute_fix_table(clean.assign(water_value_usd_per_m3=0.01), TARIFF_USD)
    a, b = calc.rank_sections(fx, "Water only"), calc.rank_sections(fx, "Energy only")
    assert len(a.merge(b, on="section_id")) == len(clean)


def test_combined_scores_between_0_and_1():
    ranked = calc.rank_sections(sample_fix(), "Combined", energy_weight=0.7)
    assert ranked["score"].between(0, 1).all()
    assert ranked["score"].is_monotonic_decreasing
