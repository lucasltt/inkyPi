from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from inky_dashboard.plugins import Plugin
from inky_dashboard.rendering import render_dashboard


@dataclass
class FakeModule:
    def render(self, draw: Any, bounds: tuple[int, int, int, int], config: dict[str, Any]) -> dict[str, Any]:
        draw.text((bounds[0], bounds[1]), config["city"], fill=0)
        return {"status": "ok"}


def test_render_dashboard_outputs_one_bit_800_by_480():
    config = {
        "display": {"width": 800, "height": 480},
        "plugins": {"weather": {"enabled": True, "city": "São Paulo"}},
    }
    plugin = Plugin("weather", "Weather", "", FakeModule(), {"city": "São Paulo"})

    image, metadata = render_dashboard(config, [plugin])

    assert image.size == (800, 480)
    assert image.mode == "1"
    assert metadata["plugins"][0]["status"] == "ok"


def test_render_dashboard_can_select_runtime_plugin():
    config = {
        "display": {"width": 800, "height": 480},
        "plugins": {
            "weather": {"enabled": True, "city": "São Paulo"},
            "other": {"enabled": True, "city": "Curitiba"},
        },
        "_runtime": {"plugin_id": "other"},
    }
    weather = Plugin("weather", "Weather", "", FakeModule(), {"city": "São Paulo"})
    other = Plugin("other", "Other", "", FakeModule(), {"city": "Curitiba"})

    _, metadata = render_dashboard(config, [weather, other])

    assert metadata["plugins"][0]["plugin_id"] == "other"
