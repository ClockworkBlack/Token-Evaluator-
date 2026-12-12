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
  token_counter.py limits [--json] [--probe]        plan usage % and reset times; --probe takes a
                                                    fresh reading by sending one small request
  token_counter.py --span 1d --by effort            also --by model, project, session, tool
  token_counter.py session [--tool codex] [--id ID] [--json]
  token_counter.py session --spent                  the measured spend alone, on the last line
  token_counter.py steps [--id ID] [--agent main|ID|list|all] [--last N] [--json] [--chart F.html]
                                                    reading and cache request by request: input, cache
                                                    write, cache read, output, list-price cost, cache hit /
                                                    miss / compaction; --follow watches a live session
  token_counter.py import FILE.csv [--by model|date|both]   totals a Console or admin usage export (read only)
  token_counter.py sources [--json]                 every data source it can read here, and what it cannot reach
  token_counter.py rates [--save]                   price table against Claude Code's own cost figures;
                                                    learns the price of a model that is not in the table

Where the data comes from
  Claude Code  $CLAUDE_CONFIG_DIR or ~/.claude   projects/**/*.jsonl
  Codex        $CODEX_HOME or ~/.codex           sessions/**/rollout-*.jsonl[.zst], archived_sessions/
  Plan limits  Claude Code: token-budget-runner/statusline.jsonl in the Claude folder, written by
               statusline_logger.py or by `limits --probe`. Codex: the rate_limits in its session logs.

What the Claude Code totals cover
  Every request Claude Code logs as a row, counted once (streaming, replayed and forked copies are
  merged), plus the requests it does not log as rows but includes in its own cumulative totals
  (`cost-state` rows): the request that compacts a conversation, and small side requests of an
  interactive session. Those totals are written when a run ends, so a compaction in a session that is
  still running, or that was killed, is reported as "NOT included" until then.

Columns
  input        fresh input tokens (not served from cache)
  cache_write  input tokens written to the prompt cache (Claude only)
  cache_read   input tokens served from the cache
  output       output tokens (Codex output includes reasoning tokens)
  total        the sum of the four
  effective    Claude only: input + 1.25 x 5-minute cache writes + 2 x 1-hour cache writes
               + R x cache reads + 5 x output, i.e. cost in regular-input-token units of that model.
               R depends on the model: 0.1 for Haiku 5.5, 0.05 for Sonnet 5.5 and Opus 5.5,
               0.025 for Fable 5.2; 0.1 for a model not in the table (RATES).
  usd          with --cost: the list price of those tokens. Effective tokens of different models are
               not comparable (one Opus token costs 40 Haiku tokens); dollars are.

Spans follow your local wall clock (or UTC with --utc): 1d starts at midnight,
1w on Monday, and N-unit spans continue across day boundaries. --anchor aligns
spans to any moment, such as a plan reset time.
"""
import argparse
import time
import csv
import glob
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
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


# Per model id prefix: the price of a cached input token relative to a fresh one, and the list price of fresh
# input in USD per million tokens. On every row a 5-minute cache write costs 1.25x, a 1-hour write 2x and output
# 5x fresh input. All four rows reproduce Claude Code's own cost figure for real sessions to the last digit it
# prints (tests/live/limits/prices.json). Haiku 5.5 is priced higher above 100K-token prompts; that is not
# modelled. New models and price changes need no code change: `token_counter.py rates` fits each model's price
# from the cost Claude Code records in its own logs, and `rates --save` writes models that are missing or
# priced differently to rates.json in the data folder, which takes precedence over this table.
BUILTIN_RATES = (("claude-haiku-5-5", 0.1, 0.10), ("claude-sonnet-5-5", 0.05, 2.0), ("claude-opus-5-5", 0.05, 4.0),
                 ("claude-fable-5-2", 0.025, 8.0), ("claude-mythos-5-2", 0.025, 8.0))
RATES = BUILTIN_RATES
DEFAULT_READ_WEIGHT = 0.1


def data_dir(claude_dir=None):
    """Where the skill keeps its own records (readings, rates, history): $TBR_DATA_DIR, else
    <Claude folder>/token-budget-runner."""
    return os.environ.get("TBR_DATA_DIR") or os.environ.get("TBR_HOME") or os.path.join(claude_dir or default_claude_dir(), "token-budget-runner")


def rates_file():
    return os.path.join(data_dir(), "rates.json")


def load_rates():
    """RATES = rates.json rows (if any) ahead of the built-in table."""
    global RATES
    try:
        with open(rates_file(), "r", encoding="utf-8") as f:
            rows = json.load(f).get("models") or []
        extra = tuple((str(r["prefix"]), float(r["cache_read_weight"]), float(r["usd_per_million_input"]))
                      for r in rows if r.get("prefix") and r.get("usd_per_million_input"))
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        extra = ()
    names = set(e[0] for e in extra)
    RATES = extra + tuple(x for x in BUILTIN_RATES if x[0] not in names)
    return RATES


def rate(model):
    """(cache-read weight, USD per million fresh input tokens or None) for a model id."""
    m = str(model or "").lower()
    for prefix, read, price in RATES:
        if m.startswith(prefix):
            return read, price
    return DEFAULT_READ_WEIGHT, None


def effective(v, model=None):
    """Cost in regular-input-token units of that model (Claude prices)."""
    inp, cw, cr, out, _w5, w1 = v
    return inp + 1.25 * (cw - w1) + 2.0 * w1 + rate(model)[0] * cr + 5.0 * out


def list_usd(v, model):
    """List price in USD, or None for a model with no price on file."""
    price = rate(model)[1]
    return None if price is None else effective(v, model) * price / 1e6


def new_stats():
    return {"claude_files": 0, "codex_files": 0, "bad_lines": 0, "unreadable": 0, "zst_skipped": 0,
            "adjusted": 0, "adjusted_tokens": 0, "forks_unreconciled": 0, "open_compactions": {}}


# ---------------------------------------------------------------- Claude Code

CUM_KEYS = ("inputTokens", "cacheCreationInputTokens", "cacheReadInputTokens", "outputTokens",
            "cacheCreationEphemeral5mInputTokens", "cacheCreationEphemeral1hInputTokens")


def read_claude(projects_dir, stats):
    """One record per API response. Streaming and replayed rows of one message
    share message.id; each field keeps its largest value, which also repairs rows
    whose counters were written as zero. A response copied into a forked session's
    log is counted once and credited to the session that made the request.

    Claude Code does not log every request as a row: the request that compacts a
    conversation and small side requests of an interactive session are missing
    (measured on 2.1.337). It does write its own cumulative totals in `cost-state`
    rows, normally when a run ends. Where the latest of those exceeds the rows
    logged before it, the difference is added as an "unlogged" record."""
    out = {}
    groups = {}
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
        parts = os.path.relpath(path, projects_dir).split(os.sep)
        is_sub = "subagents" in parts[1:-1]
        gid = (parts[0], parts[parts.index("subagents", 1) - 1] if is_sub else os.path.splitext(parts[-1])[0])
        g = groups.setdefault(gid, {"keys": [], "cut": 0, "sub": [], "cum": None, "t_cut": None, "last_ts": None,
                                    "compacts": [], "pending": [], "copied": False})
        with fh:
            for n, line in enumerate(fh):
                if '"usage"' not in line:
                    if is_sub or ('"cost-state"' not in line and '"compact_boundary"' not in line):
                        continue
                    try:
                        d = json.loads(line)
                    except ValueError:
                        continue
                    if not isinstance(d, dict):
                        continue
                    if d.get("type") == "cost-state" and isinstance(d.get("modelUsage"), dict):
                        g["cum"], g["cut"], g["t_cut"] = d["modelUsage"], len(g["keys"]), g["last_ts"]
                        g["compacts"] += g["pending"]
                        g["pending"] = []
                    elif d.get("subtype") == "compact_boundary":
                        ts = parse_ts(d.get("timestamp"))
                        meta = d.get("compactMetadata") if isinstance(d.get("compactMetadata"), dict) else {}
                        if ts is not None:
                            g["pending"].append((ts, num(meta.get("preTokens"))))
                            g["last_ts"] = ts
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
                effort = d.get("effort") if isinstance(d.get("effort"), str) and d.get("effort") else "unknown"
                # A forked session (--resume --fork-session) starts with copies of the original session's
                # rows; they keep the original id in requestSessionId. Credit the request to that session.
                copied = bool(d.get("requestSessionId")) and d.get("requestSessionId") != d.get("sessionId")
                session = (d.get("requestSessionId") or d.get("sessionId")
                           or os.path.splitext(os.path.basename(path))[0])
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
                if is_sub:
                    g["sub"].append(key)
                else:
                    g["keys"].append(key)
                    g["copied"] = g["copied"] or copied
                    if g["last_ts"] is None or ts > g["last_ts"]:
                        g["last_ts"] = ts
                old = out.get(key)
                if old is None:
                    rel = os.path.relpath(path, projects_dir).split(os.sep)[0]
                    out[key] = {"ts": ts, "tool": "claude", "model": model,
                                "project": d.get("cwd") or rel,
                                "session": session, "copied": copied, "unlogged": False,
                                "effort": effort, "subagent": bool(d.get("isSidechain")), "v": v,
                                "agent": os.path.splitext(os.path.basename(path))[0] if is_sub else "main"}
                else:
                    if old["copied"] and not copied:  # the original row wins over a fork's copy
                        old["session"], old["copied"] = session, False
                    old["v"] = [max(a, b) for a, b in zip(old["v"], v)]
                    if ts < old["ts"]:
                        old["ts"] = ts
                    if old["model"] == "unknown":
                        old["model"] = model
                    if old["effort"] == "unknown":
                        old["effort"] = effort
    reconcile(out, groups, stats)
    return out


def reconcile(out, groups, stats):
    """Add what Claude Code's own cumulative totals (cost-state) hold beyond the logged rows."""
    holders = defaultdict(set)
    for gid, g in groups.items():
        for k in g["keys"]:
            holders[k].add(gid)
    for gid, g in sorted(groups.items()):
        if g["pending"]:  # compacted after the last cost-state row: its request is in no total yet
            n, pre = stats["open_compactions"].get(gid[1], (0, 0))
            stats["open_compactions"][gid[1]] = (n + len(g["pending"]), pre + sum(p for _t, p in g["pending"]))
        if g["cum"] is None:
            continue
        # A fork's totals include its parent's, so they cannot be compared with its own rows alone. Without
        # requestSessionId (older versions) the fork and its parent cannot be told apart: skip both.
        others = set(o for k in g["keys"] for o in holders[k] if o != gid)
        if g["copied"] or any(not groups[o]["copied"] for o in others):
            stats["forks_unreconciled"] += 1
            continue
        keys = set(g["keys"][:g["cut"]])
        if g["t_cut"] is not None:
            keys.update(k for k in g["sub"] if out[k]["ts"] <= g["t_cut"] + timedelta(seconds=2))
        logged, first = defaultdict(lambda: [0] * 6), None
        for k in keys:
            r = out[k]
            first = first or r
            for i in range(6):
                logged[r["model"]][i] += r["v"][i]
        cum = dict((m, [num(u.get(c)) for c in CUM_KEYS]) for m, u in g["cum"].items() if isinstance(u, dict))
        gaps = dict((m, [max(0, a - b) for a, b in zip(v, logged.get(m, [0] * 6))]) for m, v in cum.items())
        total = [max(0, sum(v[i] for v in cum.values()) - sum(v[i] for v in logged.values())) for i in range(6)]
        if [sum(v[i] for v in gaps.values()) for i in range(4)] != total[:4]:
            gaps = {"unknown": total}  # model names in cost-state differ from the rows: keep the total only
        when_all = g["compacts"] or [(g["t_cut"] or (first["ts"] if first else None), 1)]
        # Which model ran the conversation at each compaction: the model of the last main-thread row before it.
        main_rows = sorted((out[k]["ts"], out[k]["model"]) for k in keys if not out[k].get("subagent"))

        def model_at(t):
            prior = [m for ts, m in main_rows if t is not None and ts <= t]
            return prior[-1] if prior else None
        for model, gap in sorted(gaps.items()):
            # A model's unlogged usage belongs to the compactions it ran; spread it over all only when none match.
            when = [x for x in when_all if model_at(x[0]) == model] or when_all
            weight = float(sum(max(1, w) for _t, w in when))
            if not any(gap[:4]) or when[0][0] is None:
                continue
            gap[5] = min(gap[5], gap[1])
            gap[4] = min(gap[4], gap[1] - gap[5])
            left = list(gap)
            for j, (ts, w) in enumerate(when):
                part = left if j == len(when) - 1 else [int(x * max(1, w) / weight) for x in gap]
                left = [a - b for a, b in zip(left, part)]
                out[("claude-unlogged", gid, model, j)] = {
                    "ts": ts, "tool": "claude", "model": model, "project": first["project"] if first else gid[0],
                    "session": gid[1], "copied": False, "unlogged": True, "effort": "unknown", "subagent": False,
                    "v": part}
                stats["adjusted"] += 1
                stats["adjusted_tokens"] += sum(part[:4])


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
                            "session": sid or stem, "effort": "unknown", "subagent": False, "unlogged": False,
                            "v": [inp - cached, 0, cached, outp, 0, 0]}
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
    return "; ".join(parts) + "".join("\n" + x for x in notes(stats))


def notes(stats, session=None):
    """What the totals include beyond logged rows, and what they cannot include yet."""
    out = []
    if stats["adjusted"] and session is None:
        out.append("includes %s tokens in %d unlogged request rows (compaction and side requests), taken from "
                   "Claude Code's own totals in the logs; they count as requests."
                   % (format(stats["adjusted_tokens"], ","), stats["adjusted"]))
    opened = stats["open_compactions"]
    hit = [opened[session]] if session in opened else ([] if session else list(opened.values()))
    if hit:
        out.append("NOT included: %d compaction request(s), at least %s tokens read. Claude Code logs them only "
                   "in its totals, written when a run ends." % (sum(n for n, _p in hit), format(sum(p for _n, p in hit), ",")))
    if stats["forks_unreconciled"] and session is None:
        out.append("%d forked session(s) not checked against Claude Code's totals; any compaction inside them "
                   "is not counted." % stats["forks_unreconciled"])
    return out


# ---------------------------------------------------------------- usage

def cmd_usage(argv):
    ap = common_parser("Token usage by time span.")
    ap.add_argument("--span", default="1h", help="1m, 30m, 1h, 5h, 1d, 1w or any N + m/h/d/w (default 1h)")
    ap.add_argument("--since", default="24h", help="30m, 6h, 7d, 4w, all, or a date/time (default 24h)")
    ap.add_argument("--until", help="end of the window, same formats (default now)")
    ap.add_argument("--by", choices=("project", "model", "session", "tool", "effort"), help="split each span by this")
    ap.add_argument("--project", help="only projects whose folder path contains this text")
    ap.add_argument("--model", help="only models whose name contains this text")
    ap.add_argument("--anchor", help="align spans to this moment, e.g. a plan reset time")
    ap.add_argument("--effective", action="store_true", help="add the cost-weighted 'effective' column (Claude)")
    ap.add_argument("--cost", action="store_true", help="add the list price in USD (Claude models with a price on file)")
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
    rows = defaultdict(lambda: [0, 0, 0, 0, 0.0, 0, 0, 0.0])  # 4 columns, effective, claude requests, requests, usd
    codex_in_window, unpriced = False, 0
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
            row[4] += effective(r["v"], r["model"])
            row[5] += 1
            usd = list_usd(r["v"], r["model"])
            if usd is None:
                unpriced += 1
            else:
                row[7] += usd
        else:
            codex_in_window = True
            unpriced += 1
        row[6] += 1

    fmt = "%Y-%m-%d" if span.total_seconds() % 86400 == 0 else "%Y-%m-%d %H:%M"
    head = ["span_start"] + ([a.by] if a.by else []) + list(COLUMNS) + ["total"] + \
        (["effective"] if a.effective else []) + (["usd"] if a.cost else []) + ["requests"]
    out, grand = [], [0, 0, 0, 0, 0.0, 0, 0, 0.0]
    for (start, group), v in sorted(rows.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        for i in range(8):
            grand[i] += v[i]
        out.append([start.strftime(fmt)] + ([group] if a.by else []) + v[:4] + [sum(v[:4])] +
                   ([int(round(v[4]))] if a.effective else []) + (["%.4f" % v[7]] if a.cost else []) + [v[6]])
    if a.csv:
        w = csv.writer(sys.stdout, lineterminator="\n")
        w.writerow(head)
        w.writerows(out)
        return 0
    total = ["TOTAL"] + ([""] if a.by else []) + grand[:4] + [sum(grand[:4])] + \
        ([int(round(grand[4]))] if a.effective else []) + (["%.4f" % grand[7]] if a.cost else []) + [grand[6]]
    print_table(head, [[format(c, ",") if isinstance(c, int) else str(c) for c in r] for r in out + [total]],
                2 if a.by else 1)
    zone = "UTC" if a.utc else "local time"
    window = "since %s" % a.since + (" until %s" % a.until if a.until else "")
    print("\nspan %s, %s, %s; %s" % (a.span, window, zone, footer(a, stats, grand[6])))
    if a.effective and codex_in_window:
        print("effective covers Claude rows only; Codex prices differ by model.")
    if a.effective and not a.by == "model" and len(set(r["model"] for r in recs if r["tool"] == "claude")) > 1:
        print("effective adds up tokens of models with different prices; use --cost, or --by model, to compare.")
    if a.cost:
        print("usd is the list price from the table in this script (RATES)%s." % (
            "; %d request(s) on models with no price there are not in it" % unpriced if unpriced else ""))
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
    rec = tail_json(os.path.join(data_dir(claude_dir), "statusline.jsonl"))
    if rec:
        rows = []
        known = (("five_hour", 300), ("seven_day", 10080))
        other = sorted(k[:-4] for k in rec if k.endswith("_pct") and k[:-4] not in ("five_hour", "seven_day", "spend", "context"))
        for name, minutes in known + tuple((n, None) for n in other):
            if rec.get(name + "_pct") is not None:
                rows.append(window_row(name, rec.get(name + "_pct"), rec.get(name + "_resets_at"), minutes, now))
        if rec.get("spend_pct") is not None:
            rows.append(window_row("spend_limit", rec.get("spend_pct"), rec.get("spend_resets_at"), None, now))
        ts = parse_ts(rec.get("ts"))
        res["claude"] = {"read_at": ts.isoformat() if ts else None, "windows": rows,
                         "source": rec.get("source") or "status line", "effort": rec.get("effort"),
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


def reading_record(info, source):
    """A plan reading (one line of statusline.jsonl) from the rate_limit_info of a Claude Code event stream.
    Every window reported is kept under its own name, so a new or renamed window needs no code change."""
    rec = {"source": source, "status": info.get("status"), "ts": datetime.now().astimezone().isoformat(timespec="milliseconds")}
    for k, name in (("overageStatus", "overage_status"), ("isUsingOverage", "using_overage"), ("rateLimitType", "limit_type")):
        if info.get(k) is not None:
            rec[name] = info[k]
    windows = info.get("unifiedWindows") if isinstance(info.get("unifiedWindows"), dict) else {}
    for name, w in windows.items():
        if isinstance(w, dict) and w.get("utilization") is not None:
            rec[name + "_pct"] = round(float(w["utilization"]) * 100.0, 4)
            if w.get("resetsAt") is not None:
                rec[name + "_resets_at"] = w["resetsAt"]
            if w.get("status") is not None:
                rec[name + "_status"] = w["status"]
    # newer Claude Code: one window per event, reported at the top level (rateLimitType + utilization + resetsAt)
    top = info.get("rateLimitType")
    if top and info.get("utilization") is not None and (top + "_pct") not in rec:
        try:
            rec[top + "_pct"] = round(float(info["utilization"]) * 100.0, 4)
            if info.get("resetsAt") is not None:
                rec[top + "_resets_at"] = info["resetsAt"]
            if info.get("status") is not None:
                rec[top + "_status"] = info["status"]
        except (TypeError, ValueError):
            pass
    return rec


def probe(claude_dir, model="haiku"):
    """A fresh plan reading without the status line: send one small request through Claude Code and
    record the plan limits it reports for it (the `rate_limit_event` of its event stream)."""
    exe = shutil.which("claude")
    if not exe:
        die("`claude` is not on PATH, so no reading can be taken here.", 1)
    try:
        r = subprocess.run([exe, "-p", "Reply with exactly: OK", "--model", model, "--tools", "",
                            "--output-format", "stream-json", "--verbose"], cwd=tempfile.gettempdir(),
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=150)
    except (OSError, subprocess.TimeoutExpired) as e:
        die("Could not run Claude Code for a reading (%s)." % e, 1)
    info = None
    for line in r.stdout.decode("utf-8", "replace").splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if isinstance(d, dict) and d.get("type") == "rate_limit_event" and isinstance(d.get("rate_limit_info"), dict):
            info = d["rate_limit_info"]
    if info is None:
        die("Claude Code reported no plan limits for the request. It reports them for subscription sign-ins "
            "(Pro, Max, Team); with an API key there is no plan window to read.", 1)
    rec = reading_record(info, "probe")
    windows = info.get("unifiedWindows") if isinstance(info.get("unifiedWindows"), dict) else {}
    if not windows and info.get("rateLimitType") and info.get("resetsAt") is not None and info.get("utilization") is None:
        die("Claude Code reported a %s reset time but no percentage; nothing recorded." % info.get("rateLimitType"), 1)
    folder = data_dir(claude_dir)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "statusline.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")
    return rec


def cmd_limits(argv):
    ap = common_parser("Latest plan usage readings and reset times.")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--probe", action="store_true",
                    help="take a fresh Claude Code reading now; costs one small request (Haiku)")
    a = ap.parse_args(argv)
    if a.probe:
        probe(a.claude_dir)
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
            how = ("run `limits --probe`, or set up statusline_logger.py as your Claude Code status line" if tool == "claude"
                   else "no Codex session logs with rate limits found")
            print("%s: no plan-limit reading (%s)." % (title, how))
            continue
        read = parse_ts(r["read_at"])
        age = (" , read %s ago" % human(now - read)) if read else ""
        extra = (" (plan: %s)" % r["plan_type"]) if r.get("plan_type") else ""
        if r.get("source"):
            extra += " (from the %s)" % r["source"]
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
    """Spend covers every request of the session. Context, growth and output per request describe the
    main conversation only: a subagent's context is its own and says nothing about the next request."""
    recs = sorted(recs, key=lambda r: r["ts"])
    main = [r for r in recs if not r.get("subagent") and not r.get("unlogged")] or recs
    ctx = [r["v"][0] + r["v"][1] + r["v"][2] for r in main]
    outs = [r["v"][3] for r in main]
    k = min(len(main), 10)
    growth = max(0.0, (ctx[-1] - ctx[-k]) / float(k - 1)) if k > 1 else 0.0
    claude = [r for r in recs if r["tool"] == "claude"]
    raw = sum(sum(r["v"][:4]) for r in recs)
    eff = sum(effective(r["v"], r["model"]) for r in claude) if claude else None
    usd = [list_usd(r["v"], r["model"]) for r in claude]
    return {"requests": len(recs), "first": recs[0]["ts"].isoformat(), "last": recs[-1]["ts"].isoformat(),
            "main_requests": len(main), "subagent_requests": sum(1 for r in recs if r.get("subagent")),
            "unlogged_rows": sum(1 for r in recs if r.get("unlogged")),
            "models": sorted(set(r["model"] for r in recs)), "main_model": main[-1]["model"],
            "efforts": sorted(set(r.get("effort", "unknown") for r in recs if not r.get("unlogged"))),
            "spent_tokens": raw, "spent_effective": None if eff is None else round(eff),
            "effective_per_token": None if not eff or not raw else round(eff / raw, 4),
            "spent_usd": round(sum(usd), 4) if usd and None not in usd else None,
            "read_weight": rate(main[-1]["model"])[0] if main[-1]["tool"] == "claude" else DEFAULT_READ_WEIGHT,
            "context_first": ctx[0], "context_now": ctx[-1], "growth_per_request": round(growth, 1),
            "output_per_request": round(sum(outs[-k:]) / float(k), 1)}


# Characters per output token, measured on Claude Code 2.1.337 logs (text-only replies of 20 tokens or more;
# 133 replies, 6 December 2026). Output tokens include any thinking done before the reply, so these figures give
# more tokens than the visible text alone: the safe side for an estimate. Used where no logs exist (Claude apps).
BUILTIN_CHARS_PER_TOKEN = {"value": 2.78, "by_model": {"claude-haiku-5-5": 2.815, "claude-sonnet-5-5": 2.695,
                                                       "claude-opus-5-5": 2.58, "claude-fable-5-2": 3.111},
                           "source": "built in: 133 text-only replies measured on 2026-12-06"}


# Characters per INPUT token (prompts, context, files read), MEASURED on 47 samples on the current tokenizer (branch
# magical-ritchie; "updates in repo/Update 1b/unmerged-branches.md"): JSON 2.02, prose 2.68, about 2.2 overall. The
# reply-text rate above (2.78) is for output and undercounts input by about a fifth; dense prompts run lower still
# (a 183 kB ladder prompt was 1.45). Correction applied 2026-12-11 (Update 1b corrections.md item 10, Update 3).
BUILTIN_INPUT_CHARS_PER_TOKEN = {"value": 2.2, "json": 2.02, "prose": 2.68,
                                 "source": "built in: 47 input samples on the current tokenizer"}


def chars_per_token(claude_dir=None, min_replies=20):
    """Characters of reply text per output token, measured from this machine's logs (text-only replies, each
    message's rows merged); the built-in measurement when there are too few."""
    proj = os.path.join(claude_dir or default_claude_dir(), "projects")
    msgs = {}
    for path in glob.glob(os.path.join(glob.escape(proj), "**", "*.jsonl"), recursive=True):
        try:
            fh = open(path, "r", encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                if '"assistant"' not in line:
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                m = d.get("message") if isinstance(d, dict) else None
                if d.get("type") != "assistant" or not isinstance(m, dict) or not m.get("id"):
                    continue
                e = msgs.setdefault(m["id"], {"model": m.get("model"), "types": set(), "chars": 0, "out": 0})
                for b in m.get("content") or []:
                    if isinstance(b, dict):
                        e["types"].add(b.get("type"))
                        e["chars"] += len(b.get("text") or "") if b.get("type") == "text" else 0
                e["out"] = max(e["out"], num((m.get("usage") or {}).get("output_tokens")))
    per = defaultdict(lambda: [0, 0, 0])
    for e in msgs.values():
        if e["types"] == {"text"} and e["out"] >= 20:
            p = per[e["model"]]
            p[0] += e["chars"]
            p[1] += e["out"]
            p[2] += 1
    n = sum(p[2] for p in per.values())
    if n < min_replies:
        return dict(BUILTIN_CHARS_PER_TOKEN)
    return {"value": round(sum(p[0] for p in per.values()) / float(sum(p[1] for p in per.values())), 3),
            "by_model": dict((k, round(p[0] / float(p[1]), 3)) for k, p in per.items() if p[2] >= 3),
            "source": "measured on %d text-only replies in this machine's logs" % n}


def cmd_textrate(argv):
    ap = common_parser("Characters of reply text per output token, measured from the logs (for text-only estimates).")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    c = chars_per_token(a.claude_dir)
    if a.json:
        print(json.dumps(c, indent=1))
        return 0
    print("Characters per output token: %.2f (%s)" % (c["value"], c["source"]))
    for k, v in sorted(c["by_model"].items()):
        print("  %-24s %.2f" % (k, v))
    print("Output tokens include thinking, so text divided by these gives a high (safe) token estimate.")
    return 0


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
    ap.add_argument("--spent", action="store_true", help="print the measured spend only, as the last line")
    a = ap.parse_args(argv)
    tool = "codex" if a.tool == "codex" else "claude"
    a.tool = tool
    stats = new_stats()
    recs = load(a, stats, {})
    sid, sel = pick_session(recs, tool, a.id)
    if not sel:
        die("No %s session found%s." % (tool, (" matching '%s'" % a.id) if a.id else ""), 1)
    s = session_stats(sel)
    main = [r for r in sorted(sel, key=lambda r: r["ts"]) if not r.get("subagent") and not r.get("unlogged")] or sel
    s.update({"tool": tool, "session": sid, "project": show_path(sel[0]["project"]), "model": main[-1]["model"],
              "notes": notes(stats, sid)})
    # What a new session in this project really starts at: the first request of the project's other sessions
    # (tools, system prompt, CLAUDE.md and memory all included), not a built-in guess. Needs two other sessions.
    by_sid = {}
    for r in recs:
        if r["tool"] == tool and r["session"] != sid and r["project"] == sel[0]["project"] and not r.get("subagent") and not r.get("unlogged"):
            by_sid.setdefault(r["session"], []).append(r)
    firsts = sorted(x for x in (sum(min(rs, key=lambda r: r["ts"])["v"][:3]) for rs in by_sid.values()) if x <= 120000)  # larger: a resume
    s["project_start"] = firsts[len(firsts) // 2] if len(firsts) >= 2 else None
    s["project_start_sessions"] = len(firsts)
    s["next"] = {str(t): round(project_cost(s["context_now"], s["growth_per_request"], s["output_per_request"], t))
                 for t in (1, 5, 10, 20)}
    if a.json:
        print(json.dumps(s, indent=2))
        return 0
    f = lambda x: format(int(round(x)), ",")
    eff = "" if s["spent_effective"] is None else " (effective %s)" % f(s["spent_effective"])
    usd = "" if s.get("spent_usd") is None else "; list price $%.2f" % s["spent_usd"]
    if a.spent:
        for line in s["notes"]:
            print(line)
        # The request that reads this line is not in it yet: say what one more request costs.
        print("MEASURED (%s log, session %s): spent %s tokens%s%s; %d requests so far, each further one about %s more" % (
            "Claude Code" if tool == "claude" else "Codex", str(sid)[:8], f(s["spent_tokens"]), eff, usd, s["requests"],
            f(s["next"]["1"])))
        return 0
    print("%s session %s (%s, %s)" % ("Claude Code" if tool == "claude" else "Codex", sid, s["project"], s["model"]))
    parts = ["%d" % s["requests"]]
    if s["subagent_requests"] or s["unlogged_rows"]:
        parts.append("(main %d, subagents %d, unlogged rows %d)" % (
            s["main_requests"], s["subagent_requests"], s["unlogged_rows"]))
    print("  requests     %s, %s -> %s" % (" ".join(parts), s["first"][:16], s["last"][:16]))
    if tool == "claude":
        print("  ran as       models %s; effort %s" % (", ".join(s["models"]), ", ".join(s["efforts"])))
    print("  spent        %s tokens%s%s" % (f(s["spent_tokens"]), eff, usd))
    print("  context      first %s, now %s; growth %s per request (last 10)" % (
        f(s["context_first"]), f(s["context_now"]), f(s["growth_per_request"])))
    print("  output       %s per request (last 10)" % f(s["output_per_request"]))
    print("  next requests  1: %s   5: %s   10: %s   20: %s tokens" % tuple(f(s["next"][k]) for k in ("1", "5", "10", "20")))
    for line in s["notes"]:
        print("  " + line)
    return 0


# ---------------------------------------------------------------- steps (reading and cache, request by request)

STEP_KINDS = ("input", "cache_write", "cache_read", "output")


def step_costs(v, model):
    """USD by kind for one request at list price: input, cache write (5-minute and 1-hour rates), cache read, output.
    None when the model has no price on file."""
    read_w, price = rate(model)
    if price is None:
        return None
    inp, cw, cr, out, _w5, w1 = v
    return {"input": inp * price / 1e6, "cache_write": (1.25 * (cw - w1) + 2.0 * w1) * price / 1e6,
            "cache_read": read_w * cr * price / 1e6, "output": 5.0 * out * price / 1e6}


def step_rows(recs):
    """One row per request of one conversation (a main thread or one subagent), in time order, with the cache check:
    each request re-sends the conversation, so its cache read should equal the last request's cache read + cache write.
    Much less means the cache was missed and that part was written again (a pause longer than the cache lifetime, or a
    changed prompt); a smaller context overall means a compaction or a restart."""
    rows, prev = [], None
    for i, r in enumerate(sorted(recs, key=lambda x: x["ts"])):
        inp, cw, cr, out, w5, w1 = r["v"]
        ctx = inp + cw + cr
        c = step_costs(r["v"], r["model"])
        row = {"n": i + 1, "ts": r["ts"].isoformat(), "model": r["model"], "input": int(inp), "cache_write": int(cw),
               "cache_write_1h": int(w1), "cache_read": int(cr), "output": int(out), "context": int(ctx),
               "usd": None if c is None else {k: round(x, 6) for k, x in c.items()},
               "reading_usd": None if c is None else round(c["input"] + c["cache_write"] + c["cache_read"], 6),
               "gap_minutes": None, "expected_read": None, "check": "start", "extra_usd": 0.0}
        if prev is None:
            row["note"] = "start: the prompt is written to the cache"
        else:
            gap = (r["ts"] - prev["ts_obj"]).total_seconds() / 60.0
            exp = prev["cache_read"] + prev["cache_write"]
            row["gap_minutes"], row["expected_read"] = round(gap, 1), int(exp)
            if ctx < 0.7 * prev["context"]:
                row["check"], row["note"] = "compacted", "context shrank from %s to %s: compacted or restarted" % (
                    format(prev["context"], ","), format(int(ctx), ","))
            elif exp >= 2048 and cr < 0.5 * exp:
                row["check"] = "miss"
                rewritten = max(0.0, min(cw, exp - cr))
                read_w, price = rate(r["model"])
                if price is not None:
                    row["extra_usd"] = round(rewritten * (2.0 if w1 >= cw - w1 else 1.25) * price / 1e6 - rewritten * read_w * price / 1e6, 6)
                why = ("after a %.0f-minute pause (longer than the cache lifetime)" % gap) if gap >= 5 else "with no long pause: the prompt changed (model, tools or settings)"
                row["note"] = "cache MISS %s: %s tokens written again%s" % (why, format(int(rewritten), ","),
                                                                           "" if not row["extra_usd"] else ", about $%.4f extra" % row["extra_usd"])
            else:
                row["check"] = "hit"
                row["note"] = "cache hit: %s of %s re-read, %s new" % (format(int(cr), ","), format(int(exp), ","), format(int(cw), ","))
        row["ts_obj"] = r["ts"]
        rows.append(row)
        prev = row
    for row in rows:
        row.pop("ts_obj", None)
    return rows


def step_summary(rows):
    tot = {k: sum(r[k] for r in rows) for k in STEP_KINDS}
    priced = [r for r in rows if r["usd"]]
    usd = {k: round(sum(r["usd"][k] for r in priced), 6) for k in STEP_KINDS} if priced else None
    s = {"requests": len(rows), "tokens": tot, "usd": usd,
         "usd_total": round(sum(usd.values()), 6) if usd else None,
         "reading_share": round((usd["input"] + usd["cache_write"] + usd["cache_read"]) / sum(usd.values()), 4) if usd and sum(usd.values()) else None,
         "hits": sum(r["check"] == "hit" for r in rows), "misses": sum(r["check"] == "miss" for r in rows),
         "compactions": sum(r["check"] == "compacted" for r in rows),
         "miss_extra_usd": round(sum(r["extra_usd"] for r in rows), 6),
         "context_first": rows[0]["context"] if rows else 0, "context_peak": max([r["context"] for r in rows] or [0]),
         "new_per_request": round(sum(r["cache_write"] for r in rows[1:]) / float(max(1, len(rows) - 1)), 1)}
    if priced:  # what the cache reads would have cost at the full input price
        full = sum(r["cache_read"] * (rate(r["model"])[1] or 0) / 1e6 for r in priced)
        s["cache_read_saving_usd"] = round(full - usd["cache_read"], 6)
    return s


def print_steps(title, rows, summ, last=None, header=True):
    f = lambda x: format(int(x), ",")
    show = rows[-last:] if last else rows
    if header:
        print(title)
        print("  %4s %5s %-10s %8s %11s %11s %8s %10s %10s %10s  %s" % (
            "#", "time", "model", "input", "cache write", "cache read", "output", "context", "reading $", "writing $", "check"))
    for r in show:
        m = r["model"].replace("claude-", "")[:10]
        rd = "-" if r["reading_usd"] is None else "%.4f" % r["reading_usd"]
        wr = "-" if r["usd"] is None else "%.4f" % r["usd"]["output"]
        print("  %4d %5s %-10s %8s %11s %11s %8s %10s %10s %10s  %s" % (
            r["n"], r["ts"][11:16], m, f(r["input"]), f(r["cache_write"]), f(r["cache_read"]), f(r["output"]),
            f(r["context"]), rd, wr, r["note"]))
    if summ is None:
        return
    t, u = summ["tokens"], summ["usd"]
    if u:
        print("  totals  input %s ($%.4f), cache write %s ($%.4f), cache read %s ($%.4f), output %s ($%.4f); $%.4f in all, %.0f%% of it reading" % (
            f(t["input"]), u["input"], f(t["cache_write"]), u["cache_write"], f(t["cache_read"]), u["cache_read"],
            f(t["output"]), u["output"], summ["usd_total"], 100 * (summ["reading_share"] or 0)))
        print("  cache   %d hits, %d misses (about $%.4f extra), %d compactions; the cache reads saved $%.4f against the full input price" % (
            summ["hits"], summ["misses"], summ["miss_extra_usd"], summ["compactions"], summ.get("cache_read_saving_usd") or 0))
    else:
        print("  totals  input %s, cache write %s, cache read %s, output %s (no list price on file for this model)" % (
            f(t["input"]), f(t["cache_write"]), f(t["cache_read"]), f(t["output"])))
    print("  context first %s, peak %s; about %s new tokens written to the cache per request" % (
        f(summ["context_first"]), f(summ["context_peak"]), f(summ["new_per_request"])))


def steps_chart(path, title, rows):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import charts
    size = max(1, -(-len(rows) // 50))  # a long conversation is drawn in about 50 groups of requests
    if size > 1:
        grouped = []
        for i in range(0, len(rows), size):
            part = rows[i:i + size]
            g = {"n": "%d-%d" % (part[0]["n"], part[-1]["n"]), "check": "miss" if any(r["check"] == "miss" for r in part) else "hit"}
            for k in STEP_KINDS:
                g[k] = sum(r[k] for r in part)
            g["usd"] = {k: sum(r["usd"][k] for r in part if r["usd"]) for k in STEP_KINDS} if any(r["usd"] for r in part) else None
            grouped.append(g)
        rows = grouped
    data = []
    for r in rows:
        if r["usd"]:
            for k, nm in (("cache_read", "cache read"), ("cache_write", "cache write"), ("input", "input"), ("output", "output")):
                data.append({"x": str(r["n"]), "series": nm, "y": round(r["usd"][k], 6)})
    cards = []
    if data:
        prim, _, _ = charts.build_custom({"kind": "stacked_bar", "unit": "$", "x": "x", "y": "y", "series": "series"}, {"rows": data})
        tk = "List-price cost of each request, split into reading (cache read, cache write, input) and writing (output)."
        cards.append(charts.card("steps:cost", "Cost of each request by token kind", prim, tk, title, tk, "MEASURED", ""))
    tok = [{"x": str(r["n"]), "y": max(1, r[k]), "series": nm, "slot": i, "flag": r["check"] == "miss" and k == "cache_write",
            "tip": "request%s %s: %s %s%s" % ("s" if size > 1 else "", r["n"], format(r[k], ","), nm, " (cache miss)" if r["check"] == "miss" else "")}
           for r in rows for i, (k, nm) in enumerate((("cache_read", "cache read"), ("cache_write", "cache write"), ("input", "input"), ("output", "output")))]
    prim, _, _ = charts.build_custom({"kind": "multi_line", "unit": "tokens", "log": True, "x": "x", "y": "y", "series": "series", "slot": "slot",
                                      "flag": "flag", "tip": "tip"}, {"rows": tok})
    tk = "Tokens of each kind on every request. Cache read grows as the conversation grows; a red square marks a cache miss, where part of it was written again."
    cards.append(charts.card("steps:tokens", "Tokens of each request by kind", prim, tk, title, tk, "MEASURED", ""))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(charts.page(title, '<div style="max-width:820px">%s</div>' % "".join(cards),
                             ("Request by request" if size == 1 else "In groups of %d requests (x axis = request numbers)" % size)
                             + ", from Claude Code's own log. Prices are list prices."))


def cmd_steps(argv):
    ap = common_parser("Reading and cache, request by request: input, cache writes, cache reads and output of every request "
                       "in one conversation, with list-price cost and a cache check (hit, miss, compaction).")
    ap.add_argument("--id", help="session id or its start; default: the current or most recent session")
    ap.add_argument("--agent", default="main",
                    help="'main' (default), a subagent id or its start, 'list' to list the session's agents, or 'all'")
    ap.add_argument("--last", type=int, help="print only the last N requests (totals still cover all)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--chart", metavar="FILE.html", help="also write a chart page of the requests")
    ap.add_argument("--follow", action="store_true", help="keep watching the log and print each new request as it arrives")
    ap.add_argument("--interval", type=float, default=10.0, help="seconds between log reads with --follow (default 10)")
    ap.add_argument("--for", dest="duration", type=float, help="with --follow: stop after this many minutes")
    a = ap.parse_args(argv)
    a.tool = "claude"

    def select():
        recs = [r for r in load(a, new_stats(), {}) if not r.get("unlogged")]
        sid, sel = pick_session(recs, "claude", a.id)
        return sid, sel

    sid, sel = select()
    if not sel:
        die("No Claude Code session found%s." % ((" matching '%s'" % a.id) if a.id else ""), 1)
    agents = {}
    for r in sel:
        agents.setdefault(r.get("agent", "main"), []).append(r)
    if a.agent == "list":
        for ag, rs in sorted(agents.items(), key=lambda kv: (kv[0] != "main", min(x["ts"] for x in kv[1]))):
            summ = step_summary(step_rows(rs))
            print("%-30s %4d requests  %s -> %s  %s" % (ag, len(rs), min(x["ts"] for x in rs).isoformat()[:16],
                                                       max(x["ts"] for x in rs).isoformat()[11:16],
                                                       "" if summ["usd_total"] is None else "$%.4f, %d cache misses" % (summ["usd_total"], summ["misses"])))
        return 0
    if a.agent == "all":
        wanted = sorted(agents, key=lambda ag: (ag != "main", min(x["ts"] for x in agents[ag])))
    else:
        wanted = [ag for ag in agents if ag == a.agent or ag.startswith(a.agent) or ag.startswith("agent-" + a.agent)]
        if not wanted:
            die("No conversation '%s' in session %s; --agent list shows them." % (a.agent, sid), 1)
        wanted = wanted[:1]
    out = {}
    for ag in wanted:
        rows = step_rows(agents[ag])
        out[ag] = {"rows": rows, "summary": step_summary(rows)}
    if a.json:
        print(json.dumps({"session": sid, "conversations": out}, indent=1))
    else:
        for ag in wanted:
            print_steps("Claude Code session %s, %s: %d requests (MEASURED from the log; list prices)" % (
                str(sid)[:8], "main conversation" if ag == "main" else "subagent " + ag, len(out[ag]["rows"])),
                out[ag]["rows"], out[ag]["summary"], a.last)
    if a.chart:
        ag = wanted[0]
        steps_chart(a.chart, "Session %s, %s: reading and cache by request" % (str(sid)[:8], ag), out[ag]["rows"])
        if not a.json:
            print("chart: %s" % a.chart)
    if not a.follow:
        return 0
    ag = wanted[0]
    seen = len(out[ag]["rows"])
    stop = time.time() + 60 * a.duration if a.duration else None
    print("following %s (every %gs; Ctrl-C to stop)" % ("main conversation" if ag == "main" else ag, a.interval))
    try:
        while stop is None or time.time() < stop:
            time.sleep(a.interval)
            _, sel = select()
            rows = step_rows([r for r in sel if r.get("agent", "main") == ag])
            if len(rows) > seen:
                print_steps("", rows[seen:], None, header=False)
                sys.stdout.flush()
                seen = len(rows)
    except KeyboardInterrupt:
        pass
    return 0


# ---------------------------------------------------------------- rates

def session_costs(claude_dir):
    """Claude Code's own cumulative figures, per model, from the last cost row of each session log:
    [(model, [input, cache_write, cache_read, output, write_5m, write_1h], cost USD, context window, max output)]."""
    out = []
    for path in glob.glob(os.path.join(glob.escape(os.path.join(claude_dir, "projects")), "*", "*.jsonl")):
        last = None
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    if "modelUsage" not in line:
                        continue
                    try:
                        d = json.loads(line)
                    except ValueError:
                        continue
                    mu = d.get("modelUsage") or (d.get("costState") or {}).get("modelUsage") or (d.get("state") or {}).get("modelUsage")
                    if isinstance(mu, dict) and mu:
                        last = mu
        except OSError:
            continue
        for model, u in (last or {}).items():
            if not isinstance(u, dict) or u.get("costUSD") is None:
                continue
            cw = int(num(u.get("cacheCreationInputTokens")))
            w5, w1 = u.get("cacheCreationEphemeral5mInputTokens"), u.get("cacheCreationEphemeral1hInputTokens")
            if w5 is None and w1 is None:
                w5, w1 = cw, 0
            v = [int(num(u.get("inputTokens"))), cw, int(num(u.get("cacheReadInputTokens"))), int(num(u.get("outputTokens"))),
                 int(num(w5)), int(num(w1))]
            out.append((model, v, float(u["costUSD"]), u.get("contextWindow"), u.get("maxOutputTokens")))
    return out


def sig(x, n=4):
    return float("%.*g" % (n, x)) if x else 0.0


def fit_rates(rows):
    """Per model, the price that reproduces Claude Code's cost figures, assuming the usual structure (5-minute
    write 1.25x, 1-hour write 2x, output 5x fresh input; cache reads a model-specific fraction).
    Least squares on cost = p * (input + 1.25 w5 + 2 w1 + 5 output) + q * cache_read; read weight = q / p."""
    per = defaultdict(list)
    for model, v, usd, _cw, _mo in rows:
        if usd > 0:
            per[model].append((v[0] + 1.25 * v[4] + 2.0 * v[5] + 5.0 * v[3], float(v[2]), usd * 1e6))
    res = {}
    for model, pts in per.items():
        saa = sum(a * a for a, b, y in pts)
        sab = sum(a * b for a, b, y in pts)
        sbb = sum(b * b for a, b, y in pts)
        say = sum(a * y for a, b, y in pts)
        sby = sum(b * y for a, b, y in pts)
        det = saa * sbb - sab * sab
        p = q = None
        if saa > 0 and sbb > 0 and det > 1e-9 * saa * sbb:
            p, q = (say * sbb - sby * sab) / det, (saa * sby - sab * say) / det
        if p is None or p <= 0 or q is None or q < 0:
            # Too few or too similar sessions to separate the two prices: keep the read weight of the table
            # (or 0.1) and fit the price alone.
            r0 = rate(model)[0]
            den = sum((a + r0 * b) ** 2 for a, b, y in pts)
            if den <= 0:
                continue
            p = sum((a + r0 * b) * y for a, b, y in pts) / den
            q, separated = r0 * p, False
        else:
            separated = True
        worst = max(abs(p * a + q * b - y) / y for a, b, y in pts if y > 0)
        res[model] = {"usd_per_million_input": sig(p), "cache_read_weight": sig(q / p, 3), "sessions": len(pts),
                      "read_weight_fitted": separated, "worst_relative_error": worst}
    return res


def cmd_rates(argv):
    ap = common_parser("Check the price table against Claude Code's own cost figures; learn new models' prices.")
    ap.add_argument("--save", action="store_true",
                    help="write fitted prices for models missing from the table or priced differently to rates.json")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    rows = session_costs(a.claude_dir)
    fitted = fit_rates(rows)
    caps = {}
    for model, _v, _usd, cw, mo in rows:
        if cw or mo:
            caps[model] = {"context_window": cw, "max_output_tokens": mo}
    report = []
    for model in sorted(set(m for m, *_ in rows)):
        mine = [(v, usd) for m, v, usd, _c, _o in rows if m == model]
        read, price = rate(model)
        worst = None
        if price is not None:
            worst = max((abs(list_usd(v, model) - usd) / usd for v, usd in mine if usd > 0), default=0.0)
        f = fitted.get(model)
        if price is None:
            status = "NOT IN TABLE"
        elif worst is not None and worst > 0.005:
            status = "PRICE DIFFERS"
        else:
            status = "matches"
        report.append({"model": model, "sessions": len(mine), "status": status, "table": None if price is None else
                       {"usd_per_million_input": price, "cache_read_weight": read}, "table_worst_relative_error": worst,
                       "fitted": f, "capacity": caps.get(model)})
    if a.save:
        keep = {}
        try:
            with open(rates_file(), "r", encoding="utf-8") as fh:
                for r in json.load(fh).get("models") or []:
                    keep[r["prefix"]] = r
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
        for r in report:
            if r["status"] != "matches" and r["fitted"] and r["fitted"]["worst_relative_error"] < 0.005:
                keep[r["model"]] = {"prefix": r["model"], "usd_per_million_input": r["fitted"]["usd_per_million_input"],
                                    "cache_read_weight": r["fitted"]["cache_read_weight"],
                                    "source": "fitted to %d Claude Code session totals on %s" % (
                                        r["fitted"]["sessions"], datetime.now().date().isoformat())}
        os.makedirs(os.path.dirname(rates_file()), exist_ok=True)
        with open(rates_file(), "w", encoding="utf-8") as fh:
            json.dump({"models": sorted(keep.values(), key=lambda r: r["prefix"])}, fh, indent=1)
        load_rates()
    if a.json:
        print(json.dumps({"models": report, "rates_file": rates_file()}, indent=2))
        return 0
    if not report:
        print("No Claude Code cost figures found in %s (they are written when a run ends)." % show_path(a.claude_dir))
        return 1
    print("%-22s %8s  %-14s %-20s %-22s %s" % ("model", "sessions", "status", "table $/M, read", "fitted $/M, read", "context / max output"))
    for r in report:
        t = r["table"]
        f = r["fitted"]
        c = r["capacity"] or {}
        print("%-22s %8d  %-14s %-20s %-22s %s" % (
            r["model"], r["sessions"], r["status"],
            "-" if not t else "%g, x%g" % (t["usd_per_million_input"], t["cache_read_weight"]),
            "-" if not f else "%g, x%g%s" % (f["usd_per_million_input"], f["cache_read_weight"], "" if f["read_weight_fitted"] else " (read assumed)"),
            "%s / %s" % (format(c["context_window"], ",") if c.get("context_window") else "-",
                         format(c["max_output_tokens"], ",") if c.get("max_output_tokens") else "-")))
    if any(not (r["capacity"] or {}).get("context_window") for r in report):
        print("\nThe logs of Claude Code 2.1.337 do not hold context and output limits; the result of a `claude -p` "
              "run does, and evaluator.py records them: `evaluator.py account` lists them.")
    bad = [r for r in report if r["status"] != "matches"]
    if bad and not a.save:
        print("\n%d model(s) missing or priced differently. `token_counter.py rates --save` stores the fitted prices "
              "in %s; the table in the script stays as it is." % (len(bad), show_path(rates_file())))
    elif a.save:
        print("\nSaved to %s." % show_path(rates_file()))
    return 0


# ---------------------------------------------------------------- sources: everything the skill can reach

def _span(files):
    ts = []
    for f in files:
        try:
            ts.append(os.path.getmtime(f))
        except OSError:
            pass
    if not ts:
        return None
    fmt = lambda t: datetime.fromtimestamp(t).strftime("%Y-%m-%d")
    return "%s to %s" % (fmt(min(ts)), fmt(max(ts)))


def collect_sources(claude_dir, codex_dir, cwd=None):
    """Every data source this skill can read here, and what it cannot reach, with how to get it."""
    cwd = cwd or os.getcwd()
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=cwd, capture_output=True, text=True, timeout=10)
        if top.returncode == 0 and top.stdout.strip():
            cwd = top.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    proj = os.path.join(claude_dir, "projects")
    allf = glob.glob(os.path.join(glob.escape(proj), "**", "*.jsonl"), recursive=True) if os.path.isdir(proj) else []
    sub = [f for f in allf if os.sep + "subagents" + os.sep in f]
    main = [f for f in allf if f not in set(sub)]
    projects = sorted({os.path.relpath(f, proj).split(os.sep)[0] for f in allf})
    cdx = codex_files(codex_dir) if os.path.isdir(codex_dir) else []
    dd = data_dir(claude_dir)
    status = os.path.join(dd, "statusline.jsonl")
    tasks = os.path.join(dd, "tasks.jsonl")
    found = [
        {"name": "Claude Code session logs", "where": show_path(proj), "ok": bool(main),
         "detail": "%d session logs in %d projects, %s" % (len(main), len(projects), _span(main) or "none")},
        {"name": "Subagent logs (model and effort of every helper)", "where": show_path(proj), "ok": bool(sub),
         "detail": "%d helper logs, %s" % (len(sub), _span(sub) or "none")},
        {"name": "Codex session logs", "where": show_path(codex_dir), "ok": bool(cdx),
         "detail": "%d logs, %s" % (len(cdx), _span(cdx) or "none found; set $CODEX_HOME if Codex is on this computer")},
        {"name": "Plan-usage readings (weekly and 5-hour)", "where": show_path(status), "ok": os.path.isfile(status),
         "detail": ("%d readings, %s" % (sum(1 for _ in open(status, encoding="utf-8", errors="replace")), _span([status]))
                    if os.path.isfile(status) else "none yet: `token_counter.py limits --probe` takes one")},
        {"name": "Estimate history (tasks.jsonl)", "where": show_path(tasks), "ok": os.path.isfile(tasks),
         "detail": "present" if os.path.isfile(tasks) else "none yet: it fills as tasks finish"},
    ]
    for label, path in (("Your All Time data folder", dd), ("This project's data folder", os.path.join(cwd, ".tbr"))):
        found.append({"name": label, "where": show_path(path), "ok": os.path.isdir(path),
                      "detail": ("%d files" % sum(len(fs) for _d, _s, fs in os.walk(path))) if os.path.isdir(path) else "not created yet"})
    evals = sorted(glob.glob(os.path.join(glob.escape(cwd), "tests", "**", "runs.jsonl"), recursive=True)
                   + glob.glob(os.path.join(glob.escape(dd), "evals", "**", "runs.jsonl"), recursive=True))
    found.append({"name": "Evaluation results (runs.jsonl)", "where": ", ".join(show_path(e) for e in evals[:3]) or "none found",
                  "ok": bool(evals), "detail": "%d result files" % len(evals)})
    missing = [
        {"name": "Other sessions that are running or closed", "why": "scripts cannot list them",
         "how": "Ask Claude to use its session tools (list sessions, read events, send a message); their logs above already count their usage."},
        {"name": "Usage from other computers", "why": "logs live on the computer that ran them",
         "how": "Run `token_counter.py` there, or copy that .claude folder and pass --claude-dir."},
        {"name": "Usage in the Claude apps and claude.ai chats", "why": "not written to Claude Code logs",
         "how": "Give a plan reading from Settings > Usage on claude.ai (a cloud session's /usage shows only a breakdown, not the percent); it is recorded with `units.py calibrate --percent P --window week|5h`, and figures from it are labelled ESTIMATED."},
        {"name": "API or Console billing and other people's usage", "why": "needs your organization's own export",
         "how": "Export a usage CSV from the Console or your admin, then `token_counter.py import FILE.csv --by model`; the skill does not log in for you."},
    ]
    return {"found": found, "not_reachable": missing, "claude_dir": show_path(claude_dir)}


def cmd_sources(argv):
    ap = common_parser("Every data source this skill can read here, and what it cannot reach.")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    d = collect_sources(a.claude_dir, a.codex_dir)
    if a.json:
        print(json.dumps(d, indent=1))
        return 0
    print("Data this skill can read (read-only; nothing here is uploaded or copied into a repo):")
    for f in d["found"]:
        print("  %-3s %-52s %s\n      %s" % ("yes" if f["ok"] else "no", f["name"], f["detail"], f["where"]))
    print("\nNot reachable from a script, and how to get it:")
    for m in d["not_reachable"]:
        print("  - %s (%s)\n      %s" % (m["name"], m["why"], m["how"]))
    return 0


# ---------------------------------------------------------------- import: a usage export from the Console or an admin

def _numeric(x):
    try:
        return float(str(x).replace(",", "").strip() or 0)
    except ValueError:
        return None


def classify_column(h):
    """Which token kind a CSV header holds: input, cache_write (5m or 1h), cache_read, output, or None."""
    h = h.lower().replace("-", "_").replace(" ", "_")
    if "token" not in h and not any(k in h for k in ("input", "output", "cache")):
        return None
    if "output" in h or "completion" in h:
        return "output"
    if "cache" in h and "read" in h:
        return "cache_read"
    if "cache" in h and any(k in h for k in ("write", "creat")):
        return "cache_write_1h" if "1h" in h or "1_h" in h or "hour" in h else "cache_write"
    if "input" in h or "prompt" in h:
        return "input"
    return None


IMPORT_EXAMPLE = """usage_date,model,input_tokens,cache_write_tokens,cache_read_tokens,output_tokens
2026-12-01,claude-sonnet-5-5,1200000,150000,8000000,310000
2026-12-01,claude-opus-5-5,300000,40000,2500000,90000
2026-12-02,claude-sonnet-5-5,900000,120000,6100000,250000
"""


def cmd_import(argv):
    ap = argparse.ArgumentParser(description="Totals a usage export (CSV) from the Console or an admin, by model and date. "
                                 "Columns are found by name: a date or day column, a model column, and token columns "
                                 "(input, output, cache read, cache write). Nothing is uploaded; the file is only read.")
    ap.add_argument("file", nargs="?")
    ap.add_argument("--by", choices=("model", "date", "both"), default="model")
    ap.add_argument("--map", action="append", default=[], metavar="KIND=HEADER",
                    help="name a column yourself when the automatic match is wrong or missing; KIND is date, model, input, "
                         "output, cache_read, cache_write or cache_write_1h; repeat for several")
    ap.add_argument("--example", action="store_true", help="print an example of the file format and exit")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.example:
        print(IMPORT_EXAMPLE, end="")
        return 0
    if not a.file:
        die("Give the CSV file, or --example to see the format.", 2)
    try:
        with open(a.file, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
    except OSError as e:
        die("Cannot read %s: %s" % (a.file, e), 1)
    if not rows:
        die("%s has no data rows." % a.file, 1)
    heads = list(rows[0].keys())
    kinds = {h: classify_column(h) for h in heads}
    kinds = {h: k for h, k in kinds.items() if k}
    mcol = next((h for h in heads if "model" in h.lower()), None)
    dcol = next((h for h in heads if any(k in h.lower() for k in ("date", "day", "time", "start"))), None)
    mapped = {}
    for m in a.map:
        kind, _, header = m.partition("=")
        kind, header = kind.strip().lower(), header.strip()
        if kind not in ("date", "model", "input", "output", "cache_read", "cache_write", "cache_write_1h") or header not in heads:
            die("--map %r: KIND must be date, model, input, output, cache_read, cache_write or cache_write_1h, and HEADER "
                "must be one of: %s" % (m, ", ".join(heads)), 2)
        mapped[header] = kind
    if mapped:
        for h, k in mapped.items():       # a mapped column replaces the automatic guess for that kind
            if k == "model":
                mcol = h
            elif k == "date":
                dcol = h
            else:
                kinds = {x: y for x, y in kinds.items() if y != k or x in mapped}
                kinds[h] = k
        kinds = {h: k for h, k in kinds.items() if k not in ("model", "date")}
    if not kinds:
        die("No token columns found. The headers in this file are: %s. Say which is which with --map, for example "
            "--map input=\"<its input column>\" --map output=\"<its output column>\" (see --example for the format it expects)." % (
                ", ".join(heads)), 1)
    tot = {}
    for r in rows:
        v = {"input": 0.0, "cache_write": 0.0, "cache_write_1h": 0.0, "cache_read": 0.0, "output": 0.0}
        for h, k in kinds.items():
            n = _numeric(r.get(h))
            if n is not None:
                v[k] += n
        model = (r.get(mcol) or "unknown").strip() if mcol else "unknown"
        day = (r.get(dcol) or "")[:10] if dcol else ""
        key = (model if a.by in ("model", "both") else "all models", day if a.by in ("date", "both") else "")
        cur = tot.setdefault(key, [0.0] * 6)
        cur[0] += v["input"]
        cur[1] += v["cache_write"] + v["cache_write_1h"]
        cur[2] += v["cache_read"]
        cur[3] += v["output"]
        cur[5] += v["cache_write_1h"]
    out = []
    for (model, day), vec in sorted(tot.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        usd = list_usd(vec, model) if model != "all models" else None
        out.append({"model": model, "date": day, "input": int(vec[0]), "cache_write": int(vec[1]), "cache_read": int(vec[2]),
                    "output": int(vec[3]), "total": int(sum(vec[:4])), "list_price_usd": None if usd is None else round(usd, 2)})
    if a.json:
        print(json.dumps({"file": a.file, "rows": len(rows), "columns_used": kinds, "totals": out}, indent=1))
        return 0
    ignored = [h for h in heads if h not in kinds and h not in (mcol, dcol)]
    print("Imported %d rows from %s. Columns used: %s; model=%s; date=%s." % (
        len(rows), a.file, ", ".join("%s=%s" % (h, k) for h, k in kinds.items()), mcol or "none", dcol or "none"))
    if ignored:
        print("Columns not used: %s. If one of them holds tokens, name it with --map." % ", ".join(ignored))
    if not mcol:
        print("No model column found, so every row is counted as 'unknown' and no list price can be shown (--map model=HEADER).")
    print("%-28s %-11s %12s %12s %14s %12s %14s %10s" % ("model", "date", "input", "cache_write", "cache_read", "output", "total", "list USD"))
    for o in out:
        print("%-28s %-11s %12s %12s %14s %12s %14s %10s" % (o["model"][:28], o["date"], format(o["input"], ","), format(o["cache_write"], ","),
              format(o["cache_read"], ","), format(o["output"], ","), format(o["total"], ","),
              "-" if o["list_price_usd"] is None else "$%.2f" % o["list_price_usd"]))
    print("MEASURED from the file you gave; list USD is the table price (cache reads discounted), not what you were billed, and "
          "a model with no price on file shows '-'. Another account's or workspace's usage is not part of your plan percent.")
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
    cmd = argv.pop(0) if argv and argv[0] in ("usage", "limits", "session", "steps", "rates", "textrate", "sources", "import") else "usage"
    return {"usage": cmd_usage, "limits": cmd_limits, "session": cmd_session, "steps": cmd_steps, "rates": cmd_rates,
            "textrate": cmd_textrate, "sources": cmd_sources, "import": cmd_import}[cmd](argv)


load_rates()

if __name__ == "__main__":
    sys.exit(main())
