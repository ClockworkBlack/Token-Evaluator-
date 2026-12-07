from datetime import datetime, timezone


def parse_ts(s):
    """Parse a timestamp."""
    t = datetime.fromisoformat(s)
    if t.tzinfo is None:
        return t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone.utc)


def parse_line(line):
    """Parse one log line."""
    user, ts, status = [part.strip() for part in line.strip().split(",")]
    if not (user and ts and status):
        raise ValueError("empty field")
    return {"user": user, "ts": ts, "status": status}


def parse_lines(text):
    """Parse a multi-line log."""
    events = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        events.append(parse_line(stripped))
    return events
