# PumpBrain: finding wasted electricity in pumped irrigation

Hackathon demo for the CECECO Clean Energy Hackathon 2027, Track 1.

PumpBrain compares three numbers for a pumping station's service area: the water crops
**need**, the water **pumped** and the water **delivered**. It has two modules:

- **PLAN**: a daily pumping plan that follows crop need (FAO-56 crop coefficients × real
  weather). It **never asks a station to pump more than it does today**; it only cuts pumping
  on low-need days. Days when crops need more than the norm are shown as *shortage warnings*,
  not savings.
- **FIX**: ranks canal sections for repair by electricity (and water) saved per dollar. A small
  leak after a pump can beat a big leak on a gravity canal.

> Demo with illustrative values; real savings must be verified in a pilot by comparing the
> pump's electricity meter while confirming farmers receive the same water.

## Run it locally

Needs **Python 3.12 or newer**.

```bash
cd pumpbrain
pip install -r requirements.txt
streamlit run app.py
```

The app opens at http://localhost:8501.

Other useful commands:

```bash
pytest                    # run the tests
python season_check.py    # print the season totals in the terminal
```

To test the offline fallback on purpose (PowerShell):

```powershell
$env:PUMPBRAIN_OFFLINE = "1"; streamlit run app.py
```

## Real data vs sample data

| Data | Status | Source |
|---|---|---|
| Daily ET0 and rain | **REAL** | [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api) (`et0_fao_evapotranspiration`, `precipitation_sum`), no key needed |
| Cotton Kc and stage lengths | **REAL** (published) | FAO-56, Chapter 6, Tables 11 and 12 |
| Electricity tariff (1,100 UZS/kWh) | **REAL** | Base tariff for legal entities incl. VAT from 1 June 2026, Cabinet of Ministers Resolution No. 243 |
| Exchange rate (12,018 UZS/USD) | **REAL** | Central Bank of Uzbekistan, rate dated 28 Nov 2026 (12,017.70; update before submitting) |
| Grid emission factor (0.532 kg CO₂/kWh) | **REAL** (dated) | UNFCCC CDM standardized baseline ASB0003 for Uzbekistan (2013), combined margin |
| Baseline (today's pumping), default: monthly schedule | **SAMPLE** | Apr 0.16, May 0.31, Jun 0.91, Jul 1.22, Aug 1.21, Sep 0.70, Oct 0.29 l/s/ha. *SAMPLE baseline: fixed monthly schedule about 33% above crop need, in line with Fergana field trials where ET-based scheduling saved 25–34% of water. A real pilot uses the station's own meter data.* |
| Area (2,000 ha), pump lift (40 m), canal sections, repair costs | **SAMPLE** | illustrative values in `config.py` |
| Groundwater & soil contribution (50%) | **ASSUMPTION** | In Fergana/Andijan, seasonal cotton irrigation requirements are 3,000–5,900 m³/ha (hydromodule zones) vs ~9,000 m³/ha full FAO crop need, because shallow groundwater and soil moisture supply part of the crop's water |
| Field efficiency (0.65), canal efficiency (0.75: mix of lined and unlined), rain factor, pump efficiency, planting date | **ASSUMPTION** | working values that a pilot must confirm |

Every default is in `config.py` with its source, and every value can be changed in the app
sidebar. The *Assumptions & Sources* tab lists the values in use.

**Baseline (what the station pumps today).** Savings are measured against a baseline, and the
results depend strongly on it. Three types are available in the sidebar:

- **Monthly schedule**, the default: a fixed monthly schedule (editable in the sidebar).
  *SAMPLE baseline: fixed monthly schedule about 33% above crop need, in line with Fergana
  field trials where ET-based scheduling saved 25–34% of water. A real pilot uses the
  station's own meter data.*
- **Fixed schedule (peak-sized)**, an upper-bound scenario: the average need at the pump
  (net need ÷ (field × canal efficiency)) over 1 June – 31 August as a constant on every
  irrigation day.
- **Flat design norm**: 0.40 l/s/ha every irrigation day (a design allowance from a cited study).

The *Assumptions & Sources* tab shows all three side by side. Electricity saved is shown
with a range from a good pump (efficiency 0.8, low) to the sidebar pump efficiency (high).

**Net irrigation need** = max(0, ETc − effective rain) × (1 − groundwater & soil
contribution). The contribution (default 50%) reflects shallow groundwater and soil
moisture in the Fergana Valley.

**Offline:** weather is cached in `data/` as a CSV. If Open-Meteo can't be reached, the app
loads the saved CSV and shows a notice. The default 2026 Fergana Valley season CSV is committed
to the repo, so the demo always works.

## Files

| File | What it does |
|---|---|
| `app.py` | Streamlit page: sidebar, 4 tabs, download button |
| `calculations.py` | All formulas (pure functions, no Streamlit) |
| `data_sources.py` | Open-Meteo download + CSV fallback |
| `config.py` | All default values, labels and sources |
| `charts.py` | Plotly figures (colour-blind-friendly palette) |
| `report.py` | Assumptions table and `results_summary.md` text |
| `season_check.py` | Prints season totals in the terminal |
| `data/` | Cached weather CSV (commit it!) |
| `tests/` | pytest tests |

## Outputs for the proposal

- **Chart images:** hover over any chart and click the 📷 camera icon (top right) to download a
  PNG. PNGs are saved at 2× resolution.
- **Numbers:** click **Download results_summary.md** (Overview or Assumptions tab). It contains
  the season totals, the top FIX section and every assumption used. When you run the app
  locally, a copy is also written next to `app.py`.

## Deploy to Streamlit Community Cloud (free)

1. Put the `pumpbrain` folder in a GitHub repository. Make sure `data/*.csv` is committed:
   ```bash
   git init
   git add .
   git commit -m "PumpBrain demo"
   git branch -M main
   git remote add origin https://github.com/<your-user>/pumpbrain.git
   git push -u origin main
   ```
2. Go to https://share.streamlit.io and sign in with GitHub.
3. Click **Create app**, then **Deploy a public app from GitHub**.
4. Choose your repository and branch `main`. Set **Main file path** to `app.py` (or
   `pumpbrain/app.py` if the folder sits inside a bigger repository).
5. Open **Advanced settings** and choose **Python 3.12** (or newer).
6. Click **Deploy**. The first build takes a few minutes. `requirements.txt` is installed
   automatically, and no secrets are needed.

On Streamlit Cloud the disk is temporary: new weather downloads are cached in memory and in a
temporary CSV, but the committed default CSV is always there as the fallback.
