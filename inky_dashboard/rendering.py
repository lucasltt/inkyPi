from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from .plugins import Plugin, discover_plugins


WIDTH = 800
HEIGHT = 480


def output_dir() -> Path:
    path = Path(__file__).resolve().parent.parent / "data" / "renders"
    path.mkdir(parents=True, exist_ok=True)
    return path


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
    ]
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def draw_fit_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    max_width: int,
    size: int,
    *,
    bold: bool = False,
    min_size: int = 10,
) -> ImageFont.ImageFont:
    font_size = size
    font = load_font(font_size, bold)
    while font_size > min_size and draw.textbbox(xy, text, font=font)[2] - xy[0] > max_width:
        font_size -= 1
        font = load_font(font_size, bold)
    draw.text(xy, text, font=font, fill=0)
    return font


def render_dashboard(config: dict[str, Any], plugins: list[Plugin] | None = None) -> tuple[Image.Image, dict[str, Any]]:
    display = config.get("display", {})
    width = int(display.get("width", WIDTH))
    height = int(display.get("height", HEIGHT))
    image = Image.new("1", (width, height), 255)
    draw = ImageDraw.Draw(image)

    now = datetime.now()
    title = str(config.get("dashboard", {}).get("title", "Ink Dashboard")).strip() or "Ink Dashboard"
    results: list[dict[str, Any]] = []
    runtime = config.get("_runtime", {})
    selected_plugin_id = runtime.get("plugin_id")
    loaded_plugins = plugins or discover_plugins()
    active_plugins = [
        plugin for plugin in loaded_plugins if config.get("plugins", {}).get(plugin.plugin_id, {}).get("enabled", True)
    ]

    if not active_plugins:
        draw.rectangle((0, 0, width - 1, height - 1), outline=0, width=2)
        draw.rectangle((0, 0, width - 1, 68), outline=0, width=2)
        draw_fit_text(draw, (22, 13), title, width - 310, 34, bold=True, min_size=20)
        draw.text((width - 280, 10), now.strftime("%d/%m/%Y"), font=load_font(25, True), fill=0)
        draw.text((width - 160, 38), now.strftime("%H:%M"), font=load_font(23, True), fill=0)
        draw.text((24, 104), "Nenhum plugin ativo.", font=load_font(28, True), fill=0)
    else:
        plugin = next((item for item in active_plugins if item.plugin_id == selected_plugin_id), active_plugins[0])
        full_canvas = plugin.plugin_id in {"openweathermap", "home_climate"}
        if full_canvas:
            bounds = (0, 0, width - 1, height - 1)
        else:
            draw.rectangle((0, 0, width - 1, height - 1), outline=0, width=2)
            draw.rectangle((0, 0, width - 1, 68), outline=0, width=2)
            draw_fit_text(draw, (22, 13), title, width - 310, 34, bold=True, min_size=20)
            draw.text((width - 280, 10), now.strftime("%d/%m/%Y"), font=load_font(25, True), fill=0)
            draw.text((width - 160, 38), now.strftime("%H:%M"), font=load_font(23, True), fill=0)
            bounds = (20, 82, width - 20, height - 16)
        plugin_config = dict(plugin.default_config)
        plugin_config.update(config.get("plugins", {}).get(plugin.plugin_id, {}))
        result = plugin.module.render(draw, bounds, plugin_config)
        result["plugin_id"] = plugin.plugin_id
        results.append(result)

    metadata = {
        "width": width,
        "height": height,
        "mode": image.mode,
        "plugins": results,
        "rendered_at": datetime.now().isoformat(timespec="seconds"),
    }
    return image, metadata


def save_preview(image: Image.Image) -> Path:
    path = output_dir() / "latest.png"
    image.save(path)
    return path
