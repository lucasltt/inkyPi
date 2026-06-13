from __future__ import annotations

import importlib.util
from pathlib import Path


PLUGIN_PATH = Path(__file__).resolve().parent.parent / "plugins" / "weather" / "plugin.py"
SPEC = importlib.util.spec_from_file_location("weather_plugin_test", PLUGIN_PATH)
weather = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(weather)


def test_aqi_label():
    assert weather.aqi_label(None) == "N/D"
    assert weather.aqi_label(12) == "Boa"
    assert weather.aqi_label(45) == "Moderada"
    assert weather.aqi_label(90) == "Muito ruim"


def test_weather_description():
    assert weather.weather_description(0) == "Céu limpo"
    assert weather.weather_description(999) == "Tempo atual"
