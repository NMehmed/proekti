"""Counts wrong passwords per username, so that a password cannot be guessed endlessly."""

from django.conf import settings
from django.core.cache import cache


def _key(username: str) -> str:
    # authenticate() matches names case-insensitively, so the counter has to as well.
    return f"login-failures:{username.casefold()}"


def is_blocked(username: str) -> bool:
    return cache.get(_key(username), 0) >= settings.LOGIN_FAILURE_LIMIT


def count_failure(username: str) -> None:
    key = _key(username)
    # add() starts the window at the first failure; incr() keeps that deadline.
    if not cache.add(key, 1, timeout=settings.LOGIN_FAILURE_WINDOW):
        try:
            cache.incr(key)
        except ValueError:
            # The window ended in between; this failure starts a new one.
            cache.add(key, 1, timeout=settings.LOGIN_FAILURE_WINDOW)


def forget(username: str) -> None:
    cache.delete(_key(username))


def blocked_message() -> str:
    minutes = max(1, settings.LOGIN_FAILURE_WINDOW // 60)
    return f"Too many attempts. Try again in {minutes} minute{'s' if minutes != 1 else ''}."
