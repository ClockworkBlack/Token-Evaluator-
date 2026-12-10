"""Worker names."""
import re
import unicodedata

from .errors import require

_WS = re.compile(r"\s+")


def normalize_name(name):
    """Key used to group shifts by worker (see README)."""
    require(isinstance(name, str), "name must be a str")
    return " ".join(unicodedata.normalize("NFC", name).casefold().split())
