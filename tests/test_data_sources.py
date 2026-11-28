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


def test_offline_unknown_location_falls_back_to_default(monkeypatch):
    monkeypatch.setenv("PUMPBRAIN_OFFLINE", "1")
    df, note = data_sources.load_weather(10.0, 10.0, date(2025, 5, 1), date(2025, 6, 1))
    assert len(df) > 0
    assert "saved default" in note
