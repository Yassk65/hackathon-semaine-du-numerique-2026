"""Limitation de débit du login, en mémoire (un seul processus uvicorn)."""

from __future__ import annotations

import threading
import time
from collections import deque
from typing import Callable


class LoginLimiter:
    def __init__(
        self,
        ip_limit: int,
        ip_window_s: float,
        user_fail_limit: int,
        user_window_s: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.ip_limit, self.ip_window = ip_limit, ip_window_s
        self.user_limit, self.user_window = user_fail_limit, user_window_s
        self.clock = clock
        self._ip: dict[str, deque[float]] = {}
        self._user: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _prune(q: deque[float], now: float, window: float) -> None:
        while q and now - q[0] >= window:
            q.popleft()

    def retry_after(self, ip: str, username: str) -> float | None:
        """Secondes avant nouvel essai si bloqué, sinon None."""
        now = self.clock()
        with self._lock:
            waits = []
            q = self._ip.get(ip)
            if q is not None:
                self._prune(q, now, self.ip_window)
                if len(q) >= self.ip_limit:
                    waits.append(self.ip_window - (now - q[0]))
            u = self._user.get(username)
            if u is not None:
                self._prune(u, now, self.user_window)
                if len(u) >= self.user_limit:
                    waits.append(self.user_window - (now - u[0]))
            return max(waits) if waits else None

    def hit_ip(self, ip: str) -> None:
        with self._lock:
            self._ip.setdefault(ip, deque()).append(self.clock())
            if len(self._ip) > 10_000:  # garde-fou mémoire
                self._ip = {k: v for k, v in self._ip.items() if v}

    def fail_user(self, username: str) -> None:
        with self._lock:
            self._user.setdefault(username, deque()).append(self.clock())

    def reset_user(self, username: str) -> None:
        with self._lock:
            self._user.pop(username, None)
