from datetime import timedelta

import parse
import window


def failed_users(events, start, end, seen=None):
    """Users with a failure in the window."""
    if seen is None:
        seen = set()
    for event in events:
        if event["status"] != "FAILED":
            continue
        if window.in_window(parse.parse_ts(event["ts"]), start, end):
            seen.add(event["user"])
    return sorted(seen, key=str.lower)


def failure_counts(events, start, end):
    """Failures per user in the window."""
    counts = {}
    for event in events:
        if event["status"] != "FAILED":
            continue
        if window.in_window(parse.parse_ts(event["ts"]), start, end):
            counts[event["user"]] = counts.get(event["user"], 0) + 1
    return counts


def top_users(events, start, end, n=3):
    """Users with the most failures."""
    counts = failure_counts(events, start, end)
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [user for user, _ in ranked[:n]]


def failed_on_day(events, day):
    """Users with a failure on one UTC day."""
    start, end = window.day_window(day)
    return failed_users(events, start, end)


def bursts(events, gap_minutes):
    """Number of bursts of failures per user."""
    counts = {}
    last = {}
    for event in sorted(events, key=lambda e: parse.parse_ts(e["ts"])):
        if event["status"] != "FAILED":
            continue
        t = parse.parse_ts(event["ts"])
        user = event["user"]
        if user not in last or t - last[user] > timedelta(minutes=gap_minutes):
            counts[user] = counts.get(user, 0) + 1
        last[user] = t
    return counts
