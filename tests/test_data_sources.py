"""The weather loader must still work when Open-Meteo is unreachable."""

from datetime import date

import config
import data_sources


def test_offline_uses_committed_csv(monkeypatch):
    monkeypatch.setenv("PUMPBRAIN_OFFLINE", "1")
    df, note = data_sources.load_weather(config.DEFAULT_LAT, config.DEFAULT_LON,
                                         config.DEFAULT_START, config.DEFAULT_END)
    assert len(df) == (config.DEFAULT_END - config.DEFAULT_START).days + 1
    assert "saved CSV" in note
    assert df["et0_mm"].notna().all()


def test_live_fetch_saves_once_and_never_overwrites(monkeypatch, tmp_path):
    import pandas as pd
    monkeypatch.setattr(data_sources, "DATA_DIR", tmp_path)
    fake = pd.DataFrame({"date": pd.date_range("2026-05-01", periods=3),
                         "et0_mm": [1.0, 2.0, 3.0], "rain_mm": [0.0, 0.0, 0.0]})
    monkeypatch.setattr(data_sources, "fetch_open_meteo", lambda *a, **k: fake)
    start, end = date(2026, 5, 1), date(2026, 5, 3)
    data_sources.load_weather(1.0, 2.0, start, end)
    path = data_sources.csv_path(1.0, 2.0, start, end)
    assert path.exists()                         # first live call saves a copy
    path.write_text("date,et0_mm,rain_mm\n2026-05-01,9,9\n")
    data_sources.load_weather(1.0, 2.0, start, end)
    assert "9,9" in path.read_text()             # second call left it alone


def test_offline_unknown_location_falls_back_to_default(monkeypatch):
    monkeypatch.setenv("PUMPBRAIN_OFFLINE", "1")
    df, note = data_sources.load_weather(10.0, 10.0, date(2025, 5, 1), date(2025, 6, 1))
    assert len(df) > 0
    assert "saved default" in note
