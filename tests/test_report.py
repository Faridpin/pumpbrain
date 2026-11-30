"""results_summary.md must contain the key season numbers and the assumptions."""

import pandas as pd

import calculations as calc
import config
import report


def make_summary(baseline_type):
    dates = pd.date_range("2026-04-01", "2026-10-31")
    et0 = [7.0 if d.month in (6, 7, 8) else 3.0 for d in dates]
    weather = pd.DataFrame({"date": dates, "et0_mm": et0, "rain_mm": 0.0})
    s = calc.PlanSettings(baseline_type=baseline_type)
    t = calc.season_totals(calc.compute_daily_plan(weather, s), s)
    location = dict(lat=40.4, lon=71.8, start="2026-04-01", end="2026-10-31")
    table = report.assumptions_table(s, location, t, 0.01)
    return report.summary_markdown(t, s, table, "test weather", None), table


def test_summary_contains_key_numbers():
    md, _ = make_summary("monthly")
    for text in ["Water saved", "of baseline pumping", "Electricity saved", "range",
                 "pump efficiency 0.8 to 0.60", "UZS", "USD", "CO₂ avoided", "Saving days",
                 "Shortage days", "Total shortage gap", "Assumptions used",
                 "one sample station of 2,000 ha", "Groundwater & soil contribution",
                 config.DISCLAIMER]:
        assert text in md


def test_default_monthly_baseline_is_labelled_in_summary_and_table():
    md, table = make_summary("monthly")
    assert config.MONTHLY_BASELINE_LABEL in md
    row = table[table["Parameter"].str.startswith("Baseline")].iloc[0]
    assert row["Type"] == "SAMPLE"
    assert config.MONTHLY_BASELINE_LABEL in row["Source / note"]


def test_peak_baseline_is_labelled_upper_bound():
    md, table = make_summary("peak")
    assert config.PEAK_BASELINE_LABEL in md
    assert "Upper-bound scenario" in config.PEAK_BASELINE_LABEL
    row = table[table["Parameter"].str.startswith("Baseline")].iloc[0]
    assert "upper bound" in row["Parameter"]


def test_flat_baseline_label():
    md, table = make_summary("flat")
    assert "flat design norm" in md
    assert config.PEAK_BASELINE_LABEL not in md
    assert config.MONTHLY_BASELINE_LABEL not in md
