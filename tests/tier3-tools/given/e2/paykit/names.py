"""Worker names."""
import re

from .errors import require

_WS = re.compile(r"\s+")


def normalize_name(name):
    """Key used to group shifts by worker (see README)."""
    require(isinstance(name, str), "name must be a str")
    return _WS.sub(" ", name.lower()).strip()
