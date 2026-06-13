from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

import requests
from PIL import ImageDraw


API_BASE = "https://api.openweathermap.org/data/2.5"


def render(draw: ImageDraw.ImageDraw, bounds: tuple[int, int, int, int], config: dict[str, Any]) -> dict[str, Any]:
    data = fetch_weather(config)
    x0, y0, x1, y1 = bounds

    _frame(draw, x0, y0, x1, y1)
    _top_bar(draw, x0, y0, x1, data)
    _wind_panel(draw, x0, y0 + 25, x0 + 220, y0 + 260, data)
    _sun_panel(draw, x0, y0 + 260, x0 + 220, y0 + 355, data)
    _condition_panel(draw, x0 + 220, y0 + 25, x0 + 400, y0 + 260, data)
    _stats_panel(draw, x0 + 400, y0 + 25, x1, y0 + 260, data)
    _forecast_strip(draw, x0 + 220, y0 + 260, x1, y0 + 355, data)
    _chart_panel(draw, x0, y0 + 355, x1, y1, data)

    return {"status": "ok", "place": data["place"], "updated_at": data["updated"]}


def fetch_weather(config: dict[str, Any]) -> dict[str, Any]:
    city = str(config.get("city") or "São Paulo").strip()
    country = str(config.get("country") or "BR").strip()
    api_key = str(config.get("api_key") or "").strip()
    units = str(config.get("units") or "metric")
    lang = str(config.get("lang") or "pt_br")
    if not api_key:
        raise RuntimeError("OpenWeatherMap API key ausente")

    query = f"{city},{country}" if country else city
    current = _get("/weather", {"q": query, "appid": api_key, "units": units, "lang": lang})
    lat = current["coord"]["lat"]
    lon = current["coord"]["lon"]
    forecast = _get("/forecast", {"lat": lat, "lon": lon, "appid": api_key, "units": units, "lang": lang})
    air = _get("/air_pollution", {"lat": lat, "lon": lon, "appid": api_key})

    timezone_offset = int(current.get("timezone", 0))
    forecast_items = forecast.get("list", [])[:24]
    current_weather = (current.get("weather") or [{}])[0]
    next_pressure = forecast_items[0].get("main", {}).get("pressure") if forecast_items else None
    current_pressure = current.get("main", {}).get("pressure")
    air_item = (air.get("list") or [{}])[0]

    return {
        "place": str(current.get("name", city)).upper(),
        "updated": _local_time(current.get("dt"), timezone_offset).strftime("%H:%M:%S"),
        "date": _local_time(current.get("dt"), timezone_offset).strftime("%a %d-%b-%Y"),
        "temp": current["main"].get("temp", 0),
        "feels": current["main"].get("feels_like", 0),
        "temp_min": current["main"].get("temp_min", 0),
        "temp_max": current["main"].get("temp_max", 0),
        "humidity": current["main"].get("humidity", 0),
        "pressure": current_pressure or 0,
        "pressure_trend": _pressure_trend(current_pressure, next_pressure),
        "visibility": current.get("visibility", 0),
        "clouds": current.get("clouds", {}).get("all", 0),
        "description": str(current_weather.get("description") or "Tempo atual").capitalize(),
        "condition_id": current_weather.get("id", 800),
        "wind_speed": current.get("wind", {}).get("speed", 0),
        "wind_deg": current.get("wind", {}).get("deg", 0),
        "wind_dir": wind_direction(current.get("wind", {}).get("deg", 0)),
        "rain_now": _rain_mm(current),
        "sunrise": _local_time(current.get("sys", {}).get("sunrise"), timezone_offset).strftime("%H:%M"),
        "sunset": _local_time(current.get("sys", {}).get("sunset"), timezone_offset).strftime("%H:%M"),
        "aqi": air_item.get("main", {}).get("aqi"),
        "pm25": air_item.get("components", {}).get("pm2_5"),
        "forecast": [_forecast_item(item, timezone_offset) for item in forecast_items],
    }


def _get(path: str, params: dict[str, Any]) -> dict[str, Any]:
    response = requests.get(f"{API_BASE}{path}", params=params, timeout=15)
    response.raise_for_status()
    payload = response.json()
    if str(payload.get("cod", "200")) != "200":
        raise RuntimeError(payload.get("message", "OpenWeatherMap error"))
    return payload


def _forecast_item(item: dict[str, Any], timezone_offset: int) -> dict[str, Any]:
    main = item.get("main", {})
    weather = (item.get("weather") or [{}])[0]
    return {
        "time": _local_time(item.get("dt"), timezone_offset).strftime("%H:%M"),
        "temp": main.get("temp", 0),
        "temp_min": main.get("temp_min", main.get("temp", 0)),
        "temp_max": main.get("temp_max", main.get("temp", 0)),
        "humidity": main.get("humidity", 0),
        "pressure": main.get("pressure", 0),
        "rain": _rain_mm(item),
        "pop": item.get("pop", 0),
        "condition_id": weather.get("id", 800),
    }


def _local_time(timestamp: int | None, offset: int) -> datetime:
    if timestamp is None:
        return datetime.now()
    return datetime.fromtimestamp(int(timestamp) + offset, timezone.utc).replace(tzinfo=None)


def _rain_mm(item: dict[str, Any]) -> float:
    rain = item.get("rain") or {}
    return float(rain.get("1h", rain.get("3h", 0)) or 0)


def _pressure_trend(current: float | None, future: float | None) -> str:
    if current is None or future is None:
        return "Stable"
    delta = float(future) - float(current)
    if delta > 0.7:
        return "Rising"
    if delta < -0.7:
        return "Falling"
    return "Stable"


def _top_bar(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, data: dict[str, Any]) -> None:
    draw.rectangle((x0, y0, x1, y0 + 25), outline=0, width=2)
    _text(draw, (x0 + 8, y0 + 4), "[OWM v0.1]", 16, True)
    _fit(draw, (x0 + 300, y0 + 2), data["place"], 250, 21, True)
    _text(draw, (x1 - 138, y0 + 4), data["updated"], 16, True)


def _wind_panel(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, data: dict[str, Any]) -> None:
    _frame(draw, x0, y0, x1, y1)
    _header(draw, x0, y0, x1, "Wind Speed/Direction")
    cx, cy = x0 + 110, y0 + 130
    radius = 78
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), outline=0, width=3)
    draw.ellipse((cx - 48, cy - 48, cx + 48, cy + 48), outline=0, width=2)
    for label, angle in [("N", 270), ("E", 0), ("S", 90), ("W", 180), ("NE", 315), ("SE", 45), ("SW", 135), ("NW", 225)]:
        rx = cx + int(math.cos(math.radians(angle)) * (radius + 18))
        ry = cy + int(math.sin(math.radians(angle)) * (radius + 18))
        _center(draw, (rx, ry), label, 13, True)
    for tick in range(0, 360, 15):
        outer = radius
        inner = radius - (13 if tick % 45 == 0 else 7)
        a = math.radians(tick - 90)
        draw.line(
            (
                cx + math.cos(a) * inner,
                cy + math.sin(a) * inner,
                cx + math.cos(a) * outer,
                cy + math.sin(a) * outer,
            ),
            fill=0,
            width=2,
        )
    _center(draw, (cx, cy - 28), data["wind_dir"], 16, True)
    _center(draw, (cx, cy + 10), f'{data["wind_speed"]:.1f}', 36, True)
    _center(draw, (cx, cy + 42), "m/s", 15, True)
    _center(draw, (cx, cy + 65), f'{data["wind_deg"]:.0f} deg', 13, True)
    _wind_pointer(draw, cx, cy, radius - 10, data["wind_deg"])


def _sun_panel(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, data: dict[str, Any]) -> None:
    _frame(draw, x0, y0, x1, y1)
    _text(draw, (x0 + 8, y0 + 12), f'{data["sunrise"]} Sunrise', 18, True)
    _text(draw, (x0 + 8, y0 + 40), f'{data["sunset"]} Sunset', 18, True)
    _moon(draw, x1 - 60, y0 + 18, 36)


def _condition_panel(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, data: dict[str, Any]) -> None:
    _frame(draw, x0, y0, x1, y1)
    _header(draw, x0, y0, x1, "Conditions")
    _eye(draw, x0 + 16, y0 + 41)
    _text(draw, (x0 + 42, y0 + 36), f'{data["visibility"] / 1000:.1f}km', 15, True)
    _cloud_small(draw, x0 + 104, y0 + 38)
    _text(draw, (x0 + 134, y0 + 36), f'{data["clouds"]:.0f}%', 15, True)
    _weather_icon(draw, data["condition_id"], x0 + 34, y0 + 74, 118)
    _center(draw, ((x0 + x1) // 2, y1 - 24), f'{data["humidity"]:.0f}% RH', 24, True)


def _stats_panel(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, data: dict[str, Any]) -> None:
    _frame(draw, x0, y0, x1, y1)
    col = (x1 - x0) // 3
    for idx, title in enumerate(["Temperature", "Pressure", "Prec."]):
        sx = x0 + idx * col
        draw.rectangle((sx, y0, sx + col, y0 + 94), outline=0, width=2)
        _header(draw, sx, y0, sx + col, title)
    _fit(draw, (x0 + 8, y0 + 41), f'{data["temp"]:.1f}C', col - 16, 35, True)
    _center(draw, (x0 + col // 2, y0 + 80), f'{data["temp_max"]:.0f} | {data["temp_min"]:.0f}', 18, True)
    _fit(draw, (x0 + col + 8, y0 + 39), f'{data["pressure"]:.0f}', col - 16, 39, True)
    _center(draw, (x0 + col + col // 2, y0 + 82), data["pressure_trend"], 14, True)
    _fit(draw, (x0 + col * 2 + 8, y0 + 50), f'{data["rain_now"]:.2f}mm', col - 52, 27, True)
    _drops(draw, x0 + col * 3 - 42, y0 + 58)
    draw.rectangle((x0, y0 + 94, x1, y0 + 154), outline=0, width=2)
    _fit(draw, (x0 + 12, y0 + 108), data["description"], x1 - x0 - 24, 30, True)
    draw.rectangle((x0, y0 + 154, x1, y1), outline=0, width=2)
    air_x = x1 - 136
    draw.line((air_x - 10, y0 + 162, air_x - 10, y1 - 8), fill=0, width=1)
    _fit(draw, (x0 + 20, y0 + 170), data["date"], air_x - x0 - 44, 27, True)
    _fit(draw, (x0 + 20, y0 + 210), f'Updated: {data["updated"]}', air_x - x0 - 44, 21, True)
    _small_status(draw, air_x, y0 + 162, data)


def _forecast_strip(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, data: dict[str, Any]) -> None:
    items = data["forecast"][:8]
    cell = (x1 - x0) // 8
    for idx, item in enumerate(items):
        sx = x0 + idx * cell
        _frame(draw, sx, y0, sx + cell, y1)
        _center(draw, (sx + cell // 2, y0 + 16), item["time"], 15, True)
        _weather_icon(draw, item["condition_id"], sx + 17, y0 + 30, 42)
        if item["rain"] > 0 or item["pop"] > 0.35:
            for rx in range(25, 62, 12):
                draw.line((sx + rx, y0 + 72, sx + rx - 4, y0 + 84), fill=0, width=2)
        _center(draw, (sx + cell // 2, y1 - 14), f'{item["temp_max"]:.0f}/{item["temp_min"]:.0f}', 13, True)


def _chart_panel(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, data: dict[str, Any]) -> None:
    charts = [
        ("Pressure (hPa)", [p["pressure"] for p in data["forecast"]]),
        ("Temperature (C)", [p["temp"] for p in data["forecast"]]),
        ("Humidity (%)", [p["humidity"] for p in data["forecast"]]),
        ("Rainfall (mm)", [p["rain"] for p in data["forecast"]]),
    ]
    width = (x1 - x0 - 48) // 4
    for idx, (title, values) in enumerate(charts):
        sx = x0 + 16 + idx * (width + 8)
        _mini_chart(draw, sx, y0 + 4, sx + width, y1 - 6, title, values)


def _mini_chart(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, title: str, values: list[float]) -> None:
    _center(draw, ((x0 + x1) // 2, y0 + 10), title, 13, True)
    top = y0 + 24
    chart_bottom = y1 - 19
    draw.rectangle((x0, top, x1, chart_bottom), outline=0, width=2)
    for step in range(1, 4):
        gy = top + (chart_bottom - top) * step // 4
        draw.line((x0 + 4, gy, x1 - 4, gy), fill=0, width=1)
    for idx, label in enumerate(("0d", "1d", "2d")):
        tx = x0 + 8 + int((x1 - x0 - 16) * idx / 2)
        draw.line((tx, chart_bottom, tx, chart_bottom + 5), fill=0, width=1)
        _center(draw, (tx, y1 - 6), label, 10, True)
    if not values:
        return
    lo = min(values)
    hi = max(values)
    span = hi - lo or 1
    points = []
    for idx, value in enumerate(values):
        px = x0 + 6 + int((x1 - x0 - 12) * idx / max(len(values) - 1, 1))
        py = chart_bottom - 4 - int((chart_bottom - top - 10) * (value - lo) / span)
        points.append((px, py))
    if "Rainfall" in title:
        max_value = max(values) or 1
        for (px, _), value in zip(points, values):
            bar_h = int((chart_bottom - top - 8) * value / max_value)
            draw.rectangle((px - 3, chart_bottom - 4 - bar_h, px + 3, chart_bottom - 4), fill=0)
    else:
        draw.line(points, fill=0, width=2)


def _weather_icon(draw: ImageDraw.ImageDraw, code: int | None, x: int, y: int, size: int) -> None:
    code = int(code or 800)
    if code == 800:
        draw.ellipse((x + size * 0.25, y + size * 0.25, x + size * 0.75, y + size * 0.75), outline=0, width=max(2, size // 18))
        for angle in range(0, 360, 45):
            a = math.radians(angle)
            cx = x + size / 2
            cy = y + size / 2
            draw.line((cx + math.cos(a) * size * 0.34, cy + math.sin(a) * size * 0.34, cx + math.cos(a) * size * 0.48, cy + math.sin(a) * size * 0.48), fill=0, width=max(1, size // 20))
    elif code < 600:
        _cloud(draw, x, y + size // 8, size)
        for dx in (size * 0.25, size * 0.45, size * 0.65):
            draw.line((x + dx, y + size * 0.72, x + dx - size * 0.06, y + size * 0.9), fill=0, width=max(1, size // 18))
    elif code < 800:
        _cloud(draw, x, y + size // 8, size)
    else:
        draw.ellipse((x + size * 0.08, y + size * 0.08, x + size * 0.38, y + size * 0.38), outline=0, width=max(2, size // 18))
        _cloud(draw, x + size // 5, y + size // 4, int(size * 0.78))


def _cloud(draw: ImageDraw.ImageDraw, x: int, y: int, size: int) -> None:
    width = max(2, size // 18)
    draw.arc((x + size * 0.05, y + size * 0.34, x + size * 0.45, y + size * 0.78), 180, 360, fill=0, width=width)
    draw.arc((x + size * 0.30, y + size * 0.14, x + size * 0.75, y + size * 0.70), 180, 360, fill=0, width=width)
    draw.arc((x + size * 0.58, y + size * 0.28, x + size * 0.95, y + size * 0.78), 180, 360, fill=0, width=width)
    draw.line((x + size * 0.12, y + size * 0.78, x + size * 0.88, y + size * 0.78), fill=0, width=width)


def _small_status(draw: ImageDraw.ImageDraw, x: int, y: int, data: dict[str, Any]) -> None:
    width = 120
    height = 74
    draw.rectangle((x, y, x + width, y + height), outline=0, width=2)
    draw.rectangle((x, y, x + width, y + 22), outline=0, width=1)
    _center(draw, (x + width // 2, y + 11), "Air Quality", 11, True)
    _fit(draw, (x + 10, y + 30), f'AQI {data["aqi"] or "N/D"}', width - 20, 15, True)
    _fit(draw, (x + 10, y + 52), f'PM2.5 {data["pm25"]:.0f}' if data["pm25"] is not None else "PM2.5 N/D", width - 20, 12, True)


def _eye(draw: ImageDraw.ImageDraw, x: int, y: int) -> None:
    draw.ellipse((x, y + 5, x + 22, y + 17), outline=0, width=2)
    draw.ellipse((x + 8, y + 9, x + 14, y + 15), fill=0)


def _cloud_small(draw: ImageDraw.ImageDraw, x: int, y: int) -> None:
    _cloud(draw, x, y, 28)


def _drops(draw: ImageDraw.ImageDraw, x: int, y: int) -> None:
    for dx in (0, 18):
        draw.polygon((x + dx + 7, y, x + dx + 14, y + 13, x + dx + 8, y + 26, x + dx + 2, y + 13), fill=0)


def _wind_pointer(draw: ImageDraw.ImageDraw, cx: int, cy: int, radius: int, degrees: float) -> None:
    angle = math.radians(float(degrees) - 90)
    tip = (cx + math.cos(angle) * radius, cy + math.sin(angle) * radius)
    left = (cx + math.cos(angle + 2.75) * 16, cy + math.sin(angle + 2.75) * 16)
    right = (cx + math.cos(angle - 2.75) * 16, cy + math.sin(angle - 2.75) * 16)
    draw.polygon((tip, left, right), fill=0)


def _moon(draw: ImageDraw.ImageDraw, x: int, y: int, size: int) -> None:
    draw.ellipse((x, y, x + size, y + size), outline=0, width=2)
    draw.pieslice((x, y, x + size, y + size), 90, 270, fill=0)


def _header(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, text: str) -> None:
    draw.rectangle((x0, y0, x1, y0 + 27), outline=0, width=2)
    _center(draw, ((x0 + x1) // 2, y0 + 14), text, 15, True)


def _frame(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int) -> None:
    draw.rectangle((x0, y0, x1, y1), outline=0, width=2)


def _text(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, size: int, bold: bool = False) -> None:
    draw.text(xy, text, font=_font(size, bold), fill=0)


def _fit(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, max_width: int, size: int, bold: bool = False) -> None:
    from inky_dashboard.rendering import draw_fit_text

    draw_fit_text(draw, xy, text, max_width, size, bold=bold, min_size=9)


def _center(draw: ImageDraw.ImageDraw, center: tuple[int, int], text: str, size: int, bold: bool = False) -> None:
    font = _font(size, bold)
    box = draw.textbbox((0, 0), text, font=font)
    draw.text((center[0] - (box[2] - box[0]) // 2, center[1] - (box[3] - box[1]) // 2), text, font=font, fill=0)


def _font(size: int, bold: bool = False):
    from inky_dashboard.rendering import load_font

    return load_font(size, bold)


def wind_direction(degrees: float | int | None) -> str:
    if degrees is None:
        return "N/D"
    labels = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSO", "SO", "OSO", "O", "ONO", "NO", "NNO"]
    index = round((float(degrees) % 360) / 22.5) % 16
    return labels[index]
