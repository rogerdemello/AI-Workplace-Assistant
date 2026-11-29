from __future__ import annotations

from ..config import live_setting


def validate_password_strength(password: str) -> None:
    """Raise ValueError with a user-facing message when the password is too weak."""
    minimum = int(live_setting("PASSWORD_MIN_LENGTH"))
    if len(password or "") < minimum:
        raise ValueError(f"Password must be at least {minimum} characters")
    if len(password.encode("utf-8")) > 72:
        raise ValueError("Password must be at most 72 bytes")
    if len(set(password)) < 4:
        raise ValueError("Password is too simple")
    if password.strip() != password or not password.strip():
        raise ValueError("Password must not start or end with whitespace")
