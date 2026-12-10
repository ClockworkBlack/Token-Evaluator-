"""Errors."""


class PaykitError(ValueError):
    """Raised for bad input. A ValueError, so callers can catch either."""


def require(cond, message):
    if not cond:
        raise PaykitError(message)
