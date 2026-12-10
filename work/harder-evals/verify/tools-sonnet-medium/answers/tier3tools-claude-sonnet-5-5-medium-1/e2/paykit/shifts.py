"""Parsed shifts."""
import collections

from . import clock, config as cfg
from .errors import require
from .names import normalize_name

Shift = collections.namedtuple("Shift", "index worker start end seconds kind")


def parse(shift, index):
    require(isinstance(shift, dict), "shift must be a dict")
    for key in ("worker", "start", "end", "kind"):
        require(key in shift, "shift needs %s" % key)
    require(isinstance(shift["kind"], str) and shift["kind"] in cfg.KINDS, "unknown kind %r" % (shift["kind"],))
    start = clock.parse_ts(shift["start"])
    end = clock.parse_ts(shift["end"])
    seconds = clock.seconds_between(start, end)
    require(seconds > 0, "end must be after start")
    return Shift(index, normalize_name(shift["worker"]), start, end, seconds, shift["kind"])


def in_order(items):
    """Shifts by start instant; equal starts keep input order."""
    return sorted(items, key=lambda s: (s.start, s.index))


def check_no_overlap(ordered):
    for a, b in zip(ordered, ordered[1:]):
        # touching shifts (b starts when a ends) are fine
        require(b.start >= a.end, "overlapping shifts for %s" % a.worker)
