"""results_summary.md must contain the key season numbers and the assumptions."""

import pandas as pd

import calculations as calc
import config
import report


def test_summary_contains_key_numbers():
    weather = pd.DataFrame({"date": pd.date_range("2026-04-01", "2026-10-31"),
                            "et0_mm": 5.0, "rain_mm": 0.0})
    s = calc.PlanSettings()
    t = calc.season_totals(calc.compute_daily_plan(weather, s), s)
    location = dict(lat=40.4, lon=71.8, start="2026-04-01", end="2026-10-31")
    table = report.assumptions_table(s, location, "Flat", 0.01)
    md = report.summary_markdown(t, s, table, "test weather", None)
    for text in ["Water saved", "Electricity saved", "UZS", "USD", "CO₂ avoided",
                 "Saving days", "Shortage days", "Total shortage gap", "Assumptions used",
                 config.DISCLAIMER]:
        assert text in md
