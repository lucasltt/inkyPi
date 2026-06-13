from __future__ import annotations

import threading
import time
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

from .config import load_config
from .display import VALID_REFRESH_MODES, update_with_timeout
from .logs import log
from .plugins import discover_plugins
from .rendering import render_dashboard, save_preview


MIN_INTERVAL_SECONDS = 30
DEFAULT_INTERVAL_SECONDS = 900


class AutoUpdateScheduler:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._running = False
        self._last_run_at: str | None = None
        self._last_error: str | None = None
        self._next_run_at: str | None = None
        self._next_run_monotonic: float | None = None
        self._rotation_index = 0

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="inky-auto-update", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    def state(self) -> dict[str, Any]:
        with self._lock:
            return {
                "running": self._running,
                "last_run_at": self._last_run_at,
                "last_error": self._last_error,
                "next_run_at": self._next_run_at,
            }

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                config = load_config()
                policy = normalize_policy(config.get("auto_update", {}))
                if not policy["enabled"]:
                    self._clear_next()
                    self._stop.wait(2)
                    continue

                now = time.monotonic()
                if self._next_run_monotonic is None:
                    delay = 0 if policy["update_on_start"] else policy["interval_seconds"]
                    self._schedule_next(delay)
                    continue

                if now >= self._next_run_monotonic:
                    self._run_once(config, policy)
                    self._schedule_next(policy["interval_seconds"])
                else:
                    self._stop.wait(min(2, max(0.2, self._next_run_monotonic - now)))
            except Exception as exc:
                self._record_error(str(exc))
                self._schedule_next(DEFAULT_INTERVAL_SECONDS)

    def _run_once(self, config: dict[str, Any], policy: dict[str, Any]) -> None:
        if self._running:
            log.add("warning", "Auto-update ignorado: atualização anterior ainda em andamento.")
            return

        with self._lock:
            self._running = True
            self._last_error = None

        try:
            render_config = deepcopy(config)
            plugin_id = self._select_plugin_id(render_config, policy)
            if plugin_id:
                render_config["_runtime"] = {"plugin_id": plugin_id}

            image, metadata = render_dashboard(render_config)
            save_preview(image)
            mode = update_with_timeout(image, policy["refresh_mode"])
            plugin_label = metadata.get("plugins", [{}])[0].get("plugin_id", "plugin")
            log.add("info", f"Auto-update exibiu {plugin_label} em modo {mode}.")
            with self._lock:
                self._last_run_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        except Exception as exc:
            message = str(exc)
            log.add("error", f"Auto-update falhou: {message}")
            self._record_error(message)
        finally:
            with self._lock:
                self._running = False

    def _select_plugin_id(self, config: dict[str, Any], policy: dict[str, Any]) -> str | None:
        active = [
            plugin.plugin_id
            for plugin in discover_plugins()
            if config.get("plugins", {}).get(plugin.plugin_id, {}).get("enabled", True)
        ]
        if not active:
            return None
        if not policy["rotate_plugins"]:
            return active[0]
        plugin_id = active[self._rotation_index % len(active)]
        self._rotation_index += 1
        return plugin_id

    def _schedule_next(self, delay_seconds: int) -> None:
        self._next_run_monotonic = time.monotonic() + delay_seconds
        next_run = datetime.fromtimestamp(time.time() + delay_seconds, timezone.utc)
        self._set_next(next_run.isoformat(timespec="seconds"))

    def _set_next(self, value: str | None) -> None:
        with self._lock:
            self._next_run_at = value

    def _clear_next(self) -> None:
        self._next_run_monotonic = None
        self._set_next(None)

    def _record_error(self, message: str) -> None:
        with self._lock:
            self._last_error = message


def normalize_policy(policy: dict[str, Any]) -> dict[str, Any]:
    interval = int(policy.get("interval_seconds") or DEFAULT_INTERVAL_SECONDS)
    refresh_mode = str(policy.get("refresh_mode") or "full")
    if refresh_mode not in VALID_REFRESH_MODES:
        refresh_mode = "full"
    return {
        "enabled": bool(policy.get("enabled", False)),
        "interval_seconds": max(MIN_INTERVAL_SECONDS, interval),
        "refresh_mode": refresh_mode,
        "rotate_plugins": bool(policy.get("rotate_plugins", False)),
        "update_on_start": bool(policy.get("update_on_start", False)),
    }


scheduler = AutoUpdateScheduler()
