"""Slug helper."""
import re


def slugify(text):
    """Return a URL slug for text (see README.md)."""
    s = text.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]", "-", s)
