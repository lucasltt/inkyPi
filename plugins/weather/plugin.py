from __future__ import annotations

from datetime import datetime
from typing import Any

import requests
from PIL import ImageDraw, ImageFont


def _font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    from inky_dashboard.rendering import load_font

    return load_font(size, bold)


def _text(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, size: int, bold: bool = False) -> None:
    draw.text(xy, text, font=_font(size, bold), fill=0)


def _fit_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    max_width: int,
    size: int,
    bold: bool = False,
    min_size: int = 10,
) -> None:
    from inky_dashboard.rendering import draw_fit_text

    draw_fit_text(draw, xy, text, max_width, size, bold=bold, min_size=min_size)


def _metric(draw: ImageDraw.ImageDraw, x: int, y: int, width: int, label: str, value: str, icon: str) -> None:
    draw.rounded_rectangle((x, y, x + width, y + 70), radius=6, outline=0, width=2)
    _draw_icon(draw, icon, x + 12, y + 16)
    _fit_text(draw, (x + 58, y + 9), value, width - 66, 24, True, 16)
    _fit_text(draw, (x + 58, y + 43), label, width - 66, 13, False, 10)


def _draw_icon(draw: ImageDraw.ImageDraw, icon: str, x: int, y: int) -> None:
    if icon == "thermo":
        draw.line((x + 12, y, x + 12, y + 24), fill=0, width=4)
        draw.ellipse((x + 4, y + 20, x + 20, y + 36), outline=0, width=3)
    elif icon == "rain":
        draw.arc((x, y + 2, x + 30, y + 24), 180, 360, fill=0, width=3)
        for dx in (4, 14, 24):
            draw.line((x + dx, y + 27, x + dx - 5, y + 37), fill=0, width=2)
    elif icon == "wind":
        for dy, end in ((5, 34), (17, 28), (29, 38)):
            draw.line((x, y + dy, x + end, y + dy), fill=0, width=3)
            draw.arc((x + end - 12, y + dy - 10, x + end + 8, y + dy + 10), 270, 90, fill=0, width=2)
    elif icon == "eye":
        draw.ellipse((x, y + 8, x + 34, y + 28), outline=0, width=3)
        draw.ellipse((x + 13, y + 14, x + 21, y + 22), fill=0)
    elif icon == "drop":
        draw.polygon((x + 16, y, x + 30, y + 20, x + 18, y + 38, x + 4, y + 20), outline=0)
        draw.line((x + 16, y, x + 30, y + 20, x + 18, y + 38, x + 4, y + 20, x + 16, y), fill=0, width=3)
    elif icon == "gauge":
        draw.arc((x, y + 4, x + 36, y + 40), 180, 360, fill=0, width=3)
        draw.line((x + 18, y + 24, x + 30, y + 12), fill=0, width=3)
    else:
        draw.rectangle((x + 3, y + 3, x + 33, y + 33), outline=0, width=3)


def _weather_icon(draw: ImageDraw.ImageDraw, code: int | None, x: int, y: int) -> None:
    if code in {0, 1}:
        draw.ellipse((x + 18, y + 18, x + 82, y + 82), outline=0, width=5)
        for x1, y1, x2, y2 in (
            (x + 50, y, x + 50, y + 12),
            (x + 50, y + 88, x + 50, y + 102),
            (x, y + 50, x + 12, y + 50),
            (x + 88, y + 50, x + 102, y + 50),
            (x + 13, y + 13, x + 23, y + 23),
            (x + 78, y + 78, x + 90, y + 90),
            (x + 78, y + 22, x + 90, y + 10),
            (x + 12, y + 90, x + 23, y + 78),
        ):
            draw.line((x1, y1, x2, y2), fill=0, width=4)
    elif code in {2, 3, 45, 48}:
        draw.arc((x + 4, y + 24, x + 70, y + 84), 180, 360, fill=0, width=5)
        draw.arc((x + 38, y + 10, x + 104, y + 76), 180, 360, fill=0, width=5)
        draw.line((x + 12, y + 84, x + 92, y + 84), fill=0, width=5)
    elif code and code >= 51:
        _weather_icon(draw, 3, x, y)
        for dx in (18, 42, 66):
            draw.line((x + dx, y + 94, x + dx - 8, y + 116), fill=0, width=4)
    else:
        draw.rectangle((x + 18, y + 18, x + 86, y + 86), outline=0, width=5)


def render(draw: ImageDraw.ImageDraw, bounds: tuple[int, int, int, int], config: dict[str, Any]) -> dict[str, Any]:
    x0, y0, x1, y1 = bounds
    city = str(config.get("city", "São Paulo"))
    data = fetch_weather(city)

    hero_bottom = y0 + 112
    _weather_icon(draw, data["weather_code"], x0 + 4, y0 + 2)
    _fit_text(draw, (x0 + 124, y0 + 4), data["place"], 430, 34, True, 19)
    _fit_text(draw, (x0 + 126, y0 + 47), data["description"], 360, 22, False, 16)
    _fit_text(draw, (x0 + 126, y0 + 76), f'Agora: {data["updated_at"]}', 260, 16, False, 12)
    draw.line((x0 + 118, hero_bottom, x1, hero_bottom), fill=0, width=2)

    _fit_text(draw, (x1 - 218, y0 - 4), f'{data["temperature"]:.0f}°C', 210, 80, True, 58)
    _fit_text(draw, (x1 - 214, y0 + 80), f'Sensação {data["feels_like"]:.0f}°C', 205, 20, False, 14)

    start_y = y0 + 130
    card_width = 184
    gap_x = 193
    gap_y = 82
    metrics = [
        ("Chuva", f'{data["precipitation"]:.1f} mm', "rain"),
        ("Vento", f'{data["wind_speed"]:.0f} km/h', "wind"),
        ("Visibilidade", f'{data["visibility_km"]:.1f} km', "eye"),
        ("Pressão", f'{data["pressure"]:.0f} hPa', "gauge"),
        ("Umidade", f'{data["humidity"]:.0f}%', "drop"),
        ("Qualidade ar", data["aqi_label"], "gauge"),
        ("PM2.5", f'{data["pm25"]:.0f} µg/m³' if data["pm25"] is not None else "N/D", "drop"),
        ("PM10", f'{data["pm10"]:.0f} µg/m³' if data["pm10"] is not None else "N/D", "drop"),
    ]
    for index, (label, value, icon) in enumerate(metrics):
        col = index % 4
        row = index // 4
        _metric(draw, x0 + col * gap_x, start_y + row * gap_y, card_width, label, value, icon)

    footer_y = y1 - 56
    draw.rounded_rectangle((x0, footer_y, x1, y1), radius=6, outline=0, width=2)
    footer_items = [
        ("Fonte", "Open-Meteo"),
        ("Coord.", f'{data["latitude"]:.2f}, {data["longitude"]:.2f}'),
        ("Vento", data["wind_direction"]),
        ("AQI", f'{data["aqi"]:.0f}' if data["aqi"] is not None else "N/D"),
    ]
    footer_width = (x1 - x0) // 4
    for index, (label, value) in enumerate(footer_items):
        fx = x0 + index * footer_width + 16
        if index:
            draw.line((x0 + index * footer_width, footer_y + 8, x0 + index * footer_width, y1 - 8), fill=0, width=1)
        _text(draw, (fx, footer_y + 8), label, 12)
        _fit_text(draw, (fx, footer_y + 27), value, footer_width - 28, 20, True, 12)

    return {"status": "ok", "place": data["place"], "updated_at": data["updated_at"]}


def fetch_weather(city: str) -> dict[str, Any]:
    geocode = requests.get(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": city, "count": 1, "language": "pt", "format": "json"},
        timeout=12,
    )
    geocode.raise_for_status()
    results = geocode.json().get("results") or []
    if not results:
        raise RuntimeError(f"Cidade não encontrada: {city}")

    place = results[0]
    latitude = place["latitude"]
    longitude = place["longitude"]
    timezone = place.get("timezone", "auto")

    forecast = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": latitude,
            "longitude": longitude,
            "timezone": timezone,
            "current": ",".join(
                [
                    "temperature_2m",
                    "relative_humidity_2m",
                    "apparent_temperature",
                    "precipitation",
                    "weather_code",
                    "surface_pressure",
                    "wind_speed_10m",
                    "wind_direction_10m",
                    "visibility",
                ]
            ),
        },
        timeout=12,
    )
    forecast.raise_for_status()
    current = forecast.json()["current"]

    air = requests.get(
        "https://air-quality-api.open-meteo.com/v1/air-quality",
        params={
            "latitude": latitude,
            "longitude": longitude,
            "timezone": timezone,
            "current": "european_aqi,pm10,pm2_5",
        },
        timeout=12,
    )
    air.raise_for_status()
    air_current = air.json().get("current", {})

    name = place.get("name", city)
    admin = place.get("admin1")
    country = place.get("country")
    parts = [part for part in (name, admin, country) if part]

    return {
        "place": " / ".join(parts[:3]),
        "description": weather_description(current.get("weather_code")),
        "weather_code": current.get("weather_code"),
        "latitude": latitude,
        "longitude": longitude,
        "temperature": float(current.get("temperature_2m", 0)),
        "feels_like": float(current.get("apparent_temperature", 0)),
        "precipitation": float(current.get("precipitation", 0)),
        "wind_speed": float(current.get("wind_speed_10m", 0)),
        "wind_direction": wind_direction(current.get("wind_direction_10m")),
        "visibility_km": float(current.get("visibility", 0)) / 1000,
        "pressure": float(current.get("surface_pressure", 0)),
        "humidity": float(current.get("relative_humidity_2m", 0)),
        "aqi": air_current.get("european_aqi"),
        "aqi_label": aqi_label(air_current.get("european_aqi")),
        "pm25": air_current.get("pm2_5"),
        "pm10": air_current.get("pm10"),
        "updated_at": datetime.now().strftime("%d/%m %H:%M"),
    }


def aqi_label(value: float | int | None) -> str:
    if value is None:
        return "N/D"
    value = float(value)
    if value <= 20:
        return "Boa"
    if value <= 40:
        return "Ok"
    if value <= 60:
        return "Moderada"
    if value <= 80:
        return "Ruim"
    return "Muito ruim"


def weather_description(code: int | None) -> str:
    descriptions = {
        0: "Céu limpo",
        1: "Principalmente limpo",
        2: "Parcialmente nublado",
        3: "Nublado",
        45: "Nevoeiro",
        48: "Nevoeiro com geada",
        51: "Garoa fraca",
        53: "Garoa moderada",
        55: "Garoa forte",
        61: "Chuva fraca",
        63: "Chuva moderada",
        65: "Chuva forte",
        80: "Pancadas fracas",
        81: "Pancadas moderadas",
        82: "Pancadas fortes",
        95: "Trovoadas",
    }
    return descriptions.get(code, "Tempo atual")


def wind_direction(degrees: float | int | None) -> str:
    if degrees is None:
        return "N/D"
    labels = ["N", "NE", "L", "SE", "S", "SO", "O", "NO"]
    index = round((float(degrees) % 360) / 45) % 8
    return f"{labels[index]} {float(degrees):.0f}°"
