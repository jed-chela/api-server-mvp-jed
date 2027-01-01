"""Slows down password guessing.

Failures are kept in memory: they are forgotten on a restart, and each server
process counts on its own. Move them to the database before running several.
"""

import time
from threading import Lock

MAX_FAILURES = 10
WINDOW_SECONDS = 15 * 60

_failures: dict[str, list[float]] = {}
_lock = Lock()


def _key(email: str) -> str:
    return email.strip().lower()


def is_blocked(email: str) -> bool:
    with _lock:
        return len(_recent(_key(email))) >= MAX_FAILURES


def record_failure(email: str) -> None:
    with _lock:
        for key in list(_failures):
            _recent(key)
        _failures.setdefault(_key(email), []).append(time.monotonic())


def clear(email: str) -> None:
    with _lock:
        _failures.pop(_key(email), None)


def _recent(key: str) -> list[float]:
    since = time.monotonic() - WINDOW_SECONDS
    recent = [at for at in _failures.get(key, []) if at > since]
    if recent:
        _failures[key] = recent
    else:
        _failures.pop(key, None)
    return recent
