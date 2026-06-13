from __future__ import annotations

import importlib.util
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol


class PluginModule(Protocol):
    def render(self, draw: Any, bounds: tuple[int, int, int, int], config: dict[str, Any]) -> dict[str, Any]:
        ...


@dataclass(frozen=True)
class Plugin:
    plugin_id: str
    name: str
    description: str
    module: PluginModule
    default_config: dict[str, Any]


def plugin_root() -> Path:
    return Path(__file__).resolve().parent.parent / "plugins"


def discover_plugins(root: Path | None = None) -> list[Plugin]:
    root = root or plugin_root()
    if not root.exists():
        return []

    plugins: list[Plugin] = []
    for manifest_path in sorted(root.glob("*/plugin.json")):
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        module_path = manifest_path.parent / manifest.get("entrypoint", "plugin.py")
        spec = importlib.util.spec_from_file_location(f"inky_plugin_{manifest['id']}", module_path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Cannot load plugin module: {module_path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        plugins.append(
            Plugin(
                plugin_id=manifest["id"],
                name=manifest.get("name", manifest["id"]),
                description=manifest.get("description", ""),
                module=module,
                default_config=manifest.get("default_config", {}),
            )
        )
    return plugins
