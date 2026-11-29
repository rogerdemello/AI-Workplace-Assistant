"""Per-account login failure throttling (brute-force protection).

Counters live in the shared rate limiter store (Redis when available, process
memory otherwise), so they are shared across workers in production and are
cleared together with the other rate-limit state. After LOGIN_MAX_FAILURES
failures within LOGIN_LOCKOUT_MINUTES for an account, further attempts are
refused whether or not the password is right, so guessing gets no oracle. This
complements the per-IP "auth" bucket applied by the rate-limit middleware.
"""
from __future__ import annotations

from ..config import live_setting


def _key(email: str) -> str:
    return "login_fail:" + (email or "").strip().lower()


def _limiter():
    from ..middleware.rate_limit import get_rate_limiter

    return get_rate_limiter()


def is_locked(email: str) -> bool:
    return _limiter().get_window_count(_key(email)) >= int(live_setting("LOGIN_MAX_FAILURES"))


def record_failure(email: str) -> None:
    _limiter().incr_window(_key(email), int(live_setting("LOGIN_LOCKOUT_MINUTES")) * 60)


def record_success(email: str) -> None:
    _limiter().clear_key(_key(email))
