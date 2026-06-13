from __future__ import annotations

from inky_dashboard.config import DEFAULT_CONFIG, load_config, save_config


def test_config_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    config = load_config(path)
    config["plugins"]["weather"]["city"] = "Curitiba"
    save_config(config, path)

    loaded = load_config(path)

    assert loaded["plugins"]["weather"]["city"] == "Curitiba"
    assert loaded["display"]["width"] == DEFAULT_CONFIG["display"]["width"]
