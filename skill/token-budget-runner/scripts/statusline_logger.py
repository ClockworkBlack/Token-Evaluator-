#!/usr/bin/env python3
"""Claude Code status line that records plan-limit readings for token_counter.py.

Claude Code passes the status line a JSON object with your plan usage
(rate_limits: percent used and reset time of each window your plan has, e.g.
5-hour and weekly), the model and effort, the session cost and the context size.
The first call of a session, before any reply, carries no rate_limits. This script prints a short
status line and appends a reading to
<Claude folder>/token-budget-runner/statusline.jsonl whenever a value changes.
`token_counter.py limits` and `tbr.py schedule --at auto` read that file.

Set up once, in ~/.claude/settings.json:
  "statusLine": {"type": "command", "command": "python3 /path/to/statusline_logger.py", "refreshInterval": 60}

Already have a status line? Keep it and feed the same input to this script:
  input=$(cat); printf '%s' "$input" | python3 /path/to/statusline_logger.py --quiet
then continue your script with "$input".

It never fails the status line: any error is swallowed.
"""
import json
import os
import sys
import time
from datetime import datetime

MAX_BYTES = 5 * 1024 * 1024


def get(d, *path):
    for k in path:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def claude_dir():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def data_dir():
    return os.environ.get("TBR_DATA_DIR") or os.environ.get("TBR_HOME") or os.path.join(claude_dir(), "token-budget-runner")


def build(data):
    rl = get(data, "rate_limits") or {}
    rec = {
        "session_id": get(data, "session_id"),
        "model": get(data, "model", "id") or get(data, "model", "display_name"),
        "model_name": get(data, "model", "display_name"),
        "cwd": get(data, "workspace", "current_dir") or get(data, "cwd"),
        "effort": get(data, "effort", "level"),
        "five_hour_pct": get(rl, "five_hour", "used_percentage"),
        "five_hour_resets_at": get(rl, "five_hour", "resets_at"),
        "seven_day_pct": get(rl, "seven_day", "used_percentage"),
        "seven_day_resets_at": get(rl, "seven_day", "resets_at"),
        "spend_pct": get(rl, "spend_limit", "used_percentage"),
        "spend_resets_at": get(rl, "spend_limit", "resets_at"),
        "spend_used_usd": get(rl, "spend_limit", "used_usd"),
        "spend_limit_usd": get(rl, "spend_limit", "limit_usd"),
        "cost_usd": get(data, "cost", "total_cost_usd"),
        "context_tokens": get(data, "context_window", "total_input_tokens"),
        "context_pct": get(data, "context_window", "used_percentage"),
    }
    # Any other window a plan reports (e.g. a per-model weekly window), under its own name, so a plan change
    # needs no code change.
    for name, w in rl.items():
        if name in ("five_hour", "seven_day", "spend_limit") or not isinstance(w, dict):
            continue
        if w.get("used_percentage") is not None:
            rec[name + "_pct"] = w.get("used_percentage")
            rec[name + "_resets_at"] = w.get("resets_at")
    for name, key in (("context_window_size", "context_window_size"), ("exceeds_200k_tokens", None)):
        val = get(data, "context_window", name) if key else data.get(name)
        if val is not None:
            rec[name] = val
    return dict((k, v) for k, v in rec.items() if v is not None)


def record(rec):
    folder = data_dir()
    os.makedirs(folder, exist_ok=True)
    state = os.path.join(folder, "statusline.last")
    body = json.dumps(rec, sort_keys=True)
    try:
        with open(state, "r", encoding="utf-8") as f:
            if f.read() == body:
                return False
    except OSError:
        pass
    log = os.path.join(folder, "statusline.jsonl")
    try:
        if os.path.getsize(log) > MAX_BYTES:
            os.replace(log, log + ".1")
    except OSError:
        pass
    line = dict(rec)
    line["ts"] = datetime.now().astimezone().isoformat(timespec="seconds")
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps(line, sort_keys=True) + "\n")
    with open(state, "w", encoding="utf-8") as f:
        f.write(body)
    return True


def when(epoch):
    try:
        t = datetime.fromtimestamp(float(epoch))
    except (TypeError, ValueError, OverflowError, OSError):
        return "?"
    return t.strftime("%H:%M") if t.date() == datetime.now().date() else t.strftime("%a %H:%M")


def pct(v):
    try:
        return "%d%%" % round(float(v))
    except (TypeError, ValueError):
        return "?"


def render(rec):
    parts = [(rec.get("model_name") or rec.get("model") or "Claude") + ("/" + rec["effort"] if rec.get("effort") else "")]
    if rec.get("context_pct") is not None:
        parts.append("ctx " + pct(rec["context_pct"]))
    if rec.get("five_hour_pct") is not None:
        parts.append("5h %s (resets %s)" % (pct(rec["five_hour_pct"]), when(rec.get("five_hour_resets_at"))))
    if rec.get("seven_day_pct") is not None:
        parts.append("week %s (resets %s)" % (pct(rec["seven_day_pct"]), when(rec.get("seven_day_resets_at"))))
    for k in sorted(rec):
        if k.endswith("_pct") and k not in ("five_hour_pct", "seven_day_pct", "spend_pct", "context_pct"):
            parts.append("%s %s" % (k[:-4].replace("_", " "), pct(rec[k])))
    if rec.get("spend_pct") is not None:
        parts.append("spend %s" % pct(rec["spend_pct"]))
    if rec.get("cost_usd") is not None:
        try:
            parts.append("$%.2f" % float(rec["cost_usd"]))
        except (TypeError, ValueError):
            pass
    return " | ".join(parts)


def main():
    quiet = "--quiet" in sys.argv[1:]
    rec = {}
    try:
        data = json.loads(sys.stdin.read() or "{}")
        rec = build(data if isinstance(data, dict) else {})
        if rec:
            record(rec)
    except Exception:
        pass
    if not quiet:
        try:
            print(render(rec))
        except Exception:
            print("Claude")
    return 0


if __name__ == "__main__":
    sys.exit(main())
