from __future__ import annotations

import importlib
import multiprocessing
import queue
import sys
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image

from .config import load_config, save_config
from .rendering import output_dir


VALID_REFRESH_MODES = {"full", "fast", "partial"}
DEFAULT_DISPLAY_TIMEOUT_SECONDS = 120


class DisplayUnavailable(RuntimeError):
    pass


class WaveshareDisplay:
    def __init__(self) -> None:
        self._epd = None

    def _load_driver(self) -> Any:
        if self._epd is not None:
            return self._epd

        vendor = Path(__file__).resolve().parent.parent / "vendor" / "e-Paper" / "RaspberryPi_JetsonNano" / "python" / "lib"
        if vendor.exists():
            sys.path.insert(0, str(vendor))

        try:
            module = importlib.import_module("waveshare_epd.epd7in5_V2")
        except Exception as exc:
            raise DisplayUnavailable(f"Waveshare driver not available: {exc}") from exc

        self._epd = module.EPD()
        return self._epd

    def update(self, image: Image.Image, mode: str = "full", partial_box: tuple[int, int, int, int] | None = None) -> str:
        if mode not in VALID_REFRESH_MODES:
            raise ValueError(f"Invalid refresh mode: {mode}")

        config = load_config()
        partial_count = int(config.setdefault("display", {}).get("partial_refresh_count", 0))
        partial_limit = int(config["display"].get("partial_refresh_limit", 8))
        effective_mode = "full" if mode == "partial" and partial_count >= partial_limit else mode

        epd = self._load_driver()
        try:
            if effective_mode == "fast":
                epd.init_fast()
                epd.display(epd.getbuffer(image))
                config["display"]["partial_refresh_count"] = 0
            elif effective_mode == "partial":
                epd.init_part()
                box = partial_box or (0, 0, image.width, image.height)
                clipped = _clip_box(box, image.size)
                epd.display_Partial(_partial_buffer(image, clipped), *clipped)
                config["display"]["partial_refresh_count"] = partial_count + 1
            else:
                epd.init()
                epd.display(epd.getbuffer(image))
                config["display"]["partial_refresh_count"] = 0
        finally:
            try:
                epd.sleep()
            finally:
                save_config(config)

        return effective_mode

    def clear(self) -> None:
        epd = self._load_driver()
        try:
            epd.init()
            epd.Clear()
        finally:
            epd.sleep()

    def sleep(self) -> None:
        epd = self._load_driver()
        epd.sleep()


def update_with_timeout(
    image: Image.Image,
    mode: str = "full",
    partial_box: tuple[int, int, int, int] | None = None,
    timeout_seconds: int = DEFAULT_DISPLAY_TIMEOUT_SECONDS,
) -> str:
    temp_path = output_dir() / "display-worker.png"
    image.save(temp_path)
    return _run_display_worker("update", str(temp_path), mode, partial_box, timeout_seconds)


def clear_with_timeout(timeout_seconds: int = DEFAULT_DISPLAY_TIMEOUT_SECONDS) -> None:
    _run_display_worker("clear", None, None, None, timeout_seconds)


def sleep_with_timeout(timeout_seconds: int = DEFAULT_DISPLAY_TIMEOUT_SECONDS) -> None:
    _run_display_worker("sleep", None, None, None, timeout_seconds)


def _run_display_worker(
    action: str,
    image_path: str | None,
    mode: str | None,
    partial_box: tuple[int, int, int, int] | None,
    timeout_seconds: int,
) -> str:
    result_queue: multiprocessing.Queue[tuple[str, str]] = multiprocessing.Queue()
    process = multiprocessing.Process(target=_display_worker, args=(action, image_path, mode, partial_box, result_queue))
    process.start()
    process.join(timeout_seconds)
    if process.is_alive():
        process.kill()
        process.join(5)
        raise TimeoutError(f"Display operation timed out after {timeout_seconds}s: {action}")

    try:
        status, message = result_queue.get_nowait()
    except queue.Empty as exc:
        raise RuntimeError(f"Display operation ended without a result: {action}") from exc

    if status != "ok":
        raise RuntimeError(message)
    return message


def _display_worker(
    action: str,
    image_path: str | None,
    mode: str | None,
    partial_box: tuple[int, int, int, int] | None,
    result_queue: multiprocessing.Queue[tuple[str, str]],
) -> None:
    try:
        display = WaveshareDisplay()
        if action == "update":
            if image_path is None or mode is None:
                raise ValueError("Missing image path or refresh mode")
            image = Image.open(image_path).convert("1")
            result_queue.put(("ok", display.update(image, mode, partial_box)))
        elif action == "clear":
            display.clear()
            result_queue.put(("ok", "cleared"))
        elif action == "sleep":
            display.sleep()
            result_queue.put(("ok", "sleep"))
        else:
            raise ValueError(f"Unknown display action: {action}")
    except Exception as exc:
        result_queue.put(("error", str(exc)))


def _clip_box(box: tuple[int, int, int, int], size: tuple[int, int]) -> tuple[int, int, int, int]:
    width, height = size
    x0 = max(0, min(width, int(box[0])))
    y0 = max(0, min(height, int(box[1])))
    x1 = max(x0 + 8, min(width, int(box[2])))
    y1 = max(y0 + 1, min(height, int(box[3])))
    x0 = (x0 // 8) * 8
    x1 = ((x1 + 7) // 8) * 8
    return x0, y0, min(x1, width), y1


def _partial_buffer(image: Image.Image, box: tuple[int, int, int, int]) -> bytearray:
    region = image.crop(box).convert("1")
    data = bytearray(region.tobytes("raw"))
    for index in range(len(data)):
        data[index] ^= 0xFF
    return data
