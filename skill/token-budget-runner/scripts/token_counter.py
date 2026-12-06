#!/usr/bin/env python3
"""Token counter for Claude Code and OpenAI Codex session logs.

Totals the tokens both tools record in their session logs, by time span
(1m, 30m, 1h, 1d, 1w, or any number + m/h/d/w) and optionally by project,
model, session or tool. Also shows plan-limit readings (percent used and
reset time) and a session's context size, for estimating the next steps.

Read-only. Python 3.8+, standard library only. macOS, Linux, Windows.

Usage
  token_counter.py                                  last 24h, hourly, both tools
  token_counter.py --span 1d --since 30d --by project
  token_counter.py --span 1w --since 12w --tool codex
  token_counter.py --span 30m --since 6h --project my-app --effective
  token_counter.py --span 1m --since 30m --by model --csv > usage.csv
  token_counter.py --span 5h --since 2d --anchor 2026-12-06T15:00
  token_counter.py limits [--json]                  plan usage % and reset times
  token_counter.py session [--tool codex] [--id ID] [--json]

Where the data comes from
  Claude Code  $CLAUDE_CONFIG_DIR or ~/.claude   projects/**/*.jsonl
  Codex        $CODEX_HOME or ~/.codex           sessions/**/rollout-*.jsonl[.zst], archived_sessions/
  Plan limits  Claude Code: token-budget-runner/statusline.jsonl in the Claude folder, written by
               statusline_logger.py. Codex: the rate_limits it writes into its session logs.

Columns
  input        fresh input tokens (not served from cache)
  cache_write  input tokens written to the prompt cache (Claude only)
  cache_read   input tokens served from the cache
  output       output tokens (Codex output includes reasoning tokens)
  total        the sum of the four
  effective    Claude only: input + 1.25 x 5-minute cache writes + 2 x 1-hour cache writes
               + 0.1 x cache reads + 5 x output, i.e. cost in regular-input-token units

Spans follow your local wall clock (or UTC with --utc): 1d starts at midnight,
1w on Monday, and N-unit spans continue across day boundaries. --anchor aligns
spans to any moment, such as a plan reset time.
"""
import argparse
import csv
import glob
import io
import json
import os
import re
import shutil
import subprocess
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

UNIT_SECONDS = {"m": 60, "h": 3600, "d": 86400, "w": 604800}
DEFAULT_ANCHOR = datetime(2000, 1, 3)  # a Monday at 00:00
COLUMNS = ("input", "cache_write", "cache_read", "output")
_TS = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:[.,](\d+))?)?)?\s*(Z|[+-]\d{2}(?::?\d{2})?)?$",
    re.I)


def die(msg, code=2):
    sys.stderr.write(msg.rstrip() + "\n")
    sys.exit(code)


def num(v):
    """Lenient non-negative integer."""
    if isinstance(v, bool):
        return 0
    try:
        n = int(float(v))
    except (TypeError, ValueError):
        return 0
    return n if n > 0 else 0


def parse_ts(v, naive_tz=timezone.utc):
    """ISO-8601 text or epoch seconds/milliseconds -> aware datetime, or None.

    Text without a zone is read in naive_tz; pass None to read it as local time.
    """
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        x = float(v)
        if x > 1e11:
            x /= 1000.0
        try:
            return datetime.fromtimestamp(x, timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    m = _TS.match(str(v).strip())
    if not m:
        return None
    y, mo, d, h, mi, s, frac, tz = m.groups()
    try:
        dt = datetime(int(y), int(mo), int(d), int(h or 0), int(mi or 0), int(s or 0),
                      int((frac or "0")[:6].ljust(6, "0")))
    except ValueError:
        return None
    if tz is None:
        return dt.astimezone() if naive_tz is None else dt.replace(tzinfo=naive_tz)
    if tz.upper() == "Z":
        return dt.replace(tzinfo=timezone.utc)
    t = tz[1:].replace(":", "")
    off = timedelta(hours=int(t[:2]), minutes=int(t[2:4] or 0))
    return dt.replace(tzinfo=timezone(off if tz[0] == "+" else -off))


def wall(ts, utc):
    """Aware datetime -> naive wall-clock time (local, or UTC)."""
    return (ts.astimezone(timezone.utc) if utc else ts.astimezone()).replace(tzinfo=None)


def parse_span(text):
    m = re.fullmatch(r"(\d+)\s*([mhdw])", str(text).strip().lower())
    if not m or int(m.group(1)) < 1:
        die("Bad span '%s'. Use a number plus m, h, d or w: 1m, 30m, 1h, 5h, 1d, 1w." % text)
    return timedelta(seconds=int(m.group(1)) * UNIT_SECONDS[m.group(2)])


def parse_window(text, now, utc):
    t = str(text).strip().lower()
    if t in ("", "all"):
        return None
    if t == "now":
        return now
    m = re.fullmatch(r"(\d+)\s*([mhdw])", t)
    if m:
        return now - timedelta(seconds=int(m.group(1)) * UNIT_SECONDS[m.group(2)])
    dt = parse_ts(text, timezone.utc if utc else None)
    if dt is None:
        die("Bad time '%s'. Use 30m, 6h, 7d, 4w, all, or a date such as 2026-12-01 or 2026-12-01T09:00." % text)
    return dt


def default_claude_dir():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def default_codex_dir():
    return os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex")


def show_path(p):
    p = str(p)
    home = os.path.expanduser("~")
    if home and home not in ("/", "") and (p == home or p.startswith(home + os.sep) or p.startswith(home + "/")):
        return "~" + p[len(home):]
    return p


def effective(v):
    """Cost in regular-input-token units (Claude prices)."""
    inp, cw, cr, out, _w5, w1 = v
    return inp + 1.25 * (cw - w1) + 2.0 * w1 + 0.1 * cr + 5.0 * out


def new_stats():
    return {"claude_files": 0, "codex_files": 0, "bad_lines": 0, "unreadable": 0, "zst_skipped": 0}


# ---------------------------------------------------------------- Claude Code

def read_claude(projects_dir, stats):
    """One record per API response. Streaming and replayed rows of one message
    share message.id; each field keeps its largest value, which also repairs rows
    whose counters were written as zero."""
    out = {}
    if not os.path.isdir(projects_dir):
        return out
    files = glob.glob(os.path.join(glob.escape(projects_dir), "**", "*.jsonl"), recursive=True)
    stats["claude_files"] += len(files)
    for path in files:
        try:
            fh = open(path, "r", encoding="utf-8", errors="replace")
        except OSError:
            stats["unreadable"] += 1
            continue
        with fh:
            for n, line in enumerate(fh):
                if '"usage"' not in line:
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    stats["bad_lines"] += 1
                    continue
                msg = d.get("message") if isinstance(d, dict) else None
                u = msg.get("usage") if isinstance(msg, dict) else None
                if not isinstance(u, dict):
                    continue
                model = msg.get("model") or "unknown"
                if model == "<synthetic>" or d.get("isApiErrorMessage"):
                    continue
                ts = parse_ts(d.get("timestamp"))
                if ts is None:
                    stats["bad_lines"] += 1
                    continue
                cc = u.get("cache_creation") if isinstance(u.get("cache_creation"), dict) else {}
                w5 = num(cc.get("ephemeral_5m_input_tokens"))
                w1 = num(cc.get("ephemeral_1h_input_tokens"))
                v = [num(u.get("input_tokens")), max(num(u.get("cache_creation_input_tokens")), w5 + w1),
                     num(u.get("cache_read_input_tokens")), num(u.get("output_tokens")), w5, w1]
                mid = msg.get("id")
                key = ("claude", mid) if mid else ("claude", path, n)
                old = out.get(key)
                if old is None:
                    rel = os.path.relpath(path, projects_dir).split(os.sep)[0]
                    out[key] = {"ts": ts, "tool": "claude", "model": model,
                                "project": d.get("cwd") or rel,
                                "session": d.get("sessionId") or os.path.splitext(os.path.basename(path))[0],
                                "v": v}
                else:
                    old["v"] = [max(a, b) for a, b in zip(old["v"], v)]
                    if ts < old["ts"]:
                        old["ts"] = ts
                    if old["model"] == "unknown":
                        old["model"] = model
    return out


# ---------------------------------------------------------------- Codex

def open_text(path, stats):
    if not path.endswith(".zst"):
        try:
            return open(path, "r", encoding="utf-8", errors="replace")
        except OSError:
            stats["unreadable"] += 1
            return None
    data = None
    try:
        from compression import zstd  # Python 3.14+
        with open(path, "rb") as f:
            data = zstd.decompress(f.read())
    except ImportError:
        try:
            import zstandard
            with open(path, "rb") as f:
                data = zstandard.ZstdDecompressor().stream_reader(f).read()
        except ImportError:
            exe = shutil.which("zstd")
            if exe:
                r = subprocess.run([exe, "-dc", path], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                if r.returncode == 0:
                    data = r.stdout
    except Exception:
        data = None
    if data is None:
        stats["zst_skipped"] += 1
        return None
    return io.StringIO(data.decode("utf-8", "replace"))


def usage5(obj):
    if not isinstance(obj, dict):
        return None
    i, c, o = num(obj.get("input_tokens")), num(obj.get("cached_input_tokens")), num(obj.get("output_tokens"))
    return (i, c, o, num(obj.get("reasoning_output_tokens")), num(obj.get("total_tokens")) or i + o)


def codex_files(home):
    files = []
    for sub in ("sessions", "archived_sessions"):
        base = os.path.join(home, sub)
        if os.path.isdir(base):
            for pat in ("rollout-*.jsonl", "rollout-*.jsonl.zst"):
                files += glob.glob(os.path.join(glob.escape(base), "**", pat), recursive=True)
    return sorted(set(files), key=lambda p: (os.path.basename(p), p))  # originals before later forks


def read_codex(home, stats, limits):
    """One record per model response. Codex input_tokens includes cached tokens,
    and output_tokens includes reasoning tokens. A repeated event (same running
    total) or a copy replayed into another file is counted once."""
    out = {}
    files = codex_files(home)
    stats["codex_files"] += len(files)
    for path in files:
        fh = open_text(path, stats)
        if fh is None:
            continue
        sid, cwd, model, prev = None, None, "unknown", None
        stem = os.path.basename(path).split(".")[0]
        with fh:
            for line in fh:
                if '"token_count"' not in line and '"session_meta"' not in line and '"turn_context"' not in line:
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    stats["bad_lines"] += 1
                    continue
                if not isinstance(d, dict):
                    continue
                p = d.get("payload") if isinstance(d.get("payload"), dict) else {}
                kind = d.get("type")
                if kind == "session_meta":
                    sid, cwd = p.get("id") or sid, p.get("cwd") or cwd
                    continue
                if kind == "turn_context":
                    model, cwd = p.get("model") or model, p.get("cwd") or cwd
                    continue
                if kind != "event_msg" or p.get("type") != "token_count":
                    continue
                ts = parse_ts(d.get("timestamp"))
                rl = p.get("rate_limits")
                if ts is not None and isinstance(rl, dict) and (limits.get("ts") is None or ts >= limits["ts"]):
                    limits.clear()
                    limits.update({"ts": ts, "rate_limits": rl})
                info = p.get("info")
                if not isinstance(info, dict):
                    continue
                tot, last = usage5(info.get("total_token_usage")), usage5(info.get("last_token_usage"))
                if tot is not None and tot == prev:
                    continue
                if last is not None:
                    u = last
                elif tot is not None:
                    u = tuple(max(0, a - b) for a, b in zip(tot, prev or (0, 0, 0, 0, 0)))
                else:
                    continue
                if tot is not None:
                    prev = tot
                if ts is None:
                    stats["bad_lines"] += 1
                    continue
                if not any(u):
                    continue
                key = ("codex", d.get("timestamp"), tot[4] if tot else None, u[4], u[0], u[2])
                if key in out:
                    continue
                inp, cached, outp = u[0], min(u[1], u[0]), u[2]
                out[key] = {"ts": ts, "tool": "codex", "model": model, "project": cwd or "unknown",
                            "session": sid or stem, "v": [inp - cached, 0, cached, outp, 0, 0]}
    return out


# ---------------------------------------------------------------- loading

def load(a, stats, limits):
    claude_projects = os.path.join(a.claude_dir, "projects")
    have_claude = os.path.isdir(claude_projects)
    have_codex = bool(codex_files(a.codex_dir)) or os.path.isdir(os.path.join(a.codex_dir, "sessions"))
    wanted_claude = a.tool in ("all", "claude")
    wanted_codex = a.tool in ("all", "codex")
    if not ((wanted_claude and have_claude) or (wanted_codex and have_codex)):
        where = []
        if wanted_claude:
            where.append("Claude Code logs at %s" % claude_projects)
        if wanted_codex:
            where.append("Codex logs at %s" % os.path.join(a.codex_dir, "sessions"))
        die("No %s. Run this on the computer where the tool runs, or pass --claude-dir / --codex-dir."
            % " or ".join(where))
    recs = []
    if wanted_claude:
        recs += list(read_claude(claude_projects, stats).values())
    if wanted_codex:
        recs += list(read_codex(a.codex_dir, stats, limits).values())
    return recs


def label(r, by):
    if by == "project":
        return show_path(r["project"])
    return str(r[by])


def print_table(head, rows, text_cols):
    table = [head] + rows
    widths = [max(len(r[i]) for r in table) for i in range(len(head))]
    for r in table:
        print("  ".join(c.ljust(widths[i]) if i < text_cols else c.rjust(widths[i]) for i, c in enumerate(r)))


def footer(a, stats, n):
    parts = []
    if a.tool in ("all", "claude"):
        parts.append("Claude Code %d log files" % stats["claude_files"])
    if a.tool in ("all", "codex"):
        parts.append("Codex %d log files" % stats["codex_files"])
    parts.append("%s requests" % format(n, ","))
    if stats["bad_lines"]:
        parts.append("%d unreadable lines skipped" % stats["bad_lines"])
    if stats["zst_skipped"]:
        parts.append("%d compressed Codex logs skipped (install zstd or the zstandard package)" % stats["zst_skipped"])
    return "; ".join(parts)


# ---------------------------------------------------------------- usage

def cmd_usage(argv):
    ap = common_parser("Token usage by time span.")
    ap.add_argument("--span", default="1h", help="1m, 30m, 1h, 5h, 1d, 1w or any N + m/h/d/w (default 1h)")
    ap.add_argument("--since", default="24h", help="30m, 6h, 7d, 4w, all, or a date/time (default 24h)")
    ap.add_argument("--until", help="end of the window, same formats (default now)")
    ap.add_argument("--by", choices=("project", "model", "session", "tool"), help="split each span by this")
    ap.add_argument("--project", help="only projects whose folder path contains this text")
    ap.add_argument("--model", help="only models whose name contains this text")
    ap.add_argument("--anchor", help="align spans to this moment, e.g. a plan reset time")
    ap.add_argument("--effective", action="store_true", help="add the cost-weighted 'effective' column (Claude)")
    ap.add_argument("--csv", action="store_true", help="CSV output, no total row")
    ap.add_argument("--utc", action="store_true", help="use UTC instead of local time")
    a = ap.parse_args(argv)
    now = datetime.now(timezone.utc)
    span = parse_span(a.span)
    since = parse_window(a.since, now, a.utc)
    until = parse_window(a.until, now, a.utc) if a.until else None
    anchor = DEFAULT_ANCHOR
    if a.anchor:
        at = parse_ts(a.anchor, timezone.utc if a.utc else None)
        if at is None:
            die("Bad --anchor '%s'. Use a date/time such as 2026-12-06T15:00." % a.anchor)
        anchor = wall(at, a.utc)
    stats = new_stats()
    recs = load(a, stats, {})
    rows = defaultdict(lambda: [0, 0, 0, 0, 0.0, 0, 0])  # 4 columns, effective, claude requests, requests
    codex_in_window = False
    for r in recs:
        if since is not None and r["ts"] < since:
            continue
        if until is not None and r["ts"] >= until:
            continue
        if a.project and a.project.lower() not in str(r["project"]).lower():
            continue
        if a.model and a.model.lower() not in str(r["model"]).lower():
            continue
        w = wall(r["ts"], a.utc)
        start = anchor + ((w - anchor) // span) * span
        row = rows[(start, label(r, a.by) if a.by else "")]
        for i in range(4):
            row[i] += r["v"][i]
        if r["tool"] == "claude":
            row[4] += effective(r["v"])
            row[5] += 1
        else:
            codex_in_window = True
        row[6] += 1

    fmt = "%Y-%m-%d" if span.total_seconds() % 86400 == 0 else "%Y-%m-%d %H:%M"
    head = ["span_start"] + ([a.by] if a.by else []) + list(COLUMNS) + ["total"] + \
        (["effective"] if a.effective else []) + ["requests"]
    out, grand = [], [0, 0, 0, 0, 0.0, 0, 0]
    for (start, group), v in sorted(rows.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        for i in range(7):
            grand[i] += v[i]
        out.append([start.strftime(fmt)] + ([group] if a.by else []) + v[:4] + [sum(v[:4])] +
                   ([int(round(v[4]))] if a.effective else []) + [v[6]])
    if a.csv:
        w = csv.writer(sys.stdout, lineterminator="\n")
        w.writerow(head)
        w.writerows(out)
        return 0
    total = ["TOTAL"] + ([""] if a.by else []) + grand[:4] + [sum(grand[:4])] + \
        ([int(round(grand[4]))] if a.effective else []) + [grand[6]]
    print_table(head, [[format(c, ",") if isinstance(c, int) else str(c) for c in r] for r in out + [total]],
                2 if a.by else 1)
    zone = "UTC" if a.utc else "local time"
    window = "since %s" % a.since + (" until %s" % a.until if a.until else "")
    print("\nspan %s, %s, %s; %s" % (a.span, window, zone, footer(a, stats, grand[6])))
    if a.effective and codex_in_window:
        print("effective covers Claude rows only; Codex prices differ by model.")
    if not out:
        print("No usage found in that window.")
    return 0


# ---------------------------------------------------------------- limits

def human(td):
    s = int(td.total_seconds())
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m = s // 60
    if d:
        return "%dd %dh" % (d, h)
    if h:
        return "%dh %dm" % (h, m)
    return "%dm" % m


def tail_json(path, chunk=262144):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - chunk))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return None
    for line in reversed(lines):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if isinstance(d, dict):
            return d
    return None


def window_row(name, pct, reset, minutes, now):
    row = {"window": name, "used_pct": pct, "window_minutes": minutes, "resets_at": None,
           "resets_at_local": None, "reset_passed": None}
    r = parse_ts(reset) if reset is not None else None
    if r is not None:
        row["resets_at"] = int(r.timestamp())
        row["resets_at_local"] = r.astimezone().isoformat(timespec="minutes")
        row["reset_passed"] = r <= now
    return row


def read_limits(claude_dir, codex_dir, now=None):
    """Latest plan-limit readings: {"claude": {...} or None, "codex": {...} or None}."""
    now = now or datetime.now(timezone.utc)
    res = {"claude": None, "codex": None}
    rec = tail_json(os.path.join(claude_dir, "token-budget-runner", "statusline.jsonl"))
    if rec:
        rows = []
        for name, minutes in (("five_hour", 300), ("seven_day", 10080)):
            if rec.get(name + "_pct") is not None:
                rows.append(window_row(name, rec.get(name + "_pct"), rec.get(name + "_resets_at"), minutes, now))
        if rec.get("spend_pct") is not None:
            rows.append(window_row("spend_limit", rec.get("spend_pct"), rec.get("spend_resets_at"), None, now))
        ts = parse_ts(rec.get("ts"))
        res["claude"] = {"read_at": ts.isoformat() if ts else None, "windows": rows,
                         "cost_usd": rec.get("cost_usd"), "session_id": rec.get("session_id"),
                         "spend_used_usd": rec.get("spend_used_usd"), "spend_limit_usd": rec.get("spend_limit_usd")}
    lim = {}
    stats = new_stats()
    read_codex(codex_dir, stats, lim)
    if lim:
        rl, ts = lim["rate_limits"], lim["ts"]
        rows = []
        for name in ("primary", "secondary"):
            w = rl.get(name)
            if not isinstance(w, dict):
                continue
            reset = w.get("resets_at")
            if reset is None and w.get("resets_in_seconds") is not None:
                reset = ts.timestamp() + float(w["resets_in_seconds"])
            rows.append(window_row(name, w.get("used_percent"), reset, w.get("window_minutes"), now))
        res["codex"] = {"read_at": ts.isoformat(), "windows": rows, "plan_type": rl.get("plan_type")}
    return res


def cmd_limits(argv):
    ap = common_parser("Latest plan usage readings and reset times.")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    now = datetime.now(timezone.utc)
    res = read_limits(a.claude_dir, a.codex_dir, now)
    if a.json:
        print(json.dumps(res, indent=2))
        return 0 if (res["claude"] or res["codex"]) else 1
    names = {"five_hour": "5-hour window", "seven_day": "weekly", "spend_limit": "spend limit",
             "primary": "primary", "secondary": "secondary"}
    for tool, title in (("claude", "Claude Code"), ("codex", "Codex")):
        r = res[tool]
        if not r:
            how = ("set up statusline_logger.py as your Claude Code status line" if tool == "claude"
                   else "no Codex session logs with rate limits found")
            print("%s: no plan-limit reading (%s)." % (title, how))
            continue
        read = parse_ts(r["read_at"])
        age = (" , read %s ago" % human(now - read)) if read else ""
        extra = (" (plan: %s)" % r["plan_type"]) if r.get("plan_type") else ""
        print("%s plan limits%s%s" % (title, extra, age.replace(" ,", ",")))
        for w in r["windows"]:
            nm = names.get(w["window"], w["window"])
            if w["window_minutes"] and w["window"] in ("primary", "secondary"):
                nm += " (%d min)" % int(w["window_minutes"])
            if w["resets_at"] is None:
                when = "reset time unknown"
            elif w["reset_passed"]:
                when = "reset at %s, already passed" % w["resets_at_local"]
            else:
                left = datetime.fromtimestamp(w["resets_at"], timezone.utc) - now
                when = "resets %s (in %s)" % (w["resets_at_local"], human(left))
            pct = "?" if w["used_pct"] is None else ("%.1f" % float(w["used_pct"])).rstrip("0").rstrip(".")
            print("  %-22s %6s%% used   %s" % (nm, pct, when))
        if r.get("cost_usd") is not None:
            print("  session cost (list price)  $%.2f" % float(r["cost_usd"]))
    return 0 if (res["claude"] or res["codex"]) else 1


# ---------------------------------------------------------------- session

def session_stats(recs):
    recs = sorted(recs, key=lambda r: r["ts"])
    ctx = [r["v"][0] + r["v"][1] + r["v"][2] for r in recs]
    outs = [r["v"][3] for r in recs]
    n = len(recs)
    k = min(n, 10)
    growth = max(0.0, (ctx[-1] - ctx[-k]) / float(k - 1)) if k > 1 else 0.0
    claude = [r for r in recs if r["tool"] == "claude"]
    raw = sum(ctx) + sum(outs)
    eff = sum(effective(r["v"]) for r in claude) if claude else None
    return {"requests": n, "first": recs[0]["ts"].isoformat(), "last": recs[-1]["ts"].isoformat(),
            "spent_tokens": raw, "spent_effective": None if eff is None else round(eff),
            "effective_per_token": None if not eff or not raw else round(eff / raw, 4),
            "context_first": ctx[0], "context_now": ctx[-1], "growth_per_request": round(growth, 1),
            "output_per_request": round(sum(outs[-k:]) / float(k), 1)}


def project_cost(context, growth, output, turns):
    """Tokens for the next `turns` requests: each re-reads the current context,
    which grows by `growth` per request, plus `output` new tokens."""
    return turns * context + growth * turns * (turns + 1) / 2.0 + turns * output


def pick_session(recs, tool, wanted):
    pool = [r for r in recs if r["tool"] == tool]
    if not pool:
        return None, []
    if wanted in (None, "", "current"):
        env = os.environ.get("CLAUDE_CODE_SESSION_ID") if tool == "claude" else None
        wanted = env if env and any(r["session"] == env for r in pool) else max(pool, key=lambda r: r["ts"])["session"]
    elif wanted == "latest":
        wanted = max(pool, key=lambda r: r["ts"])["session"]
    sel = [r for r in pool if str(r["session"]) == wanted]
    if not sel:
        sel = [r for r in pool if str(r["session"]).startswith(wanted)]
    return (sel[0]["session"] if sel else wanted), sel


def cmd_session(argv):
    ap = common_parser("Spend and context size of one session, for estimating.")
    ap.add_argument("--id", help="session id or its start; default: the current or most recent session")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    tool = "codex" if a.tool == "codex" else "claude"
    a.tool = tool
    stats = new_stats()
    recs = load(a, stats, {})
    sid, sel = pick_session(recs, tool, a.id)
    if not sel:
        die("No %s session found%s." % (tool, (" matching '%s'" % a.id) if a.id else ""), 1)
    s = session_stats(sel)
    s.update({"tool": tool, "session": sid, "project": show_path(sel[0]["project"]), "model": sel[-1]["model"]})
    s["next"] = {str(t): round(project_cost(s["context_now"], s["growth_per_request"], s["output_per_request"], t))
                 for t in (1, 5, 10, 20)}
    if a.json:
        print(json.dumps(s, indent=2))
        return 0
    f = lambda x: format(int(round(x)), ",")
    print("%s session %s (%s, %s)" % ("Claude Code" if tool == "claude" else "Codex", sid, s["project"], s["model"]))
    print("  requests     %d, %s -> %s" % (s["requests"], s["first"][:16], s["last"][:16]))
    eff = "" if s["spent_effective"] is None else " (effective %s)" % f(s["spent_effective"])
    print("  spent        %s tokens%s" % (f(s["spent_tokens"]), eff))
    print("  context      first %s, now %s; growth %s per request (last 10)" % (
        f(s["context_first"]), f(s["context_now"]), f(s["growth_per_request"])))
    print("  output       %s per request (last 10)" % f(s["output_per_request"]))
    print("  next requests  1: %s   5: %s   10: %s   20: %s tokens" % tuple(f(s["next"][k]) for k in ("1", "5", "10", "20")))
    return 0


# ---------------------------------------------------------------- main

def common_parser(desc):
    ap = argparse.ArgumentParser(description=desc)
    ap.add_argument("--tool", choices=("all", "claude", "codex"), default="all")
    ap.add_argument("--claude-dir", default=default_claude_dir(), help="Claude folder (default %(default)s)")
    ap.add_argument("--codex-dir", default=default_codex_dir(), help="Codex folder (default %(default)s)")
    return ap


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd = argv.pop(0) if argv and argv[0] in ("usage", "limits", "session") else "usage"
    return {"usage": cmd_usage, "limits": cmd_limits, "session": cmd_session}[cmd](argv)


if __name__ == "__main__":
    sys.exit(main())
