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
    md, _ = make_summary("peak")
    for text in ["Water saved", "of baseline pumping", "Electricity saved", "range", "UZS",
                 "USD", "CO₂ avoided", "Saving days", "Shortage days", "Total shortage gap",
                 "Assumptions used", "one sample station of 10,000 ha", config.DISCLAIMER]:
        assert text in md


def test_peak_baseline_is_labelled_in_summary_and_table():
    md, table = make_summary("peak")
    assert config.PEAK_BASELINE_LABEL in md
    row = table[table["Parameter"].str.startswith("Baseline")].iloc[0]
    assert row["Type"] == "SAMPLE"
    assert config.PEAK_BASELINE_LABEL in row["Source / note"]


def test_flat_baseline_label():
    md, table = make_summary("flat")
    assert "flat design norm" in md
    assert config.PEAK_BASELINE_LABEL not in md
