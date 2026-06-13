from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from threading import Lock


class MemoryLog:
    def __init__(self, limit: int = 120) -> None:
        self._items: deque[dict[str, str]] = deque(maxlen=limit)
        self._lock = Lock()

    def add(self, level: str, message: str) -> None:
        with self._lock:
            self._items.appendleft(
                {
                    "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "level": level,
                    "message": message,
                }
            )

    def items(self) -> list[dict[str, str]]:
        with self._lock:
            return list(self._items)


log = MemoryLog()
