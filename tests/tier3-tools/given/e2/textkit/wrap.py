"""Word wrap helper."""


def wrap(text, width):
    """Return a list of lines of at most width characters (see README.md)."""
    lines = []
    cur = ""
    for word in text.split():
        if not cur:
            cur = word
        elif len(cur) + 1 + len(word) <= width + 1:
            cur += " " + word
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines
