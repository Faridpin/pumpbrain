"""
Season check: run the PLAN module on the default weather and print the totals.
Usage (from the pumpbrain folder):  python season_check.py
"""

import calculations as calc
import config
from data_sources import load_weather

weather, note = load_weather(config.DEFAULT_LAT, config.DEFAULT_LON,
                             config.DEFAULT_START, config.DEFAULT_END)
s = calc.PlanSettings()
t = calc.season_totals(calc.compute_daily_plan(weather, s), s)

print(f"Weather: {note}")
print(f"Location {config.DEFAULT_LAT}, {config.DEFAULT_LON}; {len(weather)} days "
      f"{weather['date'].min().date()} to {weather['date'].max().date()}")
print(f"Crop season: {s.planting_date} + {sum(s.stage_days)} days "
      f"-> {t['irrigation_days']} irrigation days in range")
print("-" * 60)
print(f"Total ET0 (season)           {t['total_et0_mm']:10.0f} mm")
print(f"Total ETc (season)           {t['total_etc_mm']:10.0f} mm")
print(f"Total rain / effective rain  {t['total_rain_mm']:6.0f} / {t['total_eff_rain_mm']:.0f} mm")
print(f"Net irrigation need          {t['net_need_m3_per_ha']:10.0f} m3/ha")
print(f"Recommended pumping          {t['recommended_m3_per_ha']:10.0f} m3/ha  "
      f"(net / {s.field_eff * s.canal_eff:.3f})")
print(f"Baseline pumping ({t['baseline_type_used']}, {t['baseline_l_s_ha']:.2f} l/s/ha) "
      f"{t['baseline_m3_per_ha']:7.0f} m3/ha")
print(f"Planned pumping              {t['planned_m3_per_ha']:10.0f} m3/ha")
print(f"Saved water                  {t['saved_m3']:14,.0f} m3  "
      f"({(t['saved_m3'] / t['baseline_m3'] if t['baseline_m3'] else 0):.1%} of baseline)")
print(f"Saved electricity            {t['saved_kwh']:14,.0f} kWh "
      f"({t['kwh_per_m3']:.3f} kWh/m3; range {t['saved_kwh_low']:,.0f}–{t['saved_kwh_high']:,.0f})")
print(f"Saving days                  {t['saving_days']:10d}")
print(f"Shortage days                {t['shortage_days']:10d}  "
      f"(total gap {t['shortage_gap_m3']:,.0f} m3)")
print(f"Peak day {t['peak_date']}: net need {t['peak_net_need_m3']:,.0f} m3, "
      f"recommended {t['peak_recommended_m3']:,.0f} m3 vs baseline {t['peak_baseline_m3']:,.0f} m3")
