"""Display width helpers."""


def display_width(text):
    """Terminal columns of text (see README.md)."""
    return len(text)


def truncate(text, width):
    """Shorten text to at most width columns (see README.md)."""
    if len(text) <= width:
        return text
    return text[:width - 3] + "..."
