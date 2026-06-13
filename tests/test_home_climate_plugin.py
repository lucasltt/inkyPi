from __future__ import annotations

import importlib.util
from pathlib import Path

from PIL import Image, ImageDraw


PLUGIN_PATH = Path(__file__).resolve().parent.parent / "plugins" / "home_climate" / "plugin.py"
SPEC = importlib.util.spec_from_file_location("home_climate_plugin_test", PLUGIN_PATH)
home_climate = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(home_climate)


def test_fetch_rooms_without_home_assistant_config_returns_config_status():
    rooms = home_climate.fetch_rooms(
        {
            "home_assistant": {"base_url": "", "token": ""},
            "rooms": [{"name": "Sala", "temperature_entity": "sensor.temp", "humidity_entity": "sensor.hum"}],
        }
    )

    assert rooms == [{"name": "Sala", "temperature": None, "humidity": None, "status": "config"}]


def test_fetch_rooms_allows_temperature_only_and_bad_humidity(monkeypatch):
    def fake_state(base_url, headers, entity_id, timeout):
        if entity_id in {"sensor.temp_only", "sensor.temp"}:
            return 23.4
        if entity_id == "sensor.bad_humidity":
            raise RuntimeError("not found")
        return None

    monkeypatch.setattr(home_climate, "_ha_state", fake_state)

    rooms = home_climate.fetch_rooms(
        {
            "home_assistant": {"base_url": "http://ha.local", "token": "token"},
            "rooms": [
                {"name": "Escritorio", "temperature_entity": "sensor.temp_only"},
                {"name": "Varanda", "temperature_entity": "sensor.temp", "humidity_entity": "sensor.bad_humidity"},
            ],
        }
    )

    assert rooms[0]["status"] == "ok"
    assert rooms[0]["temperature"] == 23.4
    assert rooms[0]["humidity"] is None
    assert rooms[1]["status"] == "ok"
    assert rooms[1]["temperature"] == 23.4
    assert rooms[1]["humidity"] is None


def test_render_home_climate_with_stubbed_data(monkeypatch):
    monkeypatch.setattr(
        home_climate,
        "fetch_weather",
        lambda config: {
            "place": "SAO PAULO",
            "description": "Ceu limpo",
            "condition_id": 800,
            "updated_at": "13/06 10:00",
            "temp": 21.5,
            "feels_like": 21.0,
            "temp_min": 18.0,
            "temp_max": 24.0,
            "pressure": 1018,
            "humidity": 55,
            "precipitation": 0.4,
            "sunrise": "06:44",
            "sunset": "17:28",
            "aqi": 2,
            "pm25": 7,
            "uv_index": None,
        },
    )
    monkeypatch.setattr(
        home_climate,
        "fetch_rooms",
        lambda config: [
            {"name": "Sala", "temperature": 22.1, "humidity": 51, "status": "ok"},
            {"name": "Quarto", "temperature": 20.9, "humidity": None, "status": "ok"},
        ],
    )
    image = Image.new("1", (800, 480), 255)
    draw = ImageDraw.Draw(image)

    result = home_climate.render(draw, (0, 0, 799, 479), {})

    assert result["status"] == "ok"
    assert result["rooms"] == 2
