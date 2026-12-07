"""Slug helpers."""
import re


def slugify(text, max_len=None):
    """Return a URL slug for text (see README.md)."""
    s = text.encode("ascii", "ignore").decode("ascii").lower()
    s = re.sub(r"[^a-z0-9]", "-", s)
    if max_len is not None:
        s = s[:max_len]
    return s


def unique_slug(text, existing, max_len=None):
    """Return a slug that is not in existing (see README.md)."""
    base = slugify(text, max_len) or "untitled"
    existing.append(base)
    n = 1
    cand = base
    while cand in existing[:-1]:
        n += 1
        cand = base + "-" + str(n)
    return cand
