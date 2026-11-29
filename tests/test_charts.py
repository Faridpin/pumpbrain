"""Charts must build for normal and edge-case data."""

import pandas as pd

import calculations as calc
import charts
import config


def test_ranking_chart_all_gravity_has_sane_axis():
    sections = pd.DataFrame(config.SAMPLE_CANAL_SECTIONS).assign(is_after_pump=False)
    ranked = calc.rank_sections(calc.compute_fix_table(sections, 0.09), "Energy only")
    fig = charts.ranking_chart(ranked, "kwh_saved_per_usd", "kWh/yr per USD", ",.3f")
    assert tuple(fig.layout.xaxis.range) == (0, 1.0)


def test_plan_and_balance_charts_build():
    weather = pd.DataFrame({"date": pd.date_range("2026-04-01", "2026-10-31"),
                            "et0_mm": 5.0, "rain_mm": 0.0})
    s = calc.PlanSettings()
    daily = calc.compute_daily_plan(weather, s)
    assert len(charts.plan_chart(daily).data) > 0
    balance = charts.water_balance_chart(calc.season_totals(daily, s))
    assert balance.layout.shapes[0].showlegend  # crop-need line appears in the legend
