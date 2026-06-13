from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

import requests
from PIL import ImageDraw


OWM_BASE = "https://api.openweathermap.org/data/2.5"
OWM_ONE_CALL = "https://api.openweathermap.org/data/3.0/onecall"


def render(draw: ImageDraw.ImageDraw, bounds: tuple[int, int, int, int], config: dict[str, Any]) -> dict[str, Any]:
    weather = fetch_weather(config)
    rooms = fetch_rooms(config)
    x0, y0, x1, y1 = bounds

    _draw_weather(draw, x0, y0, x1, y0 + 238, weather)
    _draw_rooms(draw, x0, y0 + 238, x1, y1, rooms)

    return {
        "status": "ok",
        "place": weather["place"],
        "rooms": len(rooms),
        "updated_at": weather["updated_at"],
        "source_updated_at": weather.get("source_updated_at"),
    }


def fetch_weather(config: dict[str, Any]) -> dict[str, Any]:
    city = str(config.get("city") or "Sao Paulo").strip()
    country = str(config.get("country") or "BR").strip()
    api_key = str(config.get("api_key") or "").strip()
    units = str(config.get("units") or "metric")
    lang = str(config.get("lang") or "pt_br")
    if not api_key:
        raise RuntimeError("OpenWeatherMap API key ausente")

    query = f"{city},{country}" if country else city
    current = _owm_get("/weather", {"q": query, "appid": api_key, "units": units, "lang": lang})
    lat = current["coord"]["lat"]
    lon = current["coord"]["lon"]
    air = _owm_get("/air_pollution", {"lat": lat, "lon": lon, "appid": api_key})
    uv_index = fetch_uv_index(lat, lon, api_key, units, lang)
    timezone_offset = int(current.get("timezone", 0))
    weather = (current.get("weather") or [{}])[0]
    air_item = (air.get("list") or [{}])[0]

    rendered_at = _local_now(timezone_offset)
    source_updated_at = _local_time(current.get("dt"), timezone_offset)

    return {
        "place": str(current.get("name", city)).upper(),
        "description": str(weather.get("description") or "Tempo atual").capitalize(),
        "condition_id": weather.get("id", 800),
        "updated_at": rendered_at.strftime("%d/%m %H:%M:%S"),
        "source_updated_at": source_updated_at.strftime("%d/%m %H:%M"),
        "temp": _number(current.get("main", {}).get("temp")),
        "feels_like": _number(current.get("main", {}).get("feels_like")),
        "temp_min": _number(current.get("main", {}).get("temp_min")),
        "temp_max": _number(current.get("main", {}).get("temp_max")),
        "pressure": _number(current.get("main", {}).get("pressure")),
        "humidity": _number(current.get("main", {}).get("humidity")),
        "precipitation": _precipitation_mm(current),
        "sunrise": _local_time(current.get("sys", {}).get("sunrise"), timezone_offset).strftime("%H:%M"),
        "sunset": _local_time(current.get("sys", {}).get("sunset"), timezone_offset).strftime("%H:%M"),
        "aqi": air_item.get("main", {}).get("aqi"),
        "pm25": air_item.get("components", {}).get("pm2_5"),
        "uv_index": uv_index,
    }


def fetch_uv_index(lat: float, lon: float, api_key: str, units: str, lang: str) -> float | None:
    try:
        payload = requests.get(
            OWM_ONE_CALL,
            params={
                "lat": lat,
                "lon": lon,
                "appid": api_key,
                "units": units,
                "lang": lang,
                "exclude": "minutely,hourly,daily,alerts",
            },
            timeout=8,
        )
        payload.raise_for_status()
        return _number(payload.json().get("current", {}).get("uvi"))
    except Exception:
        return None


def fetch_rooms(config: dict[str, Any]) -> list[dict[str, Any]]:
    rooms = config.get("rooms") or []
    ha = config.get("home_assistant") or {}
    base_url = str(ha.get("base_url") or "").rstrip("/")
    token = str(ha.get("token") or "").strip()
    timeout = int(ha.get("timeout_seconds") or 8)

    if not base_url or not token:
        return [
            {
                "name": str(room.get("name") or "Comodo"),
                "temperature": None,
                "humidity": None,
                "status": "config",
            }
            for room in rooms[:6]
        ]

    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    result = []
    for room in rooms[:6]:
        name = str(room.get("name") or "Comodo")
        temperature_entity = str(room.get("temperature_entity") or "").strip()
        humidity_entity = str(room.get("humidity_entity") or "").strip()
        if not temperature_entity and not humidity_entity:
            result.append({"name": name, "temperature": None, "humidity": None, "status": "config"})
            continue

        errors = []
        temperature = None
        humidity = None
        if temperature_entity:
            try:
                temperature = _ha_state(base_url, headers, temperature_entity, timeout)
            except Exception as exc:
                errors.append(str(exc))
        if humidity_entity:
            try:
                humidity = _ha_state(base_url, headers, humidity_entity, timeout)
            except Exception as exc:
                errors.append(str(exc))

        status = "ok" if temperature is not None or humidity is not None else "error"
        result.append({"name": name, "temperature": temperature, "humidity": humidity, "status": status, "error": "; ".join(errors)})
    return result


def _ha_state(base_url: str, headers: dict[str, str], entity_id: str, timeout: int) -> float | None:
    if not entity_id:
        return None
    response = requests.get(f"{base_url}/api/states/{entity_id}", headers=headers, timeout=timeout)
    response.raise_for_status()
    state = response.json().get("state")
    return _number(state)


def _owm_get(path: str, params: dict[str, Any]) -> dict[str, Any]:
    response = requests.get(f"{OWM_BASE}{path}", params=params, timeout=12)
    response.raise_for_status()
    payload = response.json()
    if str(payload.get("cod", "200")) != "200":
        raise RuntimeError(payload.get("message", "OpenWeatherMap error"))
    return payload


def _draw_weather(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, weather: dict[str, Any]) -> None:
    _text(draw, (x0 + 24, y0 + 16), "CLIMA EXTERNO", 22, True)
    _fit(draw, (x0 + 24, y0 + 48), weather["place"], 285, 34, True)
    _fit(draw, (x0 + 24, y0 + 91), weather["description"], 300, 22, False)
    _text(draw, (x0 + 24, y0 + 123), f'Atualizado {weather["updated_at"]}', 15, False)
    _weather_icon(draw, weather["condition_id"], x0 + 315, y0 + 38, 115)
    _fit(draw, (x1 - 245, y0 + 18), _fmt(weather["temp"], "C", 1), 220, 72, True)
    _text(draw, (x1 - 235, y0 + 100), f'Sensacao {_fmt(weather["feels_like"], "C", 0)}', 18, False)
    _sun_event(draw, x1 - 236, y0 + 125, "Nascer", weather["sunrise"], rising=True)
    _sun_event(draw, x1 - 236, y0 + 147, "Por", weather["sunset"], rising=False)

    card_y = y0 + 166
    labels = [
        ("Min", _fmt(weather["temp_min"], "C", 0)),
        ("Max", _fmt(weather["temp_max"], "C", 0)),
        ("Pressao", _fmt(weather["pressure"], "hPa", 0)),
        ("Umidade", _fmt(weather["humidity"], "%", 0)),
        ("Ar", _air_label(weather["aqi"])),
        ("Prec.", _fmt(weather["precipitation"], "mm", 1)),
    ]
    card_width = (x1 - x0 - 48) // 6
    for index, (label, value) in enumerate(labels):
        sx = x0 + 24 + index * card_width
        _metric(draw, sx, card_y, card_width - 8, label, value)


def _draw_rooms(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, rooms: list[dict[str, Any]]) -> None:
    _text(draw, (x0 + 24, y0 + 14), "CASA / HOME ASSISTANT", 22, True)
    if not rooms:
        _center(draw, ((x0 + x1) // 2, y0 + 135), "Configure comodos no frontend", 26, True)
        return

    gap = 12
    columns = 3
    rows = 2
    top = y0 + 54
    card_width = (x1 - x0 - 48 - gap * (columns - 1)) // columns
    card_height = (y1 - top - 22 - gap * (rows - 1)) // rows
    for index, room in enumerate(rooms[:6]):
        col = index % columns
        row = index // columns
        sx = x0 + 24 + col * (card_width + gap)
        sy = top + row * (card_height + gap)
        _room_card(draw, sx, sy, card_width, card_height, room)


def _metric(draw: ImageDraw.ImageDraw, x: int, y: int, width: int, label: str, value: str) -> None:
    draw.rounded_rectangle((x, y, x + width, y + 58), radius=6, outline=0, width=2)
    _center(draw, (x + width // 2, y + 17), label, 13, False)
    _center_fit(draw, (x + 8, y + 29, x + width - 8, y + 53), value, 21, True)


def _room_card(draw: ImageDraw.ImageDraw, x: int, y: int, width: int, height: int, room: dict[str, Any]) -> None:
    draw.rounded_rectangle((x, y, x + width, y + height), radius=6, outline=0, width=2)
    _fit(draw, (x + 12, y + 8), str(room["name"]), width - 24, 21, True)
    draw.line((x + 10, y + 34, x + width - 10, y + 34), fill=0, width=1)

    if room.get("status") != "ok":
        label = "Configure entidades" if room.get("status") == "config" else "Sem dados"
        _center_fit(draw, (x + 12, y + 36, x + width - 12, y + height - 8), label, 15, False)
        return

    middle = x + width // 2
    has_temperature = room.get("temperature") is not None
    has_humidity = room.get("humidity") is not None
    if has_temperature and not has_humidity:
        _center(draw, (x + width // 2, y + 45), "TEMP", 10, False)
        _center_fit(draw, (x + 18, y + 49, x + width - 18, y + 72), _fmt_room(room.get("temperature"), "C", 1), 23, True)
        return
    if has_humidity and not has_temperature:
        _center(draw, (x + width // 2, y + 45), "UMID", 10, False)
        _center_fit(draw, (x + 18, y + 49, x + width - 18, y + 72), _fmt_room(room.get("humidity"), "%", 0), 23, True)
        return

    temp = _fmt_room(room.get("temperature"), "C", 1)
    humidity = _fmt_room(room.get("humidity"), "%", 0)
    draw.line((middle, y + 38, middle, y + height - 20), fill=0, width=1)
    _center(draw, (x + width // 4, y + 45), "TEMP", 10, False)
    _center(draw, (x + width * 3 // 4, y + 45), "UMID", 10, False)
    _center_fit(draw, (x + 12, y + 49, middle - 12, y + 72), temp, 21, True)
    _center_fit(draw, (middle + 12, y + 49, x + width - 12, y + 72), humidity, 21, True)


def _weather_icon(draw: ImageDraw.ImageDraw, code: int | None, x: int, y: int, size: int) -> None:
    code = int(code or 800)
    if code == 800:
        draw.ellipse((x + size * 0.26, y + size * 0.26, x + size * 0.74, y + size * 0.74), outline=0, width=5)
        for angle in range(0, 360, 45):
            px = x + size / 2
            py = y + size / 2
            a = math.radians(angle)
            draw.line((px + math.cos(a) * size * 0.36, py + math.sin(a) * size * 0.36, px + math.cos(a) * size * 0.5, py + math.sin(a) * size * 0.5), fill=0, width=4)
    elif code < 700:
        _cloud(draw, x, y + 8, size)
        if code < 600:
            for dx in (size * 0.28, size * 0.48, size * 0.68):
                draw.line((x + dx, y + size * 0.74, x + dx - 8, y + size * 0.92), fill=0, width=4)
    elif code < 800:
        _cloud(draw, x, y + 8, size)
    else:
        draw.ellipse((x + 5, y + 5, x + size * 0.36, y + size * 0.36), outline=0, width=4)
        _cloud(draw, x + 26, y + 26, int(size * 0.76))


def _cloud(draw: ImageDraw.ImageDraw, x: int, y: int, size: int) -> None:
    width = max(3, size // 20)
    draw.arc((x + size * 0.05, y + size * 0.34, x + size * 0.45, y + size * 0.78), 180, 360, fill=0, width=width)
    draw.arc((x + size * 0.30, y + size * 0.14, x + size * 0.75, y + size * 0.70), 180, 360, fill=0, width=width)
    draw.arc((x + size * 0.58, y + size * 0.28, x + size * 0.95, y + size * 0.78), 180, 360, fill=0, width=width)
    draw.line((x + size * 0.12, y + size * 0.78, x + size * 0.88, y + size * 0.78), fill=0, width=width)


def _thermo(draw: ImageDraw.ImageDraw, x: int, y: int) -> None:
    draw.line((x + 10, y, x + 10, y + 28), fill=0, width=4)
    draw.ellipse((x + 2, y + 24, x + 20, y + 42), outline=0, width=3)


def _drop(draw: ImageDraw.ImageDraw, x: int, y: int) -> None:
    draw.polygon((x + 12, y, x + 24, y + 20, x + 13, y + 36, x + 1, y + 20), outline=0)
    draw.line((x + 12, y, x + 24, y + 20, x + 13, y + 36, x + 1, y + 20, x + 12, y), fill=0, width=3)


def _sun_event(draw: ImageDraw.ImageDraw, x: int, y: int, label: str, value: str, *, rising: bool) -> None:
    draw.arc((x + 2, y + 4, x + 20, y + 22), 180, 360, fill=0, width=2)
    draw.line((x, y + 14, x + 24, y + 14), fill=0, width=2)
    for dx, dy in ((5, 8), (11, 5), (17, 8)):
        draw.line((x + dx, y + dy, x + dx, y + dy - 3), fill=0, width=1)
    if rising:
        draw.line((x + 29, y + 15, x + 34, y + 8, x + 39, y + 15), fill=0, width=2)
    else:
        draw.line((x + 29, y + 8, x + 34, y + 15, x + 39, y + 8), fill=0, width=2)
    _text(draw, (x + 47, y + 1), f"{label} {value}", 15, False)


def _air_label(aqi: Any) -> str:
    labels = {1: "Boa", 2: "Ok", 3: "Media", 4: "Ruim", 5: "Pessima"}
    try:
        return labels.get(int(aqi), "N/D")
    except Exception:
        return "N/D"


def _fmt(value: Any, suffix: str, decimals: int) -> str:
    number = _number(value)
    if number is None:
        return "N/D"
    formatted = f"{number:.{decimals}f}" if decimals > 0 else f"{number:.0f}"
    return f"{formatted}{suffix}"


def _fmt_room(value: Any, suffix: str, decimals: int) -> str:
    number = _number(value)
    if number is None:
        return "--"
    formatted = f"{number:.{decimals}f}" if decimals > 0 else f"{number:.0f}"
    return f"{formatted}{suffix}"


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _precipitation_mm(item: dict[str, Any]) -> float:
    rain = item.get("rain") or {}
    snow = item.get("snow") or {}
    return float(rain.get("1h", rain.get("3h", 0)) or 0) + float(snow.get("1h", snow.get("3h", 0)) or 0)


def _local_time(timestamp: int | None, offset: int) -> datetime:
    if timestamp is None:
        return datetime.now()
    return datetime.fromtimestamp(int(timestamp) + offset, timezone.utc).replace(tzinfo=None)


def _local_now(offset: int) -> datetime:
    return datetime.fromtimestamp(datetime.now(timezone.utc).timestamp() + offset, timezone.utc).replace(tzinfo=None)


def _frame(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, width: int = 2) -> None:
    draw.rectangle((x0, y0, x1, y1), outline=0, width=width)


def _text(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, size: int, bold: bool = False) -> None:
    draw.text(xy, text, font=_font(size, bold), fill=0)


def _fit(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, max_width: int, size: int, bold: bool = False) -> None:
    from inky_dashboard.rendering import draw_fit_text

    draw_fit_text(draw, xy, text, max_width, size, bold=bold, min_size=9)


def _center_fit(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], text: str, size: int, bold: bool = False) -> None:
    x0, y0, x1, y1 = box
    font_size = size
    font = _font(font_size, bold)
    max_width = x1 - x0
    while font_size > 9 and draw.textbbox((0, 0), text, font=font)[2] > max_width:
        font_size -= 1
        font = _font(font_size, bold)
    text_box = draw.textbbox((0, 0), text, font=font)
    text_width = text_box[2] - text_box[0]
    text_height = text_box[3] - text_box[1]
    draw.text((x0 + (max_width - text_width) // 2, y0 + ((y1 - y0) - text_height) // 2), text, font=font, fill=0)


def _center(draw: ImageDraw.ImageDraw, center: tuple[int, int], text: str, size: int, bold: bool = False) -> None:
    font = _font(size, bold)
    box = draw.textbbox((0, 0), text, font=font)
    draw.text((center[0] - (box[2] - box[0]) // 2, center[1] - (box[3] - box[1]) // 2), text, font=font, fill=0)


def _font(size: int, bold: bool = False):
    from inky_dashboard.rendering import load_font

    return load_font(size, bold)
