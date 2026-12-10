"""Worker names."""
import unicodedata

from .errors import require


def normalize_name(name):
    """Key used to group shifts by worker (see README)."""
    require(isinstance(name, str), "name must be a str")
    text = unicodedata.normalize("NFC", name).casefold()
    return " ".join(text.split())
