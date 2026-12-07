"""Sliding-window limit on failed logins, held in process memory.

Counters are per process and reset on restart. Move them to shared storage (e.g. Redis)
before running more than one worker.
"""

import time
from collections import deque
from threading import Lock

WINDOW_SECONDS = 15 * 60
PER_ACCOUNT_AND_IP = 5
PER_IP = 50

# Keyed by (email, ip); the per-address total uses an empty email.
_attempts: dict[tuple[str, str], deque[float]] = {}
_lock = Lock()
_next_sweep = 0.0


def _prune(entries: deque[float], now: float) -> None:
    while entries and now - entries[0] >= WINDOW_SECONDS:
        entries.popleft()


def _sweep(now: float) -> None:
    """Once per window, forgets expired keys so memory doesn't grow without bound."""
    global _next_sweep
    if now < _next_sweep:
        return
    _next_sweep = now + WINDOW_SECONDS
    for key, entries in list(_attempts.items()):
        _prune(entries, now)
        if not entries:
            del _attempts[key]


def reserve(email: str, ip: str) -> int:
    """Counts one attempt before the password check, so parallel guesses can't slip through.

    Returns 0 if the attempt is allowed, else the number of seconds to wait.
    """
    now = time.monotonic()
    with _lock:
        _sweep(now)
        # Keys are stored only for allowed attempts, so a blocked client can't use up memory.
        pair = _attempts.get((email, ip), deque())
        host = _attempts.get(("", ip), deque())
        for entries, limit in ((pair, PER_ACCOUNT_AND_IP), (host, PER_IP)):
            _prune(entries, now)
            if len(entries) >= limit:
                return int(WINDOW_SECONDS - (now - entries[0])) + 1
        pair.append(now)
        host.append(now)
        _attempts[(email, ip)] = pair
        _attempts[("", ip)] = host
    return 0


def succeeded(email: str, ip: str) -> None:
    """A correct password clears this account's failures and isn't counted for the address."""
    with _lock:
        _attempts.pop((email, ip), None)
        host = _attempts.get(("", ip))
        if host:
            host.pop()


def reset() -> None:
    global _next_sweep
    with _lock:
        _attempts.clear()
        _next_sweep = 0.0
