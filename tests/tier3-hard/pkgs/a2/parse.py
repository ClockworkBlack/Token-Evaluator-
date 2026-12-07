from datetime import datetime, timezone


def parse_ts(s):
    """Parse a timestamp."""
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)


def parse_line(line):
    """Parse one log line."""
    user, ts, status = [part.strip() for part in line.strip().split(",")]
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
