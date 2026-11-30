"""
PumpBrain configuration: every default value lives here, with its source.

Labels used throughout:
  REAL     = taken from a published source or a live data feed
  SAMPLE   = an illustrative value for the demo, NOT measured data
  ASSUMPTION = a reasonable working value that a pilot must confirm

Change values here (or in the app sidebar) — nothing else in the code hard-codes them.
"""

from datetime import date

# ---------------------------------------------------------------------------
# Weather (REAL data from Open-Meteo Historical Weather API, free, no key)
# Docs: https://open-meteo.com/en/docs/historical-weather-api
# ---------------------------------------------------------------------------
OPEN_METEO_URL = "https://archive-api.open-meteo.com/v1/archive"
OPEN_METEO_DAILY_VARS = ["et0_fao_evapotranspiration", "precipitation_sum"]  # both in mm

DEFAULT_LOCATION_NAME = "Fergana Valley, Uzbekistan"
DEFAULT_LAT = 40.4
DEFAULT_LON = 71.8
DEFAULT_START = date(2026, 4, 1)
DEFAULT_END = date(2026, 10, 31)

# ---------------------------------------------------------------------------
# Crop: cotton, FAO-56 single crop coefficient method
# Source: Allen et al. (1998), FAO Irrigation and Drainage Paper 56, Chapter 6
#   https://www.fao.org/4/x0490e/x0490e0b.htm
# ---------------------------------------------------------------------------
CROP_NAME = "Cotton"

# FAO-56 Table 12, cotton: Kc ini = 0.35, Kc mid = 1.15–1.20, Kc end = 0.70–0.50.
# We take Kc mid = 1.20 (upper end): FAO-56 Eq. 62 raises Kc mid in dry, windy
# climates (RHmin < 45 %), which fits the Fergana summer. This gives a HIGHER
# crop need, so it is the cautious choice for savings (it does not inflate them).
# We take Kc end = 0.70 (upper end of 0.70–0.50, crop not left to dry out fully).
KC_INI = 0.35  # FAO-56 Table 12
KC_MID = 1.20  # FAO-56 Table 12 (range 1.15–1.20)
KC_END = 0.70  # FAO-56 Table 12 (range 0.70–0.50)

# FAO-56 Table 11, cotton, row "30 / 50 / 60 / 55 (195 days), planted Mar–May,
# Egypt; Pakistan; Calif." — the closest climate match listed for Central Asia.
STAGE_INI_DAYS = 30   # initial stage
STAGE_DEV_DAYS = 50   # crop development stage (Kc rises linearly, FAO-56 Eq. 66)
STAGE_MID_DAYS = 60   # mid-season stage
STAGE_LATE_DAYS = 55  # late-season stage (Kc falls linearly, FAO-56 Eq. 66)

# ASSUMPTION: cotton in Uzbekistan is usually sown in mid-April.
# With 195 days the season runs 15 April – 26 October 2026.
DEFAULT_PLANTING_DATE = date(2026, 4, 15)

# ---------------------------------------------------------------------------
# Rain
# ---------------------------------------------------------------------------
# ASSUMPTION: share of daily rain that the crop can actually use.
# A simple fixed factor; FAO/USDA methods are more detailed. Pilot should refine.
RAIN_EFF_FACTOR = 0.75

# ASSUMPTION: share of the crop's water supplied by shallow groundwater and soil
# moisture (capillary rise), not by irrigation. Net irrigation need =
# max(0, ETc - effective rain) x (1 - contribution).
# Source note (as provided for the project; cite the original hydromodule-zone
# study in the proposal): in Fergana/Andijan, seasonal cotton irrigation
# requirements are 3,000–5,900 m3/ha (hydromodule zones), while the full FAO
# crop need is ~9,000 m3/ha, because shallow groundwater and soil moisture
# supply part of the crop's water.
GW_SOIL_CONTRIBUTION = 0.50       # range 0–0.80 in the sidebar
GW_SOIL_NOTE = ("In Fergana/Andijan, seasonal cotton irrigation requirements are "
                "3,000–5,900 m³/ha (hydromodule zones) vs ~9,000 m³/ha full FAO crop need: "
                "shallow groundwater and soil moisture supply part of the crop's water.")

# ---------------------------------------------------------------------------
# Service area and irrigation efficiencies
# ---------------------------------------------------------------------------
IRRIGATED_AREA_HA = 2_000       # SAMPLE: area served by one pumping station
FIELD_EFFICIENCY = 0.65         # ASSUMPTION: furrow irrigation
CANAL_EFFICIENCY = 0.75         # ASSUMPTION: mix of lined and unlined canals

# ---------------------------------------------------------------------------
# BASELINE = today's pumping. Three types (sidebar):
#   "monthly" Fixed monthly schedule — DEFAULT (SAMPLE values below)
#   "peak"    Fixed schedule sized for peak demand — upper-bound scenario
#   "flat"    Flat design norm (DESIGN_ALLOWANCE_L_S_HA every irrigation day)
# ---------------------------------------------------------------------------
DEFAULT_BASELINE_TYPE = "monthly"

# SAMPLE default monthly schedule (l/s/ha), about 33 % above crop need with the
# defaults above. Months not listed fall back to the flat design norm (they are
# outside the cotton season, so they do not affect results).
DEFAULT_MONTHLY_ALLOWANCE_L_S_HA = {4: 0.16, 5: 0.31, 6: 0.91, 7: 1.22,
                                    8: 1.21, 9: 0.70, 10: 0.29}
MONTHLY_BASELINE_LABEL = (
    "SAMPLE baseline: fixed monthly schedule about 33% above crop need, in line with "
    "Fergana field trials where ET-based scheduling saved 25–34% of water. "
    "A real pilot uses the station's own meter data.")

# Peak-sized schedule (upper-bound scenario): a fixed schedule sized for peak
# summer demand. Rule: baseline per ha per day = AVERAGE recommended pumping
# (net need / (field eff x canal eff)) over the peak period below, applied as a
# constant to every irrigation day.
PEAK_PERIOD = ((6, 1), (8, 31))   # (month, day) from 1 June to 31 August
PEAK_BASELINE_LABEL = ("Upper-bound scenario (SAMPLE): fixed schedule sized for peak demand. "
                       "A real pilot uses the station's own meter data.")

# Fixed design norm. Source quoted in the brief: one study found design
# allowance 0.40 l/s/ha vs 0.21 l/s/ha actually required. 0.40 l/s/ha = 34.56 m3/ha/day.
DESIGN_ALLOWANCE_L_S_HA = 0.40

# ---------------------------------------------------------------------------
# Pump and electricity
# ---------------------------------------------------------------------------
PUMP_LIFT_M = 40.0              # SAMPLE: total pumping head of the station
PUMP_EFFICIENCY = 0.60          # ASSUMPTION: older pump + motor set (wire-to-water)
# Range shown for electricity saved: LOW = a good pump at this efficiency (fewer
# kWh per m3); HIGH = the pump efficiency set in the sidebar.
PUMP_EFF_BEST = 0.80
# REAL: base electricity tariff for legal entities (tariff groups I, II, IV),
# incl. VAT, in force from 1 June 2026 — Cabinet of Ministers Resolution
# No. 243 of 15 May 2026 (raised from 1,000 UZS/kWh). Pumping stations of
# water organisations may have a special tariff: check with the operator.
TARIFF_UZS_PER_KWH = 1_100

# REAL: Central Bank of Uzbekistan official rate dated 28 November 2026
# (12,017.70 UZS per USD), the latest published rate as checked on
# 30 November 2026 via cbu.uz/en/arkhiv-kursov-valyut/json/USD/. Rounded.
USD_RATE_UZS = 12_018
USD_RATE_DATE = "28 Nov 2026"

# OFFICIAL but dated: UNFCCC CDM standardized baseline ASB0003 v01.0 "Grid
# emission factor for the Republic of Uzbekistan" (approved 7 Oct 2013),
# Table 1: combined margin for project activities other than wind and solar,
# first crediting period = 0.532 tCO2/MWh (= kg CO2/kWh). Built on 2007–2011
# data; the cautious (lower) end of published values for Uzbekistan.
GRID_EMISSION_KG_PER_KWH = 0.532

# ---------------------------------------------------------------------------
# FIX module — SAMPLE canal sections (all values are illustrative)
# ---------------------------------------------------------------------------
WATER_VALUE_USD_PER_M3 = 0.01   # SAMPLE: value of one m3 of saved water

SAMPLE_CANAL_SECTIONS = [
    # A big leak on a gravity canal: lots of water, but no pumping energy in it.
    dict(name="S1 Main canal, gravity (unlined)", length_km=12.0,
         loss_m3_per_year=2_000_000, is_after_pump=False, cumulative_lift_m=0.0,
         pump_efficiency=0.60, repair_cost_usd=400_000,
         water_value_usd_per_m3=WATER_VALUE_USD_PER_M3),
    # A smaller leak after a 50 m lift.
    dict(name="S2 Lift canal after Pump Station 1", length_km=3.0,
         loss_m3_per_year=400_000, is_after_pump=True, cumulative_lift_m=50.0,
         pump_efficiency=0.60, repair_cost_usd=120_000,
         water_value_usd_per_m3=WATER_VALUE_USD_PER_M3),
    # An even smaller leak, but after two pump stages (90 m lifted in total).
    dict(name="S3 Distributor after 2-stage lift", length_km=2.0,
         loss_m3_per_year=250_000, is_after_pump=True, cumulative_lift_m=90.0,
         pump_efficiency=0.55, repair_cost_usd=90_000,
         water_value_usd_per_m3=WATER_VALUE_USD_PER_M3),
    dict(name="S4 Branch canal, gravity", length_km=6.0,
         loss_m3_per_year=900_000, is_after_pump=False, cumulative_lift_m=0.0,
         pump_efficiency=0.60, repair_cost_usd=250_000,
         water_value_usd_per_m3=WATER_VALUE_USD_PER_M3),
    dict(name="S5 Flume after small booster pump", length_km=1.5,
         loss_m3_per_year=120_000, is_after_pump=True, cumulative_lift_m=30.0,
         pump_efficiency=0.65, repair_cost_usd=60_000,
         water_value_usd_per_m3=WATER_VALUE_USD_PER_M3),
]

DISCLAIMER = (
    "Demo with illustrative values; real savings must be verified in a pilot by "
    "comparing the pump's electricity meter while confirming farmers receive the "
    "same water."
)
