from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any


DEFAULT_CONFIG: dict[str, Any] = {
    "dashboard": {
        "title": "Ink Dashboard",
    },
    "auto_update": {
        "enabled": False,
        "interval_seconds": 900,
        "refresh_mode": "full",
        "rotate_plugins": False,
        "update_on_start": False,
    },
    "display": {
        "width": 800,
        "height": 480,
        "orientation": "landscape",
        "partial_refresh_limit": 8,
        "driver": "epd7in5_V2",
    },
    "plugins": {
        "home_climate": {
            "enabled": False,
            "city": "Sao Paulo",
            "country": "BR",
            "api_key": "",
            "units": "metric",
            "lang": "pt_br",
            "home_assistant": {
                "base_url": "",
                "token": "",
                "timeout_seconds": 8,
            },
            "rooms": [
                {
                    "name": "Sala",
                    "temperature_entity": "sensor.sala_temperature",
                    "humidity_entity": "sensor.sala_humidity",
                },
                {
                    "name": "Quarto",
                    "temperature_entity": "sensor.quarto_temperature",
                    "humidity_entity": "sensor.quarto_humidity",
                },
                {
                    "name": "Cozinha",
                    "temperature_entity": "sensor.cozinha_temperature",
                    "humidity_entity": "sensor.cozinha_humidity",
                },
            ],
        },
        "openweathermap": {
            "enabled": True,
            "city": "São Paulo",
            "country": "BR",
            "api_key": "",
            "units": "metric",
            "lang": "pt_br",
        },
        "weather": {
            "enabled": False,
            "city": "São Paulo",
            "country": "Brazil",
            "units": "metric",
        },
    },
}


def config_path() -> Path:
    return Path(__file__).resolve().parent.parent / "data" / "config.json"


def load_config(path: Path | None = None) -> dict[str, Any]:
    path = path or config_path()
    config = deepcopy(DEFAULT_CONFIG)
    if not path.exists():
        save_config(config, path)
        return config

    with path.open("r", encoding="utf-8") as handle:
        loaded = json.load(handle)
    return deep_merge(config, loaded)


def save_config(config: dict[str, Any], path: Path | None = None) -> None:
    path = path or config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            deep_merge(base[key], value)
        else:
            base[key] = value
    return base
