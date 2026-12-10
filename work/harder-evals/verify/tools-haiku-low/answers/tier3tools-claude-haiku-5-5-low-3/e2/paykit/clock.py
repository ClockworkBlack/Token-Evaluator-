"""Date-times with UTC offsets."""
import datetime
import re

from .errors import require

_TS = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})([+-][0-9]{2}:[0-9]{2})\Z")
_OFF = re.compile(r"([+-])([0-9]{2}):([0-9]{2})\Z")
ONE_SECOND = datetime.timedelta(seconds=1)


def parse_offset(text):
    m = _OFF.match(text) if isinstance(text, str) else None
    require(m is not None, "bad offset %r" % (text,))
    sign = 1 if m.group(1) == "+" else -1
    hours, minutes = int(m.group(2)), int(m.group(3))
    require(hours < 24 and minutes < 60, "bad offset %r" % (text,))
    return datetime.timezone(sign * datetime.timedelta(hours=hours, minutes=minutes))


def parse_ts(text):
    m = _TS.match(text) if isinstance(text, str) else None
    require(m is not None, "bad date-time %r" % (text,))
    parts = [int(x) for x in m.groups()[:6]]
    try:
        naive = datetime.datetime(*parts)
    except ValueError:
        raise ValueError("bad date-time %r" % (text,))
    return naive.replace(tzinfo=parse_offset(m.group(7)))


def seconds_between(start, end):
    """Whole seconds from start to end (both aware)."""
    return (end - start) // ONE_SECOND


def local_day(ts, offset):
    """Date shown by a wall clock at `offset` at the instant ts (see README)."""
    dt = parse_ts(ts)
    tz = parse_offset(offset)
    try:
        local = dt.astimezone(tz)
    except OverflowError:
        raise ValueError("date out of range: %r" % (ts,))
    return local.date().isoformat()
