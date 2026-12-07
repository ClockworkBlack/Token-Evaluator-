from datetime import datetime, timedelta, timezone


def in_window(t, start, end):
    """Is t inside the window."""
    return start <= t < end


def day_window(day):
    """The UTC window of one day."""
    first = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    return first, first + timedelta(days=1)


def overlaps(a_start, a_end, b_start, b_end):
    """Do two windows share an instant."""
    if a_start >= a_end or b_start >= b_end:
        return False
    return a_start < b_end and b_start < a_end


def merge(windows):
    """Join overlapping windows."""
    out = []
    windows.sort()
    for start, end in [w for w in windows if w[0] < w[1]]:
        if out and start <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return out


def bucket(t, size_minutes):
    """Start of the bucket holding t."""
    if not isinstance(size_minutes, int) or isinstance(size_minutes, bool) or not 1 <= size_minutes <= 1440:
        raise ValueError("size_minutes must be an int from 1 to 1440")
    u = t.astimezone(timezone.utc)
    minutes = u.hour * 60 + u.minute
    start = minutes - minutes % size_minutes
    return u.replace(hour=start // 60, minute=start % 60, second=0, microsecond=0)
