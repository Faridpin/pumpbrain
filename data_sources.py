"""
Weather data: Open-Meteo Historical Weather API with a CSV fallback.

No Streamlit here — app.py wraps load_weather() with st.cache_data.
Docs: https://open-meteo.com/en/docs/historical-weather-api
"""

import os
from datetime import date
from pathlib import Path

import pandas as pd
import requests

import config

DATA_DIR = Path(__file__).parent / "data"


def csv_path(lat: float, lon: float, start: date, end: date) -> Path:
    """File name of the cached CSV for one location and period."""
    return DATA_DIR / f"weather_{lat:.2f}_{lon:.2f}_{start}_{end}.csv"


def default_csv_path() -> Path:
    """The committed CSV for the default location and season."""
    return csv_path(config.DEFAULT_LAT, config.DEFAULT_LON,
                    config.DEFAULT_START, config.DEFAULT_END)


def fetch_open_meteo(lat: float, lon: float, start: date, end: date,
                     timeout: float = 10.0) -> pd.DataFrame:
    """
    Download daily ET0 (FAO Penman-Monteith, mm) and rain (mm) from Open-Meteo.
    Raises an exception if the request fails or the answer looks wrong.
    """
    # Set PUMPBRAIN_OFFLINE=1 to test (or present) the CSV fallback on purpose
    if os.environ.get("PUMPBRAIN_OFFLINE") == "1":
        raise ConnectionError("Offline mode (PUMPBRAIN_OFFLINE=1)")
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "daily": ",".join(config.OPEN_METEO_DAILY_VARS),
        "timezone": "auto",
    }
    response = requests.get(config.OPEN_METEO_URL, params=params, timeout=timeout)
    response.raise_for_status()
    daily = response.json()["daily"]

    df = pd.DataFrame({
        "date": pd.to_datetime(daily["time"]),
        "et0_mm": pd.to_numeric(pd.Series(daily["et0_fao_evapotranspiration"]), errors="coerce"),
        "rain_mm": pd.to_numeric(pd.Series(daily["precipitation_sum"]), errors="coerce"),
    })
    if df.empty or df["et0_mm"].isna().all():
        raise ValueError("Open-Meteo returned no ET0 values for this period.")
    return df


def clean_weather(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """
    Fill small gaps: ET0 by linear interpolation, missing rain as 0 mm.
    Returns (clean DataFrame, number of days that were filled).
    """
    df = df.copy()
    missing = int(df["et0_mm"].isna().sum() + df["rain_mm"].isna().sum())
    df["et0_mm"] = df["et0_mm"].interpolate(limit_direction="both")
    df["rain_mm"] = df["rain_mm"].fillna(0.0)
    return df, missing


def read_csv(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=["date"])
    return df[["date", "et0_mm", "rain_mm"]]


def load_weather(lat: float, lon: float, start: date, end: date) -> tuple[pd.DataFrame, str]:
    """
    Get weather for the period. Order of attempts:
      1. Open-Meteo API (then save a CSV copy for offline use)
      2. CSV for the same location and period, if one was saved earlier
      3. The committed default CSV (Fergana Valley, 2026 season)

    Returns (weather DataFrame, short note saying where the data came from).
    """
    path = csv_path(lat, lon, start, end)
    try:
        df = fetch_open_meteo(lat, lon, start, end)
        df, filled = clean_weather(df)
        # Save an offline copy once. An existing CSV (e.g. the committed default)
        # is never overwritten, so the repo file and the demo numbers stay stable.
        if not path.exists():
            try:  # saving is optional (read-only disks are fine)
                DATA_DIR.mkdir(exist_ok=True)
                df.to_csv(path, index=False)
            except OSError:
                pass
        note = "Live data from Open-Meteo Historical Weather API."
        if filled:
            note += f" {filled} missing values were filled."
        return df, note
    except Exception as error:  # network down, API error, bad answer...
        reason = type(error).__name__

    if path.exists():
        return read_csv(path), f"Open-Meteo not reachable ({reason}); using saved CSV {path.name}."

    fallback = default_csv_path()
    if fallback.exists():
        return read_csv(fallback), (
            f"Open-Meteo not reachable ({reason}) and no saved data for this location/period; "
            f"showing the saved default ({config.DEFAULT_LOCATION_NAME}, "
            f"{config.DEFAULT_START} to {config.DEFAULT_END})."
        )
    raise RuntimeError("No weather data: Open-Meteo is not reachable and no CSV is saved.")
