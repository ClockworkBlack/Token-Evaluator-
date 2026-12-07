from datetime import datetime, timedelta, timezone


def in_window(t, start, end):
    """Is t inside the window."""
    return start <= t <= end


def day_window(day):
    """The UTC window of one day."""
    first = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    return first, first + timedelta(days=1)


def overlaps(a_start, a_end, b_start, b_end):
    """Do two windows share an instant."""
    return a_start < b_end and b_start < a_end
