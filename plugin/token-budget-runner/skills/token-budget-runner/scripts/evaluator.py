#!/usr/bin/env python3
"""Baseline evaluator for the token-budget-runner skill: what your plan's limits are worth in tokens, how much a
fixed task costs, and whether either changes over time, across models, efforts, plans and platforms.

  evaluator.py account [--plan NAME] [--probe]   the plan, its windows and status, models, capacities, log retention
  evaluator.py calibrate [--points 1] [--model sonnet] [--effort low] [--workload agentic|output|input]
                         [--workers 6] [--window all|five_hour|seven_day|...] [--max-usd 60] [--max-minutes 90]
                                                 spend 1 to 2 points of the plan on a fixed workload and measure what
                                                 one point is worth in tokens and dollars, for every window at once
  evaluator.py percent [--save] [--json]         the same figure from readings you already have (costs nothing)
  evaluator.py bench [--models haiku,sonnet] [--efforts low,medium] [--tasks all] [--repeat 2] [--workers 4]
                     [--run NAME] [--stop-at PCT] [--max-usd-per-run X] [--list]
                                                 run the ten fixed benchmark tasks (level 1 very simple to 10 extremely
                                                 hard); every run is saved to history as it finishes, with its exact
                                                 tokens; --run NAME resumes
  evaluator.py compare [--period month|week|day|Nd] [--by task|plan] [--data DIR ...] [--split DATE]
                                                 changes in task cost and in what a plan point is worth
  evaluator.py history [--since all] [--span 1d] [--by model]
                                                 the longest usage history the local logs hold, plan readings by day
  evaluator.py reading PCT --window NAME [--resets TIME] [--platform claude.ai|mobile|desktop]
                                                 record a reading you see in Settings > Usage (apps with no logs)
  evaluator.py export --to DIR [--label NAME] [--git] [--push] [--with-projects]
                                                 copy history and daily usage (numbers only) to a folder or git repo
  evaluator.py platforms                         what can be measured on each Claude platform

Records live in the data folder ($TBR_DATA_DIR or $TBR_HOME, else <Claude folder>/token-budget-runner): statusline.jsonl
(every plan reading), history/*.jsonl (account, calibrations, bench, tasks). Nothing personal is written: no
e-mail, account or organisation id, prompt text or file contents.

Python 3.8+, standard library only. Commands that run Claude Code spend real usage and say so first.
"""
import argparse
import glob
import hashlib
import itertools
import json
import math
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import token_counter as tc  # noqa: E402
import bench_suite2  # noqa: E402
import bench_suite3  # noqa: E402
import bench_suite4  # noqa: E402

SUITE = "v1"
LOCK = threading.Lock()
UTC = timezone.utc
KNOWN_WINDOWS = {"five_hour": 300, "seven_day": 10080}


def die(msg, code=2):
    sys.stderr.write(msg.rstrip() + "\n")
    sys.exit(code)


def now():
    return datetime.now(UTC)


def iso(t=None):
    return (t or now()).astimezone().isoformat(timespec="seconds")


def fmt(x, digits=0):
    if x is None:
        return "?"
    if digits:
        return format(round(x, digits), ",.%df" % digits)
    return format(int(round(x)), ",")


def money(x):
    if x is None:
        return "?"
    return "$%.2f" % x if x >= 1 else "$%.4f" % x


# ------------------------------------------------------------------ storage

def ddir():
    return tc.data_dir()


def hpath(name):
    return os.path.join(ddir(), "history", name)


def append(name, row):
    path = hpath(name)
    with LOCK:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, sort_keys=True) + "\n")


def read_jsonl(path):
    out = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        pass
    except OSError:
        pass
    return out


def row_id(row):
    body = json.dumps(dict((k, v) for k, v in row.items() if k != "id"), sort_keys=True)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]


def config():
    try:
        with open(os.path.join(ddir(), "account.json"), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_config(cfg):
    os.makedirs(ddir(), exist_ok=True)
    with open(os.path.join(ddir(), "account.json"), "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=1, sort_keys=True)


def plan_label():
    return config().get("plan") or "unlabelled"


def claude_version():
    exe = shutil.which("claude")
    if not exe:
        return None
    try:
        r = subprocess.run([exe, "--version"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        m = re.search(r"\d+\.\d+\.\d+", r.stdout.decode("utf-8", "replace"))
        return m.group(0) if m else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def record_reading(rec):
    with LOCK:
        os.makedirs(ddir(), exist_ok=True)
        with open(os.path.join(ddir(), "statusline.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, sort_keys=True) + "\n")


# ------------------------------------------------------------------ running Claude Code

def run_claude(prompt, cwd, model, effort=None, allow=None, timeout=900, source="evaluator", max_usd=None):
    """One `claude -p` run. Returns Claude Code's own figures for it and every plan reading it reported.
    allow=None runs with no tools; otherwise acceptEdits plus that allowlist (nothing else is approved).
    A run that passes `timeout` seconds is stopped with everything it started (timed_out is then True; its tokens
    are still in its session log). max_usd passes Claude Code's own --max-budget-usd."""
    exe = shutil.which("claude")
    if not exe:
        die("`claude` is not on PATH. Install Claude Code and sign in first.", 1)
    args = [exe, "-p", prompt, "--model", model, "--output-format", "stream-json", "--verbose"]
    if effort:
        args += ["--effort", effort]
    if allow is None:
        args += ["--tools", ""]
    else:
        args += ["--permission-mode", "acceptEdits", "--allowedTools", allow]
    if max_usd:
        args += ["--max-budget-usd", str(max_usd)]
    t0 = time.time()
    res = {"session": None, "model": None, "usage": {}, "cost_usd": None, "turns": None, "is_error": True,
           "text": "", "readings": [], "capacity": {}, "denials": 0, "seconds": None, "error": None,
           "subtype": None, "timed_out": False}
    own_group = os.name != "nt"
    try:
        p = subprocess.Popen(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                             start_new_session=own_group)
    except OSError as e:
        res["error"] = str(e)
        return res

    def stop():
        res["timed_out"] = True
        try:
            if own_group:
                os.killpg(p.pid, signal.SIGKILL)   # the run and every script it started
            else:
                p.kill()
        except OSError:
            pass
    timer = threading.Timer(timeout, stop)
    timer.start()
    try:
        for raw in p.stdout:
            try:
                d = json.loads(raw.decode("utf-8", "replace"))
            except ValueError:
                continue
            if not isinstance(d, dict):
                continue
            if d.get("type") == "system" and d.get("subtype") == "init":
                res["session"], res["model"] = d.get("session_id"), d.get("model")
            elif d.get("type") == "rate_limit_event" and isinstance(d.get("rate_limit_info"), dict):
                rec = tc.reading_record(d["rate_limit_info"], source)
                res["readings"].append(rec)
                record_reading(rec)
            elif d.get("type") == "result":
                res["session"] = d.get("session_id") or res["session"]
                res["is_error"] = bool(d.get("is_error"))
                res["subtype"] = d.get("subtype")
                res["text"] = d.get("result") if isinstance(d.get("result"), str) else ""
                res["turns"] = d.get("num_turns")
                res["cost_usd"] = d.get("total_cost_usd")
                res["denials"] = len(d.get("permission_denials") or [])
                for m, u in (d.get("modelUsage") or {}).items():
                    cw = int(tc.num(u.get("cacheCreationInputTokens")))
                    res["usage"][m] = [int(tc.num(u.get("inputTokens"))), cw, int(tc.num(u.get("cacheReadInputTokens"))),
                                       int(tc.num(u.get("outputTokens")))]
                    if u.get("contextWindow") or u.get("maxOutputTokens"):
                        res["capacity"][m] = {"context_window": u.get("contextWindow"),
                                              "max_output_tokens": u.get("maxOutputTokens")}
        p.wait()
        err = p.stderr.read().decode("utf-8", "replace").strip()
        if err and res["is_error"]:
            res["error"] = err[-500:]
    finally:
        timer.cancel()
    res["seconds"] = round(time.time() - t0, 1)
    return res


def session_records(session):
    """One session's requests, read from that session's own log folder instead of every log on the machine."""
    if not session:
        return []
    projects = os.path.join(tc.default_claude_dir(), "projects")
    dirs = sorted(set(os.path.basename(os.path.dirname(f)) for f in glob.glob(
        os.path.join(glob.escape(projects), "*", glob.escape(str(session)) + ".jsonl"))))
    if not dirs:
        return []
    return [r for r in tc.read_claude(projects, tc.new_stats(), only=dirs).values() if r["session"] == session]


def log_records():
    """Every request in this machine's Claude Code logs (token_counter's records)."""
    ns = argparse.Namespace(tool="claude", claude_dir=tc.default_claude_dir(), codex_dir=tc.default_codex_dir())
    try:
        return tc.load(ns, tc.new_stats(), {})
    except SystemExit:
        return []


def totals(recs):
    """Measured usage of a set of requests. Each request is priced from its own usage block (fast mode, US-only
    inference, a long prompt and web searches included); by_model_effort splits every figure by model and effort."""
    v = [0] * 6
    usd, priced, eff, think, searches = 0.0, True, 0.0, 0, 0
    models = defaultdict(int)
    by_model = defaultdict(float)
    for r in recs:
        for i in range(6):
            v[i] += r["v"][i]
        e = tc.rec_usd(r)
        if e is None:
            priced = False
        else:
            usd += e
            by_model[r["model"]] += e
        eff += tc.rec_effective(r)
        think += tc.num(r.get("thinking"))
        searches += tc.num(r.get("searches"))
        models[r["model"]] += 1
    return {"requests": len(recs), "input": v[0], "cache_write": v[1], "cache_read": v[2], "output": v[3],
            "thinking": think, "web_searches": searches,
            "tokens": v[0] + v[1] + v[2] + v[3], "weighted": round(eff), "usd": round(usd, 6) if priced else None,
            "models": dict(models), "usd_by_model": dict((k, round(x, 6)) for k, x in by_model.items()),
            "by_model_effort": tc.breakdown(recs)}


# ------------------------------------------------------------------ usage from elsewhere on the account

EXT_FIELDS = ("usd", "input", "output", "cache_read", "cache_write")


def external_snapshots():
    """{source: [snapshot, ...]} sorted by time. A snapshot is a running total of one other source (another
    session, computer or app) as of a moment: usd, input, output, cache_read, cache_write, model."""
    out = defaultdict(list)
    for d in read_jsonl(os.path.join(ddir(), "external.jsonl")):
        t = tc.parse_ts(d.get("as_of"))
        if t is not None and d.get("source"):
            d = dict(d)
            d["_t"] = t
            out[d["source"]].append(d)
    for k in out:
        out[k].sort(key=lambda d: d["_t"])
    return out


def ext_diff(a, b):
    res = dict((k, (b.get(k) or 0) - (a.get(k) or 0)) for k in EXT_FIELDS)
    res["tokens"] = res["input"] + res["output"] + res["cache_read"] + res["cache_write"]
    res["model"] = b.get("model")
    return res


def external_between(snaps, lo1, hi1, lo2, hi2):
    """Usage of every other source within one stretch. certain: between the first snapshot after the earlier tick
    and the last before the later one; possible: from the last snapshot before the earlier tick to the first after
    the later one. A source whose snapshots do not bracket the stretch is listed as not covered."""
    certain, possible, missing = {}, {}, []
    for src, ss in snaps.items():
        before = [x for x in ss if x["_t"] <= lo1]
        after = [x for x in ss if x["_t"] >= hi2]
        inside_a = [x for x in ss if x["_t"] >= hi1]
        inside_b = [x for x in ss if x["_t"] <= lo2]
        if not before or not after:
            missing.append(src)         # its usage in this stretch is unknown, not zero
            continue
        possible[src] = ext_diff(before[-1], after[0])
        if inside_a and inside_b and inside_a[0]["_t"] < inside_b[-1]["_t"]:
            certain[src] = ext_diff(inside_a[0], inside_b[-1])
        else:
            certain[src] = dict((k, 0) for k in EXT_FIELDS + ("tokens",))
    return certain, possible, missing


def add_external(tot, ext):
    """Local totals plus other sources' usage: dollars and tokens add; weighted is left as the local figure."""
    out = dict(tot)
    out["local_usd"] = tot.get("usd")
    for src, d in ext.items():
        if out.get("usd") is not None:
            out["usd"] = round(out["usd"] + d["usd"], 6)
        for k in ("input", "output", "cache_read", "cache_write", "tokens"):
            out[k] = out.get(k, 0) + d[k]
        ub = dict(out.get("usd_by_model") or {})
        key = d.get("model") or src
        ub[key] = round(ub.get(key, 0) + d["usd"], 6)
        out["usd_by_model"] = ub
    out["external_usd"] = round(sum(d["usd"] for d in ext.values()), 6)
    return out


# ------------------------------------------------------------------ readings and points

def readings(since=None, until=None):
    """[(time, window, percent, resets_at, status)] from every recorded reading, oldest first."""
    rows = []
    base = os.path.join(ddir(), "statusline.jsonl")
    for path in (base + ".1", base):
        for d in read_jsonl(path):
            t = tc.parse_ts(d.get("ts"))
            if t is None:
                continue
            if (since and t < since) or (until and t > until):
                continue
            for k, val in d.items():
                if not k.endswith("_pct") or k in ("context_pct", "spend_pct") or val is None:
                    continue
                w = k[:-4]
                try:
                    pct = float(val)
                except (TypeError, ValueError):
                    continue
                reset = d.get(w + "_resets_at")
                rows.append((t, w, pct, None if reset is None else int(float(reset)), d.get("status")))
    rows.sort(key=lambda r: r[0])
    return rows


def ticks(rows, window):
    """Moments a window's reading reached a new whole point, per reset period: [(period, level, t_lo, t_hi)].
    t_lo is the last reading below the level, t_hi the first at or above it; the tick happened in between."""
    out = []
    by_period = defaultdict(list)
    for t, w, pct, reset, _st in rows:
        if w == window:
            by_period[reset].append((t, pct))
    for period, seen in by_period.items():
        seen.sort()
        levels = sorted(set(int(math.floor(p + 1e-9)) for _t, p in seen))
        for lv in levels[1:]:
            hi = [t for t, p in seen if math.floor(p + 1e-9) >= lv]
            t_hi = min(hi)
            lo = [t for t, p in seen if math.floor(p + 1e-9) < lv and t <= t_hi]
            if lo:
                out.append((period, lv, max(lo), t_hi))
    out.sort(key=lambda x: (x[0] or 0, x[1]))
    return out


def point_intervals(rows, recs, windows=None, whole=False, external=None):
    """For each window, every stretch between two observed ticks of the same period, with the local usage in it.
    'certain' counts requests surely inside the stretch, 'possible' those that may be. whole=True gives one
    stretch per period, from its first tick to its last. Usage of other sources (external_snapshots()) is added
    where their running totals bracket the stretch; a stretch they do not cover lists them as not covered."""
    claude = [r for r in recs if r.get("tool", "claude") == "claude"]
    snaps = external_snapshots() if external is None else external
    out = []
    for w in sorted(set(r[1] for r in rows)):
        if windows and w not in windows:
            continue
        tk = ticks(rows, w)
        if whole:
            per = defaultdict(list)
            for x in tk:
                per[x[0]].append(x)
            pairs = [(v[0], v[-1]) for v in per.values() if len(v) > 1]
        else:
            pairs = list(zip(tk, tk[1:]))
        for (p1, l1, lo1, hi1), (p2, l2, lo2, hi2) in pairs:
            if p1 != p2 or l2 <= l1:
                continue
            points = l2 - l1
            certain = totals([r for r in claude if hi1 <= r["ts"] <= lo2]) if hi1 <= lo2 else totals([])
            possible = totals([r for r in claude if lo1 <= r["ts"] <= hi2])
            ext_c, ext_p, missing = external_between(snaps, lo1, hi1, lo2, hi2) if snaps else ({}, {}, [])
            if ext_c or ext_p:
                certain, possible = add_external(certain, ext_c), add_external(possible, ext_p)
            unc = max((hi1 - lo1).total_seconds(), (hi2 - lo2).total_seconds())
            span = ((hi2 - lo2) / 2 + lo2 - (lo1 + (hi1 - lo1) / 2)).total_seconds()
            out.append({"window": w, "period_resets_at": p1, "from_pct": l1, "to_pct": l2, "points": points,
                        "start": hi1.isoformat(), "end": lo2.isoformat(), "minutes": round(span / 60.0, 1),
                        "tick_uncertainty_seconds": round(unc, 1),
                        # Too coarse to use: the ticks could not be placed closely enough to pin down the usage, i.e.
                        # nothing is certainly inside, or what may be inside exceeds what certainly is by over 25%.
                        "coarse": coarse_range(certain, possible),
                        "external_sources": sorted(ext_p), "external_not_covered": missing,
                        "certain": certain, "possible": possible})
    return out


def coarse_range(certain, possible):
    for k in ("usd", "weighted"):
        lo, hi = certain.get(k), possible.get(k)
        if lo is not None and hi is not None:
            return lo <= 0 or hi > 1.25 * lo
    return True


def per_point(iv):
    """(low, high) per point of usd, weighted, tokens, requests for one interval."""
    n = float(iv["points"])
    res = {}
    for k in ("usd", "weighted", "tokens", "requests", "output"):
        a, b = iv["certain"].get(k), iv["possible"].get(k)
        res[k] = (None if a is None else a / n, None if b is None else b / n)
    return res


def show_intervals(ivs, show_coarse=False, detail=False):
    coarse = [iv for iv in ivs if iv.get("coarse")]
    if not show_coarse:
        ivs = [iv for iv in ivs if not iv.get("coarse")]
    if coarse and not show_coarse:
        print("%d stretch(es) left out as too coarse: the readings around their ticks were too far apart to pin the usage down "
              "to within 25%% (readings every few minutes are needed; the status line logger gives one per refresh)." % len(coarse))
    if not ivs:
        print("No window has moved by two whole points while readings were recorded, so no full point can be "
              "measured yet. Readings come from the status line logger, `token_counter.py limits --probe`, every "
              "evaluator run, and `evaluator.py reading`.")
        return
    print("%-12s %-9s %7s  %-22s %-24s %-22s %s" % ("window", "points", "minutes", "list price per point",
                                                     "weighted per point", "tokens per point", "requests"))
    for iv in ivs:
        pp = per_point(iv)
        print("%-12s %-9s %7.1f  %-22s %-24s %-22s %s" % (
            iv["window"], "%d->%d%%" % (iv["from_pct"], iv["to_pct"]), iv["minutes"],
            "%s to %s" % (money(pp["usd"][0]), money(pp["usd"][1])),
            "%s to %s" % (fmt(pp["weighted"][0]), fmt(pp["weighted"][1])),
            "%s to %s" % (fmt(pp["tokens"][0]), fmt(pp["tokens"][1])),
            "%s to %s" % (fmt(pp["requests"][0]), fmt(pp["requests"][1]))))
        rows = (iv.get("certain") or {}).get("by_model_effort")
        if detail and rows:
            print("%12s one point, by model and effort (MEASURED: the requests certainly inside, divided by %d point%s):" % (
                "", iv["points"], "" if iv["points"] == 1 else "s"))
            for line in tc.breakdown_lines(rows, per=float(iv["points"]), indent=" " * 13):
                print(line)
        elif detail:
            print("%12s no split by model and effort on file for this stretch; `percent --save` recomputes it from the logs" % "")
        if iv.get("external_sources"):
            print("%12s includes %s of other sources' usage (%s); weighted and requests are this machine's only" % (
                "", "%s to %s" % (money(iv["certain"].get("external_usd")), money(iv["possible"].get("external_usd"))),
                ", ".join(iv["external_sources"])))
        if iv.get("external_not_covered"):
            print("%12s NOT COVERED: %s had no running totals around this stretch; its usage here is unknown, so this "
                  "point is a lower bound" % ("", ", ".join(iv["external_not_covered"])))
    print("Ranges: requests certainly inside the stretch to requests possibly inside. Usage of the account that is "
          "neither in this machine's logs nor recorded with `evaluator.py external` also moves the reading, so true "
          "figures per point are at least these.")


# ------------------------------------------------------------------ other sources, sessions, the calibration model

def pick(d, *names):
    """The first of several key paths present in a nested dict (for pasted session records and usage blocks)."""
    for name in names:
        cur = d
        for part in name.split("."):
            cur = cur.get(part) if isinstance(cur, dict) else None
        if cur is not None:
            return cur
    return None


def cmd_external(a):
    path = os.path.join(ddir(), "external.jsonl")
    if a.action == "list":
        snaps = external_snapshots()
        if not snaps:
            print("No other sources recorded. `evaluator.py external add --source NAME ...` records one's running total.")
        for src, ss in snaps.items():
            first, last = ss[0], ss[-1]
            print("%-28s %d snapshot(s), %s to %s; %s used between the first and the last" % (
                src, len(ss), first["_t"].strftime("%m-%d %H:%M:%S"), last["_t"].strftime("%m-%d %H:%M:%S"),
                money(ext_diff(first, last)["usd"])))
        return 0
    if not a.source:
        die("Give --source: a name for the other session, computer or app (e.g. opus-max-session, laptop, phone).")
    if a.json is not None:
        raw = sys.stdin.read() if a.json == "-" else a.json
        try:
            d = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
        except ValueError:
            die("Not JSON. Paste a session record or a usage block holding cost and token totals.")
        u = pick(d, "ccr.external_metadata.usage", "external_metadata.usage", "usage") or d
        snap = {"usd": pick(u, "cost_usd", "costUSD", "total_cost_usd", "usd"),
                "input": pick(u, "input_tokens", "inputTokens", "input") or 0,
                "output": pick(u, "output_tokens", "outputTokens", "output") or 0,
                "cache_read": pick(u, "cache_read_tokens", "cache_read_input_tokens", "cacheReadInputTokens", "cache_read") or 0,
                "cache_write": pick(u, "cache_write_tokens", "cache_creation_input_tokens", "cacheCreationInputTokens",
                                    "cache_write") or 0,
                "model": a.model or pick(d, "ccr.external_metadata.last_served_model", "external_metadata.last_served_model",
                                         "ccr.session_context.model", "session_context.model", "model"),
                "as_of": a.as_of or pick(d, "ccr.updated_at", "updated_at")}
    else:
        snap = {"usd": a.usd, "input": a.input or 0, "output": a.output or 0, "cache_read": a.cache_read or 0,
                "cache_write": a.cache_write or 0, "model": a.model, "as_of": a.as_of}
    if snap["usd"] is None:
        die("No dollar total found: give --usd, or JSON with cost_usd.")
    t = tc.parse_ts(snap["as_of"]) if snap["as_of"] else now()
    if t is None:
        die("--as-of must be a time such as 2026-12-06T19:17:24Z.")
    snap.update({"as_of": t.isoformat(), "source": a.source, "recorded": iso()})
    prev = [x for x in external_snapshots().get(a.source, []) if x["_t"] == t]
    if prev:
        print("%s already has a snapshot as of %s; nothing added (a running total that has not moved since)." % (
            a.source, t.strftime("%H:%M:%S")))
        return 0
    earlier = [x for x in external_snapshots().get(a.source, []) if x["_t"] < t]
    same = lambda x: all(abs(float(x.get(k) or 0) - float(snap.get(k) or 0)) < 1e-9 for k in EXT_FIELDS)
    if earlier and same(earlier[-1]) and not a.idle:
        # A session record's time also moves for summary and status changes, while its usage totals are refreshed
        # only at the end of a turn. An unchanged total at a later time is not evidence of zero usage in between.
        print("%s: same totals as the snapshot of %s; not recorded as of %s, since a running session's totals are refreshed "
              "only at the end of its turns and its usage since then is unknown. Record it again when the totals move, or "
              "add --idle if the source really was idle." % (a.source, earlier[-1]["_t"].strftime("%H:%M:%S"), t.strftime("%H:%M:%S")))
        return 0
    with LOCK:
        os.makedirs(ddir(), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(snap, sort_keys=True) + "\n")
    print("Recorded %s as of %s: %s, %s tokens in total." % (a.source, t.strftime("%Y-%m-%d %H:%M:%S"), money(snap["usd"]),
                                                          fmt(snap["input"] + snap["output"] + snap["cache_read"] + snap["cache_write"])))
    refresh_model(quiet=True)
    return 0


def window_points():
    """Every measured point usable for a rate: [(window, plan, workload label, usd low, usd high, usd_by_model, row)]."""
    out, seen = [], set()
    for row in read_jsonl(hpath("calibrations.jsonl")):
        for iv in row.get("intervals") or []:
            key = (iv.get("window"), iv.get("period_resets_at"), iv.get("from_pct"), iv.get("to_pct"), row.get("kind"))
            if key in seen or iv.get("coarse"):
                continue
            seen.add(key)
            pp = per_point(iv)
            if pp["usd"][0] is None:
                continue
            n = float(iv["points"])
            by = dict((m, x / n) for m, x in ((iv.get("certain") or {}).get("usd_by_model") or {}).items())
            out.append({"window": iv["window"], "plan": row.get("plan") or "unlabelled", "work": work_label(row),
                        "model": row.get("model") if row.get("workload") not in (None, "observed") else None,
                        "low": pp["usd"][0], "high": pp["usd"][1], "by_model": by, "kind": row.get("kind"),
                        "not_covered": iv.get("external_not_covered") or [], "ts": row.get("ts")})
    return out


def nnls(rows, ys, iters=5000):
    """Non-negative least squares by projected coordinate descent (small problems only)."""
    k = len(rows[0]) if rows else 0
    x = [0.0] * k
    for _ in range(iters):
        moved = 0.0
        for j in range(k):
            num = sum(r[j] * (y - sum(r[i] * x[i] for i in range(k) if i != j)) for r, y in zip(rows, ys))
            den = sum(r[j] * r[j] for r in rows)
            new = max(0.0, num / den) if den > 0 else 0.0
            moved = max(moved, abs(new - x[j]))
            x[j] = new
        if moved < 1e-12:
            break
    return x


def model_path():
    return os.path.join(ddir(), "calibration_model.json")


def refresh_model(quiet=False):
    """Rebuild calibration_model.json from everything measured: what a point of each window costs (overall, per
    workload, and per model where the data separate them), how far task estimates were off, and characters per
    token. tbr.py reads it on every estimate and gate, so new measurements take effect with no further step."""
    pts = window_points()
    model = {"updated": iso(), "plan": plan_label(), "windows": {}, "estimate_bias": None, "source": "evaluator.py"}
    for w in sorted(set(p["window"] for p in pts)):
        mine = [p for p in pts if p["window"] == w and p["plan"] == plan_label()] or [p for p in pts if p["window"] == w]
        clean = [p for p in mine if not p["not_covered"]]
        everything = len(mine)
        # Points where a recorded other source's usage is unknown understate the cost of a point. Once any point
        # covers every source, only such points are used; until then all are, and the figure is a lower bound.
        if clean:
            mine = clean
        mids = sorted((p["low"] + p["high"]) / 2.0 for p in mine)
        entry = {"points_measured": everything, "points_used": len(mine), "lower_bound": not clean and any(
                     p["not_covered"] for p in mine),
                 "usd_per_point_median": round(median(mids), 4),
                 "usd_per_point_low": round(min(p["low"] for p in mine), 4),
                 "usd_per_point_high": round(max(p["high"] for p in mine), 4),
                 "fully_covered_points": len(clean), "by_workload": {}, "per_model_usd_per_point": None}
        for lab in sorted(set(p["work"] for p in mine)):
            xs = [(p["low"] + p["high"]) / 2.0 for p in mine if p["work"] == lab]
            entry["by_workload"][lab] = {"usd_per_point": round(median(xs), 4), "points": len(xs)}
        # How the plan weighs each model: one point = sum over models of (dollars of that model / its dollars per point).
        models = sorted(set(m for p in mine for m in p["by_model"]))
        rows = [p for p in mine if p["by_model"]]
        if models and len(rows) >= len(models) + 2:
            k = nnls([[p["by_model"].get(m, 0.0) for m in models] for p in rows], [1.0] * len(rows))
            resid = [abs(sum(p["by_model"].get(m, 0.0) * kk for m, kk in zip(models, k)) - 1.0) for p in rows]
            entry["per_model_usd_per_point"] = {
                "models": dict((m, round(1.0 / kk, 4) if kk > 1e-9 else None) for m, kk in zip(models, k)),
                "points_used": len(rows), "worst_misfit_points": round(max(resid), 3),
                "trust": "fits" if max(resid) <= 0.15 else "does not fit: points disagree by more than 15% (other usage "
                         "of the account, or a plan that does not price by list dollars)"}
        model["windows"][w] = entry
    ratios = []
    for t in read_jsonl(hpath("tasks.jsonl")):
        for st in t.get("steps") or []:
            base = st.get("gate_expected_uncorrected") or st.get("gate_expected")
            if st.get("actual") and base:
                ratios.append(st["actual"] / float(base))       # against the estimate before any learned correction
    if ratios:
        model["estimate_bias"] = {"steps": len(ratios), "median_actual_over_expected": round(median(ratios), 4),
                                  "applied": len(ratios) >= 3,
                                  "rule": "tbr.py multiplies its expected figure by this ratio once 3 or more steps "
                                          "are measured (bounded to 0.5 to 3)"}
    cpt = tc.chars_per_token() if hasattr(tc, "chars_per_token") else None
    if cpt:
        model["chars_per_token"] = cpt
    os.makedirs(ddir(), exist_ok=True)
    tmp = model_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(model, f, indent=1)
    os.replace(tmp, model_path())
    if not quiet:
        print("Calibration model updated: %s" % tc.show_path(model_path()))
    return model


def load_model():
    try:
        with open(model_path(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def cmd_model(a):
    m = refresh_model(quiet=True)
    if a.json:
        print(json.dumps(m, indent=1))
        return 0
    print("Calibration model (%s), plan '%s'. tbr.py and the gate use it automatically.\n" % (tc.show_path(model_path()), m["plan"]))
    if not m["windows"]:
        print("No measured points yet: `evaluator.py percent --save` (free), `evaluator.py calibrate`, or "
              "`evaluator.py calibration add`.")
    for w, e in m["windows"].items():
        print("%s: one point = %s (median of %d used, of %d measured), range %s to %s%s" % (
            w, money(e["usd_per_point_median"]), e["points_used"], e["points_measured"], money(e["usd_per_point_low"]),
            money(e["usd_per_point_high"]), "; LOWER BOUND: usage of a recorded other source is unknown in these points"
            if e["lower_bound"] else ("; only points with every recorded source covered" if e["points_used"] < e["points_measured"] else "")))
        for lab, x in e["by_workload"].items():
            print("  %-40s %s a point (%d)" % (lab, money(x["usd_per_point"]), x["points"]))
        pm = e["per_model_usd_per_point"]
        if pm:
            print("  per model (%s, %d points; worst misfit %.0f%% of a point):" % (pm["trust"], pm["points_used"],
                                                                                 100 * pm["worst_misfit_points"]))
            for mm, v in pm["models"].items():
                print("    %-24s %s" % (mm, "no effect found" if v is None else money(v) + " a point"))
    b = m.get("estimate_bias")
    if b:
        print("\nTask estimates: actual / expected = %.2f (median of %d steps)%s" % (
            b["median_actual_over_expected"], b["steps"], "; applied by tbr.py" if b["applied"] else "; applied from 3 steps"))
    if m.get("chars_per_token"):
        c = m["chars_per_token"]
        print("Characters per token (for estimates where no logs exist, e.g. the Claude apps): %.2f (%s)" % (c["value"], c["source"]))
    return 0


def cmd_calibration(a):
    """Enter a calibrated figure by hand or from a file: one point of a window costs X dollars."""
    rows = []
    if a.action == "import":
        text = open(a.file, encoding="utf-8").read() if a.file != "-" else sys.stdin.read()
        if a.file.endswith(".csv") or (text.lstrip()[:1] not in "[{"):
            import csv as _csv
            import io as _io
            for r in _csv.DictReader(_io.StringIO(text)):
                rows.append(r)
        else:
            d = json.loads(text)
            rows = d if isinstance(d, list) else d.get("points") or [d]
    else:
        rows = [{"window": a.window, "usd_per_point": a.usd_per_point, "plan": a.plan, "model": a.model,
                 "effort": a.effort, "note": a.note}]
    added = 0
    for r in rows:
        try:
            usd = float(r.get("usd_per_point") or r.get("usd"))
            w = str(r.get("window") or "").strip()
        except (TypeError, ValueError):
            die("Each row needs window and usd_per_point: %s" % r)
        if not w or usd <= 0:
            die("Each row needs a window name and a positive usd_per_point: %s" % r)
        model = (r.get("model") or "").strip() or None
        iv = {"window": w, "points": 1, "from_pct": None, "to_pct": None,
              "period_resets_at": "manual-%s-%s" % (iso(), os.urandom(4).hex()),    # each entry is its own point
              "minutes": None, "coarse": False, "external_not_covered": [],
              "certain": {"usd": usd, "weighted": None, "tokens": None, "requests": None, "output": None},
              "possible": {"usd": usd, "weighted": None, "tokens": None, "requests": None, "output": None}}
        row = {"ts": iso(), "kind": "manual", "plan": (r.get("plan") or "").strip().lower() or plan_label(),
               "workload": "manual" if not model else "agentic", "model": model, "effort": (r.get("effort") or None),
               "note": r.get("note"), "intervals": [iv]}
        row["id"] = row_id(row)
        append("calibrations.jsonl", row)
        added += 1
    m = refresh_model(quiet=True)
    print("Added %d calibrated figure(s). The calibration model now says: %s." % (added, "; ".join(
        "%s %s a point" % (w, money(e["usd_per_point_median"])) for w, e in m["windows"].items())))
    return 0


def session_rows(recs, since=None):
    per = defaultdict(list)
    for r in recs:
        if r.get("tool", "claude") == "claude" and (since is None or r["ts"] >= since):
            per[r["session"]].append(r)
    return per


def point_value(usd_by_model, window, m):
    """Plan points a spend is worth, from the calibration model: per model where it fits, else the median."""
    e = (m or {}).get("windows", {}).get(window)
    if not e:
        return None, "no calibration for %s" % window
    pm = e.get("per_model_usd_per_point")
    if pm and pm["trust"] == "fits" and all(pm["models"].get(k) for k in usd_by_model):
        return sum(v / pm["models"][k] for k, v in usd_by_model.items()), "per-model rates"
    return sum(usd_by_model.values()) / e["usd_per_point_median"], "median %s a point" % money(e["usd_per_point_median"])


def cmd_sessions(a):
    """Every session's usage so far, its share and its plan points; --session for one, with a projection."""
    since = None
    if a.since != "all":
        mm = re.fullmatch(r"(\d+)([mhdw])", a.since)
        if not mm:
            die("--since takes all or a span such as 30m, 5h, 7d.")
        since = now() - timedelta(seconds=int(mm.group(1)) * tc.UNIT_SECONDS[mm.group(2)])
    recs = log_records()
    per = session_rows(recs, since)
    m = load_model() or refresh_model(quiet=True)
    window = a.window or next(iter((m or {}).get("windows") or {"seven_day": 0}))
    if a.session:
        sid = a.session
        if sid == "current":
            sid = max(per, key=lambda k: max(r["ts"] for r in per[k])) if per else None
        match = [k for k in per if k.startswith(sid or "\0")]
        if len(match) != 1:
            die("No single session starts with %r in this span (%d found)." % (sid, len(match)))
        rs = sorted(per[match[0]], key=lambda r: r["ts"])
        t = totals(rs)
        pts, how = point_value(t["usd_by_model"], window, m)
        span_min = max(1e-9, (rs[-1]["ts"] - rs[0]["ts"]).total_seconds() / 60.0)
        recent = [r for r in rs if r["ts"] >= rs[-1]["ts"] - timedelta(minutes=a.recent)]
        rt = totals(recent)
        rate = (rt["usd"] or 0) / float(a.recent)
        print("Session %s: %d requests from %s to %s (%.0f minutes)" % (match[0][:8], t["requests"],
              rs[0]["ts"].astimezone().strftime("%m-%d %H:%M"), rs[-1]["ts"].astimezone().strftime("%H:%M"), span_min))
        print("  MEASURED tokens   %s (input %s, cache write %s, cache read %s, output %s)" % (
            fmt(t["tokens"]), fmt(t["input"]), fmt(t["cache_write"]), fmt(t["cache_read"]), fmt(t["output"])))
        print("  MEASURED dollars  %s at list price; weighted %s" % (money(t["usd"]), fmt(t["weighted"])))
        for mdl, u in sorted(t["usd_by_model"].items(), key=lambda x: -x[1]):
            print("    %-24s %s, %d requests" % (mdl, money(u), t["models"].get(mdl, 0)))
        if pts is not None:
            print("  ESTIMATED plan    %.2f points of %s (%s)" % (pts, window, how))
        print("  Last %d minutes   %s, %d requests: %s an hour" % (a.recent, money(rt["usd"]), rt["requests"], money(rate * 60)))
        e = (m or {}).get("windows", {}).get(window)
        lim = tc.read_limits(tc.default_claude_dir(), tc.default_codex_dir()).get("claude") or {}
        used = next((x["used_pct"] for x in lim.get("windows", []) if x["window"] == window), None)
        if e and rate > 0 and used is not None:
            stop = float(standards_value("stop_at_plan_pct", 90))
            left = max(0.0, stop - used) * e["usd_per_point_median"]
            print("  ESTIMATED at this pace: %s is at %g%%; %s of usage (%.1f hours) to reach %g%%" % (
                window, used, money(left), left / rate / 60.0, stop))
        return 0
    rows = []
    allusd = sum((totals(v)["usd"] or 0) for v in per.values()) or 1.0
    for sid, rs in per.items():
        t = totals(rs)
        pts, _how = point_value(t["usd_by_model"], window, m)
        rows.append((max(r["ts"] for r in rs), sid, t, pts))
    rows.sort(key=lambda x: x[0], reverse=True)
    print("%-10s %-12s %9s %14s %10s %7s %10s  %s" % ("session", "last request", "requests", "tokens", "list $", "share",
                                                       "points*", "models"))
    for last, sid, t, pts in rows[:a.limit]:
        print("%-10s %-12s %9d %14s %10s %6.1f%% %10s  %s" % (
            sid[:8], last.astimezone().strftime("%m-%d %H:%M"), t["requests"], fmt(t["tokens"]), money(t["usd"]),
            100.0 * (t["usd"] or 0) / allusd, "-" if pts is None else "%.2f" % pts,
            ", ".join(sorted(k.replace("claude-", "") for k in t["models"]))))
    print("* ESTIMATED points of %s from the calibration model (`evaluator.py model`). Usage outside this machine's "
          "logs is not listed; record it with `evaluator.py external`." % window)
    return 0


def standards_value(key, default=None):
    for path in (os.path.join(ddir(), "standards.json"),):
        try:
            with open(path, encoding="utf-8") as f:
                v = json.load(f).get(key)
                if v not in (None, ""):
                    return v
        except (OSError, ValueError):
            pass
    return default


# ------------------------------------------------------------------ account

def settings_value(key):
    for path in (os.path.join(tc.default_claude_dir(), "settings.json"),):
        try:
            with open(path, "r", encoding="utf-8") as f:
                v = json.load(f).get(key)
            if v is not None:
                return v
        except (OSError, ValueError, AttributeError):
            pass
    return None


def auth_summary():
    exe = shutil.which("claude")
    if not exe:
        return {}
    try:
        r = subprocess.run([exe, "auth", "status", "--json"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        d = json.loads(r.stdout.decode("utf-8", "replace"))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {}
    keep = ("loggedIn", "authMethod", "apiProvider", "subscriptionType", "plan", "planType", "rateLimitTier")
    return dict((k, d[k]) for k in keep if k in d and not isinstance(d[k], (dict, list)))


def capacities():
    caps = {}
    for name in ("bench.jsonl", "calibrations.jsonl"):
        for row in read_jsonl(hpath(name)):
            for m, c in (row.get("capacity") or {}).items():
                caps[m] = c
    return caps


def cmd_account(a):
    cfg = config()
    if a.plan:
        cfg["plan"] = a.plan.strip().lower()
        cfg["plan_set_at"] = iso()
        save_config(cfg)
        print("Plan label set to '%s'. Every calibration and benchmark from now on is filed under it." % cfg["plan"])
    if a.probe:
        try:
            tc.probe(tc.default_claude_dir())
        except SystemExit:
            print("(no fresh reading: see the message above)")
    lim = tc.read_limits(tc.default_claude_dir(), tc.default_codex_dir())["claude"]
    allr = read_jsonl(os.path.join(ddir(), "statusline.jsonl"))
    last = next((r for r in reversed(allr) if r.get("overage_status") is not None), None) or (allr[-1] if allr else {})
    auth = auth_summary()
    ver = claude_version()
    recs = log_records()
    oldest = min((r["ts"] for r in recs), default=None)
    keep_days = settings_value("cleanupPeriodDays")
    caps = capacities()
    snap = {"ts": iso(), "plan": cfg.get("plan") or "unlabelled", "claude_code": ver, "auth": auth,
            "windows": [w["window"] for w in (lim or {}).get("windows", [])],
            "status": last.get("status"), "overage_status": last.get("overage_status"),
            "using_overage": last.get("using_overage"), "capacity": caps,
            "log_retention_days": keep_days if keep_days is not None else "default (30)",
            "oldest_log": oldest.isoformat() if oldest else None}
    snap["id"] = row_id(snap)
    append("account.jsonl", snap)
    print("Plan label        %s%s" % (snap["plan"], "" if cfg.get("plan") else
                                       "  (set it: evaluator.py account --plan pro|max-5x|max-20x|ultra|team|free|...)"))
    print("Claude Code       %s; sign-in %s, provider %s" % (ver or "not found", auth.get("authMethod", "?"), auth.get("apiProvider", "?")))
    if not lim:
        print("Plan windows      no reading yet (run with --probe; with an API key there are no plan windows)")
    else:
        for w in lim["windows"]:
            print("Plan window       %-14s %s%% used, resets %s" % (w["window"], ("%g" % float(w["used_pct"])) if w["used_pct"] is not None else "?",
                                                                 w["resets_at_local"] or "?"))
        print("Limit status      %s; extra usage (overage) %s%s" % (
            last.get("status") or "?", last.get("overage_status") or "?",
            "" if last.get("using_overage") is None else (", in use" if last.get("using_overage") else ", not in use")))
    if caps:
        for m, c in sorted(caps.items()):
            print("Model capacity    %-22s context %s tokens, output up to %s per request" % (
                m, fmt(c.get("context_window")) if c.get("context_window") else "?",
                fmt(c.get("max_output_tokens")) if c.get("max_output_tokens") else "?"))
    else:
        print("Model capacity    unknown until a calibration or benchmark has run")
    print("Local logs        oldest request %s; Claude Code keeps logs %s days (setting cleanupPeriodDays)" % (
        oldest.astimezone().strftime("%Y-%m-%d %H:%M") if oldest else "none", keep_days if keep_days is not None else "30 (default)"))
    cal = [r for r in read_jsonl(hpath("calibrations.jsonl")) if r.get("plan") == snap["plan"]]
    if cal:
        print("Calibrations      %d for this plan; `evaluator.py compare --by plan` shows them" % len(cal))
    else:
        print("Calibrations      none for this plan yet: `evaluator.py percent` (free) or `evaluator.py calibrate` (1 to 2 points)")
    return 0


# ------------------------------------------------------------------ workloads and benchmark tasks

LOREM = ("river stone harbor lantern meadow copper signal orbit willow ember canyon falcon garden ledger marble "
         "pepper quartz saddle timber velvet anchor beacon cobalt drift").split()


def words(rng, n):
    return " ".join(rng.choice(LOREM) for _ in range(n))


def write_files(root, files):
    for rel, body in files.items():
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(body)


def workload(name, unit):
    """(prompt, files, allowlist or None) for one calibration unit. Fixed text, so units are comparable over
    time; the unit number only defeats prompt caching where fresh input is the point."""
    rng = random.Random(7)
    if name == "agentic":
        files = dict(("notes/part%d.txt" % i, "\n".join(words(rng, 14) for _ in range(40)) + "\n") for i in (1, 2, 3))
        prompt = ("The folder notes/ holds three text files. Use python3 to count the words in each file, read each "
                  "file, and write report.md with the three word counts and a one-sentence description of each "
                  "file. Then reply with the total word count only.")
        return prompt, files, "Bash(python3 *) Read Write"
    if name == "output":
        return ("Write an explanatory essay of about 1,200 words on how ocean tides work, for a general reader. "
                "Plain prose, no headings."), {}, None
    if name == "input":
        body = "\n".join("%d %s" % (i, words(rng, 12)) for i in range(2500))
        return ("Unit %d. Below is a numbered list. Reply with only the number of lines that contain the word "
                "'harbor'.\n\n%s" % (unit, body)), {}, None
    die("Unknown workload %s (agentic, output or input)." % name)


def csv_task(rng):
    regions = {"north": [], "south": [], "west": []}
    truth = {}
    files = {}
    for reg in regions:
        lines, total = ["date,sku,units,price"], 0
        for i in range(60):
            d = "2026-%02d-%02d" % (rng.randint(1, 12), rng.randint(1, 28))
            sku = "SKU%03d" % rng.randint(1, 25)
            price = rng.randint(199, 9999) / 100.0
            units = "" if i % 13 == 5 else str(rng.randint(1, 9))
            pad = "  " if i % 7 == 3 else ""
            lines.append("%s,%s,%s,%s%.2f%s" % (d, sku, units, pad, price, pad))
            if units:
                total += int(units) * round(price * 100)
        files["data/%s.csv" % reg] = "\n".join(lines) + "\n"
        truth[reg] = total / 100.0
    return files, truth


def definition_task(rng):
    lines, total = ["order_id,date,status,amount"], 0
    for i in range(1, 121):
        month = rng.randint(1, 6)
        st = rng.choice(["paid"] * 6 + ["refund"] * 2 + ["cancelled"] * 2)
        amt = rng.randint(1000, 50000) / 100.0
        if st == "refund":
            amt = -amt
        lines.append("%d,2026-%02d-%02d,%s,%.2f" % (i, month, rng.randint(1, 28), st, amt))
        if month <= 3 and st in ("paid", "refund"):
            total += round(amt * 100)
    readme = ("# Orders data dictionary\n\n- amount: order value in USD. Refund rows carry a negative amount.\n"
              "- status: paid, refund or cancelled.\n- **Revenue** is paid amounts plus refunds (refunds are "
              "negative). Cancelled orders are not revenue.\n- Quarters are calendar quarters (Q1 = January to "
              "March).\n")
    return {"data/orders.csv": "\n".join(lines) + "\n", "data/README.md": readme}, total / 100.0


STATS_PY = '''def median(xs):
    """Median of a non-empty list of numbers."""
    n = len(xs)
    return xs[n // 2]


def parse_duration(text):
    """Seconds in a duration such as '1h30m', '45s' or '2h5s'."""
    units = {"h": 3600, "m": 60, "s": 1}
    total, num = 0, ""
    for ch in text:
        if ch.isdigit():
            num += ch
        else:
            total += int(num) * units[ch]
    return total
'''

TEST_PY = '''from stats import median, parse_duration
assert median([3, 1, 2]) == 2
assert median([4, 1, 3, 2]) == 2.5
assert parse_duration("1h30m") == 5400
assert parse_duration("45s") == 45
print("ok")
'''

HIDDEN = '''import sys
sys.path.insert(0, sys.argv[1])
from stats import median, parse_duration
assert median([5]) == 5
assert median([9, 7, 8, 1, 2, 3]) == 5.0
assert median([2, 2, 1]) == 2
assert parse_duration("2h5s") == 7205
assert parse_duration("10m10s") == 610
assert parse_duration("3h") == 10800
print("HIDDEN OK")
'''


def bench_tasks():
    """The fixed benchmark tasks, ordered by level (1 very simple to 10 extremely hard). Each task: prompt, files,
    allowlist, grader, level, suite. The four v1 tasks are defined here; the six v2 tasks are in bench_suite2.py; the
    v3 tasks (`spare`) are in bench_suite3.py: two that each `replace` a v1 task, and three that are the version
    without tools (`notools_of`) of the level 4, 5 and 6 tasks. The v4 tasks (`spare`, `remake_of`) are in bench_suite4.py:
    the three v3 tasks that did not separate the models, made again larger. Change no task without a new suite name
    for it: comparisons are only made between runs of the same task text (its hash), and the v1 hashes are the
    December 2026 baseline."""
    tasks = {}
    files, truth = csv_task(random.Random(11))

    def grade_csv(root, text):
        try:
            with open(os.path.join(root, "out", "summary.json"), "r", encoding="utf-8") as f:
                got = json.load(f)
            return all(abs(float(got[k]) - v) < 0.011 for k, v in truth.items()) and len(got) == len(truth)
        except (OSError, ValueError, KeyError, TypeError):
            return False
    tasks["csv-merge"] = {
        "prompt": "Clean the three CSV files in data/: drop rows whose units field is empty; some prices have spaces "
                  "around them. Then write out/summary.json, a JSON object that maps each region (the file name "
                  "without .csv) to its revenue (units times price), rounded to cents. Reply DONE when finished.",
        "files": files, "allow": "Bash(python3 *) Read Write Glob", "grade": grade_csv, "kind": "agentic, several steps",
        "level": 6}
    dfiles, dtruth = definition_task(random.Random(23))

    def grade_def(root, text):
        nums = []
        for line in (text or "").splitlines():
            t = line.strip().strip("*`$ ").replace(",", "").replace("$", "")
            if re.fullmatch(r"-?\d+(\.\d+)?", t):
                nums.append(float(t))
        if not nums:
            nums = [float(x.replace(",", "")) for x in re.findall(r"-?\d[\d,]*\.\d+|-?\d[\d,]{3,}", text or "")][-1:]
        return bool(nums) and abs(nums[-1] - dtruth) < 0.011
    tasks["definition"] = {
        "prompt": "What was the first-quarter revenue in data/orders.csv? Reply with the number only, to the cent.",
        "files": dfiles, "allow": "Bash(python3 *) Read Glob", "grade": grade_def,
        "kind": "answer depends on a definition beside the data", "level": 4}

    def grade_fix(root, text):
        hidden = os.path.join(root, "..", "hidden_check.py")
        with open(hidden, "w", encoding="utf-8") as f:
            f.write(HIDDEN)
        try:
            r = subprocess.run([sys.executable, hidden, root], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
            return b"HIDDEN OK" in r.stdout
        except (OSError, subprocess.TimeoutExpired):
            return False
    tasks["bugfix"] = {
        "prompt": "stats.py has bugs. Fix them so that `python3 test_stats.py` passes, and so that the functions are "
                  "correct for any valid input, not only the tested ones. Do not edit test_stats.py. Reply DONE.",
        "files": {"stats.py": STATS_PY, "test_stats.py": TEST_PY}, "allow": "Bash(python3 *) Read Edit Write",
        "grade": grade_fix, "kind": "code fix with hidden tests", "level": 5}

    def grade_essay(root, text):
        n = len((text or "").split())
        return 250 <= n <= 650
    tasks["explain"] = {
        "prompt": "In about 400 words of plain prose, explain how a hash map handles collisions. No headings or lists.",
        "files": {}, "allow": None, "grade": grade_essay, "kind": "writing, no tools", "level": 3}
    for t in tasks.values():
        t["suite"] = SUITE
    tasks.update(bench_suite2.tasks())
    tasks.update(bench_suite3.tasks(csv_files=tasks["csv-merge"]["files"]))
    tasks.update(bench_suite4.tasks())
    tasks = dict(sorted(tasks.items(), key=lambda kv: (bool(kv[1].get("spare")), kv[1]["level"])))
    for name, t in tasks.items():
        h = hashlib.sha256()
        h.update((t["suite"] + name + t["prompt"] + str(t["allow"])).encode("utf-8"))
        for rel in sorted(t["files"]):
            h.update(rel.encode("utf-8") + t["files"][rel].encode("utf-8"))
        t["hash"] = h.hexdigest()[:12]
    return tasks


# ------------------------------------------------------------------ calibrate

def floor_pct(x):
    return int(math.floor(float(x) + 1e-9))


def cmd_calibrate(a):
    plan = plan_label()
    prompt0, files, allow = workload(a.workload, 0)
    print("Calibration: %s workload on %s%s, %d workers, until %s moved by %d full point(s) after its first tick. "
          "This spends real plan usage: up to about %d points of the slowest window, and more of a faster one "
          "(stops at %d%% used in any window, after %d minutes or at %s list price)." % (
              a.workload, a.model, (" at " + a.effort) if a.effort else "", a.workers,
              "each window" if a.window == "all" else a.window, a.points, a.points + 1, a.stop_at,
              a.max_minutes, money(a.max_usd)))
    if plan == "unlabelled":
        print("Note: no plan label set; the result is filed as 'unlabelled' (evaluator.py account --plan NAME).")
    started = now()
    deadline = time.time() + 60 * a.max_minutes
    state = {"start": {}, "max": {}, "spent": 0.0, "units": 0, "errors": 0, "stop": None, "capacity": {}, "denials": 0,
             "done": []}
    work = tempfile.mkdtemp(prefix="tbr-cal-")

    def unit(n):
        d = os.path.join(work, "u%d" % n)
        os.makedirs(d)
        p, fl, al = workload(a.workload, n)
        write_files(d, fl)
        r = run_claude(p, d, a.model, a.effort, al, timeout=600, source="calibrate")
        shutil.rmtree(d, ignore_errors=True)
        return r

    def update(r):
        state["done"].append((now(), float(r.get("cost_usd") or 0)))
        state["units"] += 1
        state["spent"] += float(r.get("cost_usd") or 0)
        state["denials"] += r.get("denials") or 0
        state["capacity"].update(r.get("capacity") or {})
        if r.get("is_error"):
            state["errors"] += 1
        for rec in r["readings"]:
            if rec.get("status") not in (None, "allowed", "allowed_warning"):
                state["stop"] = "Claude Code reported limit status '%s'" % rec.get("status")
            for k, v in rec.items():
                if k.endswith("_pct") and v is not None:
                    w = k[:-4]
                    state["start"].setdefault(w, float(v))
                    state["max"][w] = max(state["max"].get(w, 0.0), float(v))

    def finished():
        if not state["max"]:
            return False
        targets = list(state["max"]) if a.window == "all" else [a.window]
        for w in targets:
            if w not in state["max"]:
                return False
            if floor_pct(state["max"][w]) - floor_pct(state["start"][w]) < a.points + 1:
                return False
        return True

    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        running = set(pool.submit(unit, i) for i in range(a.workers))
        n = a.workers
        while running:
            done = next(as_completed(running))
            running.discard(done)
            update(done.result())
            if state["units"] % 10 == 0:
                print("  %d units, %s spent; readings %s" % (state["units"], money(state["spent"]), ", ".join(
                    "%s %g%%" % (w, v) for w, v in sorted(state["max"].items()))), flush=True)
            if state["stop"] is None:
                if finished():
                    state["stop"] = "done"
                elif any(v >= a.stop_at for v in state["max"].values()):
                    state["stop"] = "a window reached %d%% used" % a.stop_at
                elif time.time() > deadline:
                    state["stop"] = "time limit (%d minutes)" % a.max_minutes
                elif state["spent"] >= a.max_usd:
                    state["stop"] = "list-price limit %s" % money(a.max_usd)
                elif state["errors"] >= 3 and state["errors"] * 2 > state["units"]:
                    state["stop"] = "Claude Code runs are failing"
                elif not state["max"] and state["units"] >= a.workers:
                    state["stop"] = "Claude Code reports no plan windows (an API key has none)"
            if state["stop"] is None:
                running.add(pool.submit(unit, n))
                n += 1
    shutil.rmtree(work, ignore_errors=True)
    ended = now()
    print("Stopped: %s. %d units, %s at list price (Claude Code's own figure)." % (state["stop"], state["units"], money(state["spent"])))
    rows = readings(since=started - timedelta(minutes=10), until=ended + timedelta(minutes=1))
    recs = [r for r in log_records() if started - timedelta(minutes=15) <= r["ts"] <= ended + timedelta(minutes=1)]
    ivs = [iv for iv in point_intervals(rows, recs) if tc.parse_ts(iv["start"]) >= started - timedelta(minutes=1)]
    for iv in ivs:
        t1, t2 = tc.parse_ts(iv["start"]), tc.parse_ts(iv["end"])
        mine = [c for t, c in state["done"] if t1 <= t <= t2]
        # The workload's own share of the stretch: the rest is other usage on this machine (e.g. an open session).
        iv["calibration_units"] = {"units": len(mine), "usd": round(sum(mine), 6)}
    show_intervals(ivs)
    for iv in ivs:
        share = iv["calibration_units"]["usd"] / iv["certain"]["usd"] if iv["certain"].get("usd") else None
        print("  %s %d->%d%%: %d calibration units finished inside it, %s of the %s measured there%s." % (
            iv["window"], iv["from_pct"], iv["to_pct"], iv["calibration_units"]["units"], money(iv["calibration_units"]["usd"]),
            money(iv["certain"].get("usd")), "" if share is None else " (%.0f%%; the rest is other usage on this machine)" % (100 * share)))
    moved = dict((w, round(state["max"][w] - state["start"][w], 4)) for w in state["max"])
    row = {"ts": iso(started), "ended": iso(ended), "kind": "calibration", "plan": plan, "claude_code": claude_version(),
           "model": a.model, "effort": a.effort, "workload": a.workload, "suite": SUITE, "units": state["units"],
           "unit_cost_usd": round(state["spent"] / max(1, state["units"]), 6), "spent_usd": round(state["spent"], 6),
           "stop": state["stop"], "moved_points": moved, "start_pct": state["start"], "denials": state["denials"],
           "capacity": state["capacity"], "intervals": ivs}
    row["id"] = row_id(row)
    append("calibrations.jsonl", row)
    for w in sorted(state["max"]):
        mine = [iv for iv in ivs if iv["window"] == w]
        if mine:
            pp = per_point(mine[0])
            lo, hi = pp["usd"]
            per_unit = state["spent"] / max(1, state["units"])
            print("%s: one point = %s to %s of list-price usage, about %s to %s units of this workload; a full window "
                  "(100 points) = %s to %s." % (w, money(lo), money(hi), fmt(lo / per_unit) if lo and per_unit else "?",
                                                fmt(hi / per_unit) if hi and per_unit else "?",
                                                money(100 * lo) if lo else "?", money(100 * hi) if hi else "?"))
        else:
            print("%s: moved %g points in the run; no full point between two ticks was observed." % (w, moved[w]))
    print("Saved to %s." % tc.show_path(hpath("calibrations.jsonl")))
    refresh_model()
    return 0 if state["stop"] == "done" else 1


def cmd_percent(a):
    since = None
    if a.since != "all":
        m = re.fullmatch(r"(\d+)([mhdw])", a.since)
        if not m:
            die("--since takes all or a span such as 12h, 7d, 4w.")
        since = now() - timedelta(seconds=int(m.group(1)) * tc.UNIT_SECONDS[m.group(2)])
    rows = readings(since=since)
    recs = log_records()
    ivs = point_intervals(rows, recs, [a.window] if a.window else None, whole=a.whole)
    if a.json:
        print(json.dumps(ivs, indent=1, default=str))
    else:
        print("%d readings%s; plan '%s'." % (len(rows), "" if since is None else " since %s" % since.astimezone().strftime("%Y-%m-%d %H:%M"), plan_label()))
        show_intervals(ivs, a.coarse, a.detail)
    ivs = [iv for iv in ivs if a.coarse or not iv.get("coarse")]
    if a.save and ivs:
        # Points already on file are recomputed from the logs (so they gain what later versions record, such as the
        # dollars per model and other sources' usage), keeping what only the original run knew.
        fresh = dict(((iv["window"], iv["period_resets_at"], iv["from_pct"], iv["to_pct"]), iv) for iv in ivs)
        old_rows = read_jsonl(hpath("calibrations.jsonl"))
        updated = 0
        for r in old_rows:
            for i, iv in enumerate(r.get("intervals") or []):
                k = (iv.get("window"), iv.get("period_resets_at"), iv.get("from_pct"), iv.get("to_pct"))
                if k in fresh and fresh[k]["certain"] != iv.get("certain"):
                    keep = dict((x, iv[x]) for x in ("calibration_units",) if x in iv)
                    r["intervals"][i] = dict(fresh[k], **keep)
                    updated += 1
        if updated:
            with LOCK:
                tmp = hpath("calibrations.jsonl") + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    for r in old_rows:
                        f.write(json.dumps(r, sort_keys=True, default=str) + "\n")
                os.replace(tmp, hpath("calibrations.jsonl"))
            print("Recomputed %d point(s) already on file." % updated)
        have = set()
        for r in old_rows:
            for iv in r.get("intervals") or []:
                have.add((iv.get("window"), iv.get("period_resets_at"), iv.get("from_pct"), iv.get("to_pct")))
        new = [iv for iv in ivs if (iv["window"], iv["period_resets_at"], iv["from_pct"], iv["to_pct"]) not in have]
        if new:
            row = {"ts": iso(), "kind": "observed-whole" if a.whole else "observed", "plan": plan_label(), "claude_code": claude_version(),
                   "workload": "observed", "model": "mixed", "effort": None, "intervals": new}
            row["id"] = row_id(row)
            append("calibrations.jsonl", row)
        print("Saved %d new interval(s) to %s." % (len(new), tc.show_path(hpath("calibrations.jsonl"))))
        refresh_model()
    return 0


# ------------------------------------------------------------------ bench

def bench_stop_reason(readings, stop_at):
    """Why a benchmark must stop launching runs, from the plan readings of the run that just finished, else None.
    Every session on the account shares the plan limit, so this is the reading of the whole account."""
    for rec in readings or []:
        if rec.get("using_overage"):
            return "the account is using extra usage (overage)"
        if rec.get("status") not in (None, "allowed", "allowed_warning"):
            return "the plan limit status is %s" % rec.get("status")
        for k, v in rec.items():
            if k.endswith("_pct") and stop_at is not None and isinstance(v, (int, float)) and v >= stop_at:
                return "%s usage is %s%%, at or above the stop of %s%%" % (k[:-4], fmt(v, 1), fmt(stop_at, 1))
    return None


def grade_result(g):
    """A grader's answer as (passed, checks, note). A grader returns a bool, or (bool, {check: bool}) or
    (bool, {check: bool}, note): the checks say what a run got right, the note why not."""
    if isinstance(g, tuple):
        checks = g[1] if len(g) > 1 and isinstance(g[1], dict) and g[1] else None
        note = g[2] if len(g) > 2 and g[2] else None
        return bool(g[0]), (dict((str(k), bool(v)) for k, v in checks.items()) if checks else None), note
    return bool(g), None, None


def task_names(tasks, spec):
    """The task names a `--tasks` value stands for, in order and without repeats: `all` (the ten ladder tasks), `ladder2`
    (the ladder with the two v3 tasks in place of the level 4 and 5 tasks they replace), `notools` (the three tasks that
    are the version without tools of levels 4, 5 and 6), or task names; separated by commas, any mix of these."""
    names = []
    for part in [x.strip() for x in str(spec).split(",") if x.strip()]:
        names += (ladder_names(tasks) if part == "all" else ladder_names(tasks, True) if part == "ladder2" else
                  [n for n, t in tasks.items() if t.get("notools_of")] if part == "notools" else [part])
    return list(dict.fromkeys(names))


def ladder_names(tasks, ladder2=False):
    """The ten ladder tasks, in order. With ladder2, each task that a spare task `replaces` is swapped for it."""
    names = [n for n in tasks if not tasks[n].get("spare")]
    if ladder2:
        swap = dict((t["replaces"], n) for n, t in tasks.items() if t.get("replaces"))
        names = [swap.get(n, n) for n in names]
    return names


def bench_row(job, r, passed, t, tasks, plan, ver, run, checks=None, note=None):
    """The history row of one benchmark run: what was asked, what ran, and its tokens (session log first)."""
    name, model, effort, i = job
    recs = session_records(r["session"])
    tot = totals(recs)
    cc = [sum(x[k] for x in r["usage"].values()) for k in range(4)]   # Claude Code's own totals for the run
    if recs:
        source = "session log"
    else:   # the log was not found: fall back to Claude Code's own cumulative figures
        tot.update({"input": cc[0], "cache_write": cc[1], "cache_read": cc[2], "output": cc[3], "tokens": sum(cc),
                    "requests": None})
        source = "claude code totals"
    logged = sorted(set(x.get("effort", "unknown") for x in recs if not x.get("unlogged")))
    reason = None
    if r["timed_out"]:
        reason = "timeout"
    elif r["is_error"] and "budget" in str(r.get("subtype") or ""):
        reason = "budget cut-off"
    elif r["is_error"] and "max_turns" in str(r.get("subtype") or ""):
        reason = "max turns"
    elif r["is_error"] and "output token maximum" in (str(r.get("text") or "") + str(r.get("error") or "")):
        reason = "output limit"   # the reply ran past the model's largest reply: the run's own failure, not retried
    row = {"ts": iso(), "kind": "bench", "suite": t["suite"], "task": name, "level": t["level"], "task_hash": t["hash"],
           "model_asked": model, "effort_asked": effort, "models": sorted(r["usage"]) or sorted(tot["models"]),
           "efforts_in_log": logged, "repeat": i, "passed": bool(passed), "is_error": r["is_error"], "seconds": r["seconds"],
           "claude_code_usd": r["cost_usd"], "turns": r["turns"], "denials": r["denials"], "plan": plan,
           "claude_code": ver, "capacity": r["capacity"], "plan_readings": r["readings"][-1:] or None,
           "run": run, "source": source, "by_model": r["usage"] or None,
           "claude_code_tokens": {"input": cc[0], "cache_write": cc[1], "cache_read": cc[2], "output": cc[3],
                                  "tokens": sum(cc)} if r["usage"] else None}
    if reason:
        row["fail_reason"] = reason
    if checks:   # what the run got right, check by check, even when it did not pass
        row["checks"] = checks
        row["score"] = round(sum(1 for v in checks.values() if v) / float(len(checks)), 4)
    if note:
        row["grade_note"] = str(note)[:500]
    if r.get("subtype"):
        row["subtype"] = r["subtype"]
    row.update(dict((k, tot[k]) for k in ("requests", "input", "cache_write", "cache_read", "output", "tokens", "weighted", "usd")))
    # thinking is part of output; the split shows what each model and effort (helpers included) really used
    row.update({"thinking": tot.get("thinking") if recs else None, "web_searches": tot.get("web_searches") if recs else None,
                "by_model_effort": tot.get("by_model_effort") if recs else None})
    row["id"] = row_id(row)
    return row


def cmd_bench(a):
    tasks = bench_tasks()
    if a.list:
        print("%-5s %-24s %-5s %-6s %s" % ("level", "task", "suite", "tools", "what it is"))
        for n, t in tasks.items():
            where = ("  [spare" + ("; replaces %s in --tasks ladder2" % t["replaces"] if t.get("replaces") else "") +
                     ("; the version of %s without tools, in --tasks notools" % t["notools_of"] if t.get("notools_of") else "") +
                     "]") if t.get("spare") else ""
            print("%-5d %-24s %-5s %-6s %s%s" % (t["level"], n, t["suite"], "yes" if t["allow"] else "no", t["kind"], where))
        return 0
    names = task_names(tasks, a.tasks)
    for n in names:
        if n not in tasks:
            die("Unknown task %s. Tasks: %s." % (n, ", ".join(tasks)))
    models = [m.strip() for m in a.models.split(",") if m.strip()]
    efforts = [e.strip() for e in a.efforts.split(",") if e.strip()] or [None]
    # One repeat of everything before the next repeat, cheapest settings first (models and efforts in the order
    # given): a run that is stopped early still holds a complete, comparable set.
    jobs = [(t, m, e, i) for i in range(1, a.repeat + 1) for m in models for e in efforts for t in names]
    run = a.run or ("bench-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"))
    key = lambda r: (r.get("task"), r.get("model_asked"), r.get("effort_asked"), r.get("repeat"))  # noqa: E731
    before = [r for r in read_jsonl(hpath("bench.jsonl")) if r.get("run") == run] if a.run else []
    have = set(key(r) for r in before)
    todo = [j for j in jobs if j not in have]
    stop_at = a.stop_at if a.stop_at is not None else float(standards_value("stop_at_plan_pct", 90))
    print("Benchmark run %s: %d runs (%s x %s x %s x %d)%s. This spends real usage." % (
        run, len(todo), ",".join(names), ",".join(models), ",".join(e or "default" for e in efforts), a.repeat,
        ", %d already saved and skipped" % (len(jobs) - len(todo)) if len(todo) != len(jobs) else ""))
    print("Each run is saved as soon as it finishes; `--run %s` again continues where this stops. No new run starts "
          "once any plan window reads %s%% or more, or the account is on extra usage." % (run, fmt(stop_at, 1)), flush=True)
    plan, ver = plan_label(), claude_version()
    work = tempfile.mkdtemp(prefix="tbr-bench-")
    halt = {"why": None, "errors": 0}
    out, failed = [], []

    def one(job):
        if halt["why"]:
            return job, None, None
        name, model, effort, i = job
        t = tasks[name]
        base = os.path.join(work, "%s-%s-%s-%d" % (name, model, effort or "default", i))
        root = os.path.join(base, "task")
        os.makedirs(root)
        write_files(root, t["files"])
        r = run_claude(t["prompt"], root, model, effort, t["allow"], timeout=a.timeout, source="bench",
                       max_usd=a.max_usd_per_run)
        passed, checks, note = False, None, None
        if not (r["is_error"] or r["timed_out"]) or t.get("checks_on_error"):
            try:
                passed, checks, note = grade_result(t["grade"](root, r["text"]))
            except Exception:   # a grader must never take the run's measurements down with it
                passed, checks, note = False, None, None
        if r["is_error"] or r["timed_out"]:
            passed = False   # a run that ended in an error never passes; its checks (if the task grades them) still show how far it got
        row = bench_row(job, r, passed, t, tasks, plan, ver, run, checks=checks, note=note)
        shutil.rmtree(base, ignore_errors=True)
        return job, r, row

    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        for fut in as_completed([pool.submit(one, j) for j in todo]):
            job, r, row = fut.result()
            if r is None:
                continue
            # An error that is not the task's own (no time-out, no budget cut-off) is not a result: it is filed apart
            # and the run is tried again by the next `--run` of the same name.
            infra = r["is_error"] and not row.get("fail_reason")
            if infra:
                row["error"] = (r.get("error") or r.get("text") or "")[:300]
                append("bench_errors.jsonl", row)
                failed.append(row)
                halt["errors"] += 1
                if halt["errors"] >= a.max_errors and not halt["why"]:
                    halt["why"] = "%d runs in a row ended in an error (last: %s)" % (halt["errors"], row["error"][:120])
            else:
                halt["errors"] = 0
                append("bench.jsonl", row)
                out.append(row)
            why = bench_stop_reason(r["readings"], stop_at)
            if why and not halt["why"]:
                halt["why"] = why
            print("  L%-2d %-12s %-7s %-7s run %d: %s, %s tokens (in %s, cache write %s, cache read %s, out %s), %s, %ss" % (
                row["level"], job[0], job[1], job[2] or "default", job[3],
                "ERROR (will retry)" if infra else ("passed" if row["passed"] else "FAILED" + (" (%s)" % row["fail_reason"] if row.get("fail_reason") else "")),
                fmt(row.get("tokens")), fmt(row.get("input")), fmt(row.get("cache_write")), fmt(row.get("cache_read")),
                fmt(row.get("output")), money(row.get("usd") if row.get("usd") is not None else r["cost_usd"]), r["seconds"]), flush=True)
    shutil.rmtree(work, ignore_errors=True)
    summarize_bench(before + out)
    summarize_checks(before + out)
    left = len(todo) - len(out)
    print("Saved %d runs to %s%s." % (len(out), tc.show_path(hpath("bench.jsonl")),
                                      " (%d in this run name so far)" % len(before + out) if before else ""))
    if halt["why"]:
        print("STOPPED EARLY: %s. %d runs were not done. Continue later with the same command and `--run %s`." % (
            halt["why"], left, run))
    elif failed:
        print("%d runs ended in an error and were not counted (see %s). The same command with `--run %s` tries them again." % (
            len(failed), tc.show_path(hpath("bench_errors.jsonl")), run))
    else:
        print("Run the same command next month and `evaluator.py compare` shows any change.")
    return 3 if halt["why"] else (4 if failed else 0)


def median(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2.0


def summarize_bench(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[(r["task"], r["model_asked"], r.get("effort_asked") or "default")].append(r)
    order = dict((n, i) for i, n in enumerate(bench_tasks()))
    scored = any(r.get("score") is not None for r in rows)
    print("%-24s %-8s %-8s %4s %6s %9s %11s %9s %9s %10s %10s%s" % ("task", "model", "effort", "runs", "passed", "requests",
                                                                   "tokens", "output", "thinking", "weighted", "list $",
                                                                   " %6s" % "score" if scored else ""))
    for (task, m, e), rs in sorted(groups.items(), key=lambda kv: (order.get(kv[0][0], 99), kv[0])):
        sc = [r["score"] for r in rs if r.get("score") is not None]
        think = [r.get("thinking") for r in rs if r.get("thinking") is not None]
        print("%-24s %-8s %-8s %4d %6s %9s %11s %9s %9s %10s %10s%s" % (
            task, m, e, len(rs), "%d/%d" % (sum(1 for r in rs if r["passed"]), len(rs)),
            fmt(median([r.get("requests") for r in rs])), fmt(median([r.get("tokens") for r in rs])),
            fmt(median([r.get("output") for r in rs])), fmt(median(think)) if think else "-",
            fmt(median([r.get("weighted") for r in rs])), money(median([r.get("usd") or r.get("claude_code_usd") for r in rs])),
            (" %6s" % ("%d%%" % round(100 * sum(sc) / len(sc)) if sc else "")) if scored else ""))


def summarize_checks(rows):
    """For tasks whose graders report checks: how often each check passed, for each model. Nothing is printed for
    runs of other tasks."""
    by_task = defaultdict(list)
    for r in rows:
        if r.get("checks"):
            by_task[r["task"]].append(r)
    order = dict((n, i) for i, n in enumerate(bench_tasks()))
    for task in sorted(by_task, key=lambda n: order.get(n, 99)):
        rs = by_task[task]
        models = sorted(set(r["model_asked"] for r in rs))
        names = []
        for r in rs:
            for k in r["checks"]:
                if k not in names:
                    names.append(k)
        print("\nChecks of %s (passed/runs, for each model; a run's checks are saved even when it fails):" % task)
        print("  %-28s %s" % ("check", " ".join("%9s" % m for m in models)))
        for k in names:
            cells = []
            for m in models:
                sub = [r for r in rs if r["model_asked"] == m and k in r["checks"]]
                cells.append("%9s" % ("%d/%d" % (sum(1 for r in sub if r["checks"][k]), len(sub)) if sub else "-"))
            print("  %-28s %s" % (k, " ".join(cells)))


# ------------------------------------------------------------------ compare

def period_key(ts, period, split=None):
    t = tc.parse_ts(ts)
    if t is None:
        return "?"
    if split is not None:
        return "before %s" % split.date() if t < split else "from %s" % split.date()
    t = t.astimezone()
    if period == "month":
        return t.strftime("%Y-%m")
    if period == "week":
        y, w, _ = t.isocalendar()
        return "%d-W%02d" % (y, w)
    if period == "day":
        return t.strftime("%Y-%m-%d")
    m = re.fullmatch(r"(\d+)d", period)
    if m:
        days = int(m.group(1))
        n = int(t.timestamp() // (86400 * days))
        start = datetime.fromtimestamp(n * 86400 * days, UTC).astimezone()
        return "%s+%dd" % (start.strftime("%Y-%m-%d"), days)
    die("--period must be month, week, day or Nd (e.g. 14d).")


def perm_test(xs, ys, iters=20000):
    """Two-sided permutation p-value for a difference in means: exact enumeration when small, else a fixed-seed
    sample. Means, not medians: with four runs a period a median ignores the outer runs, so even a complete
    separation of the two periods could not reach p < 0.05. The change itself is still reported on medians."""
    if len(xs) < 2 or len(ys) < 2:
        return None
    mean = lambda v: sum(v) / float(len(v))
    obs = abs(mean(xs) - mean(ys))
    pool = list(xs) + list(ys)
    n = len(xs)
    combos = math.comb(len(pool), n) if hasattr(math, "comb") else None
    hits = total = 0
    if combos is not None and combos <= iters:
        for idx in itertools.combinations(range(len(pool)), n):
            s = set(idx)
            a = [pool[i] for i in idx]
            b = [pool[i] for i in range(len(pool)) if i not in s]
            total += 1
            hits += abs(mean(a) - mean(b)) >= obs - 1e-12
    else:
        rng = random.Random(1)
        for _ in range(iters):
            rng.shuffle(pool)
            total += 1
            hits += abs(mean(pool[:n]) - mean(pool[n:])) >= obs - 1e-12
    return hits / float(total)


def gather(name, dirs):
    rows, seen = [], set()
    paths = [hpath(name)]
    for d in dirs or []:
        for root, _dirs, files in os.walk(d):
            if name in files:
                paths.append(os.path.join(root, name))
    for p in paths:
        for r in read_jsonl(p):
            key = r.get("id") or row_id(r)
            if key not in seen:
                seen.add(key)
                rows.append(r)
    return rows


def verdict(prev, cur):
    if len(prev) < 3 or len(cur) < 3:
        return "too few runs (3 per period needed)"
    p = perm_test(prev, cur)
    change = (median(cur) - median(prev)) / median(prev) if median(prev) else None
    if p is not None and p < 0.05 and change is not None and abs(change) >= 0.10:
        return "CHANGED %+.0f%% (p=%.3f)" % (100 * change, p)
    return "no clear change (%+.0f%%, p=%.2f)" % (100 * (change or 0), p if p is not None else 1)


def work_label(row):
    w = row.get("workload") or "observed"
    if w == "observed" or not row.get("model"):
        return w + " (whatever ran)" if w == "observed" else w
    return "%s on %s/%s" % (w, row["model"], row.get("effort") or "default")


def cmd_compare(a):
    split = tc.parse_ts(a.split) if a.split else None
    if a.split and split is None:
        die("--split needs a date, e.g. 2026-12-01.")
    if a.by in ("task", "all"):
        rows = [r for r in gather("bench.jsonl", a.data) if not r.get("is_error")]
        if a.task:
            rows = [r for r in rows if r["task"] == a.task]
        groups = defaultdict(lambda: defaultdict(list))
        for r in rows:
            key = (r["task"], r["task_hash"], r["model_asked"], r.get("effort_asked") or "default")
            groups[key][period_key(r["ts"], a.period, split)].append(r)
        print("Benchmark cost by %s (median per run; a change is flagged when p < 0.05 and the median moved 10%% or more)" % (
            "before/after %s" % split.date() if split else a.period))
        if not groups:
            print("  no benchmark runs yet: `evaluator.py bench`")
        for key, per in sorted(groups.items()):
            print("\n%s (task %s) on %s, effort %s" % (key[0], key[1], key[2], key[3]))
            print("  %-16s %4s %7s %9s %11s %10s %10s  %s" % ("period", "runs", "passed", "requests", "tokens", "weighted", "list $", "tokens vs previous period"))
            prev = None
            for pk in sorted(per):
                rs = per[pk]
                toks = [r.get("tokens") for r in rs if r.get("tokens") is not None]
                v = "" if prev is None else verdict(prev, toks)
                print("  %-16s %4d %7s %9s %11s %10s %10s  %s" % (
                    pk, len(rs), "%d/%d" % (sum(1 for r in rs if r["passed"]), len(rs)),
                    fmt(median([r.get("requests") for r in rs])), fmt(median(toks)),
                    fmt(median([r.get("weighted") for r in rs])), money(median([r.get("usd") or r.get("claude_code_usd") for r in rs])), v))
                prev = toks
    if a.by in ("plan", "all"):
        cal = gather("calibrations.jsonl", a.data)
        bench = [r for r in gather("bench.jsonl", a.data) if not r.get("is_error")]
        table = defaultdict(lambda: defaultdict(list))
        work_model = {}
        for row in cal:
            for iv in row.get("intervals") or []:
                pp = per_point(iv)
                if pp["usd"][0] is None or iv.get("coarse"):
                    continue
                pk = period_key(row["ts"], a.period, split)
                # the workload is part of the key: a point's dollar value depends on the model mix and the work
                work_model[work_label(row)] = row.get("model") if row.get("workload") not in (None, "observed") else None
                table[(row.get("plan") or "unlabelled", iv["window"], work_label(row))][pk].append({
                    "usd": (pp["usd"][0] + pp["usd"][1]) / 2.0, "weighted": (pp["weighted"][0] + pp["weighted"][1]) / 2.0,
                    "tokens": (pp["tokens"][0] + pp["tokens"][1]) / 2.0, "minutes": iv["minutes"] / iv["points"],
                    "workload": row.get("workload")})
        print("\nWhat one point of each plan window is worth (midpoint of each measured range; median over intervals)")
        if not table:
            print("  no calibrations yet: `evaluator.py percent --save` (free) or `evaluator.py calibrate`")
        task_cost = defaultdict(list)
        for r in bench:
            task_cost[(r["task"], r["model_asked"], r.get("effort_asked") or "default")].append(r.get("usd") or r.get("claude_code_usd"))
        for (plan, window, work), per in sorted(table.items()):
            print("\nplan %s, window %s, workload %s" % (plan, window, work))
            print("  %-16s %9s %11s %13s %14s %10s  %s" % ("period", "intervals", "$ / point", "weighted / pt", "tokens / pt",
                                                         "min / pt", "$ per point vs previous period"))
            prev = None
            for pk in sorted(per):
                xs = per[pk]
                usd = [x["usd"] for x in xs]
                v = "" if prev is None else verdict(prev, usd)
                mins = [x["minutes"] for x in xs if x.get("minutes") is not None]
                print("  %-16s %9d %11s %13s %14s %10s  %s" % (pk, len(xs), money(median(usd)), fmt(median([x["weighted"] for x in xs])),
                                                              fmt(median([x["tokens"] for x in xs])),
                                                              "%.1f" % median(mins) if mins else "-", v))
                prev = usd
            last = per[sorted(per)[-1]]
            pt = median([x["usd"] for x in last])
            # A point's dollar value depends on the model, so a calibration on one model prices only that model's runs.
            same = [k for k in sorted(task_cost) if work_model.get(work) in (None, k[1])]
            if pt and same:
                print("  one benchmark run as a share of this window%s:" % (
                    "" if work_model.get(work) is None else " (%s runs only; calibrate on another model for its runs)" % work_model[work]))
                for key in same:
                    costs = task_cost[key]
                    c = median(costs)
                    if c:
                        # A window is 100 points, so a run costing c is c / (100 pt) of it, i.e. c / pt percent.
                        print("    %-11s %-8s %-8s %7.3f%% of the window (%s a run, %s a point); about %s runs fill it" % (
                            key[0], key[1], key[2], c / pt, money(c), money(pt), fmt(100.0 * pt / c)))
    return 0


# ------------------------------------------------------------------ history, reading, export, platforms

def cmd_history(a):
    recs = log_records()
    if not recs:
        print("No Claude Code logs on this machine.")
    else:
        first, last = min(r["ts"] for r in recs), max(r["ts"] for r in recs)
        keep = settings_value("cleanupPeriodDays")
        print("Local Claude Code logs: %d requests in %d sessions, %s to %s." % (
            len(recs), len(set(r["session"] for r in recs)), first.astimezone().strftime("%Y-%m-%d %H:%M"),
            last.astimezone().strftime("%Y-%m-%d %H:%M")))
        print("Claude Code deletes logs after %s days of inactivity (setting cleanupPeriodDays in ~/.claude/settings.json). "
              "Raise it (e.g. 365) to keep more history, or `evaluator.py export` regularly.\n" % (keep if keep is not None else "30 (default)"))
        span = a.span
        if span is None:
            days = (last - first).total_seconds() / 86400.0
            span = "1h" if days <= 2 else ("1d" if days <= 120 else "1w")
        args = ["--tool", "claude", "--since", a.since, "--span", span, "--cost"]
        if a.by:
            args += ["--by", a.by]
        tc.cmd_usage(args)
    rows = readings()
    if rows:
        daily = defaultdict(dict)
        for t, w, pct, _reset, _st in rows:
            d = t.astimezone().strftime("%Y-%m-%d")
            daily[d][w] = max(daily[d].get(w, 0.0), pct)
        wins = sorted(set(r[1] for r in rows))
        print("\nPlan readings, highest per day (%d readings)" % len(rows))
        print("  %-10s " % "day" + " ".join("%12s" % w for w in wins))
        for d in sorted(daily):
            print("  %-10s " % d + " ".join("%12s" % (("%g%%" % daily[d][w]) if w in daily[d] else "-") for w in wins))
    for name, what in (("bench.jsonl", "benchmark runs"), ("calibrations.jsonl", "calibrations"),
                       ("tasks.jsonl", "task reports"), ("account.jsonl", "account snapshots")):
        n = len(read_jsonl(hpath(name)))
        if n:
            print("History: %d %s (%s)" % (n, what, tc.show_path(hpath(name))))
    return 0


def cmd_reading(a):
    try:
        pct = float(str(a.pct).rstrip("%"))
    except ValueError:
        die("Give the percentage you see, e.g. 37 or 37%.")
    rec = {"source": "manual", "platform": a.platform, "ts": iso(), a.window + "_pct": pct}
    if a.resets:
        t = tc.parse_ts(a.resets)
        if t is None:
            die("--resets needs a time, e.g. 2026-12-13T11:00.")
        rec[a.window + "_resets_at"] = int(t.timestamp())
    record_reading(rec)
    print("Recorded %s %g%% (%s, %s)." % (a.window, pct, a.platform, rec["ts"]))
    return 0


def daily_usage(recs, with_projects):
    rows = defaultdict(lambda: [0, 0, 0, 0, 0, 0.0, 0.0, True, 0, 0])
    for r in recs:
        key = (r["ts"].astimezone().strftime("%Y-%m-%d"), r["model"], r.get("effort", "unknown"),
               tc.show_path(r["project"]) if with_projects else "")
        x = rows[key]
        x[0] += 1
        for i in range(4):
            x[1 + i] += r["v"][i]
        x[5] += tc.rec_effective(r)
        usd = tc.rec_usd(r)
        if usd is None:
            x[7] = False
        else:
            x[6] += usd
        x[8] += tc.num(r.get("thinking"))
        x[9] += tc.num(r.get("searches"))
    return rows


def cmd_export(a):
    dest = os.path.join(os.path.abspath(a.to), a.label)
    os.makedirs(dest, exist_ok=True)
    recs = log_records()
    rows = daily_usage(recs, a.with_projects)
    with open(os.path.join(dest, "usage_daily.csv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("date,model,effort,%srequests,input,cache_write,cache_read,output,weighted,usd,thinking,web_searches\n" % (
            "project," if a.with_projects else ""))
        for (d, m, e, p), x in sorted(rows.items()):
            f.write(",".join([d, m, e] + ([p.replace(",", " ")] if a.with_projects else []) +
                             [str(x[0])] + [str(int(v)) for v in x[1:5]] + [str(int(round(x[5]))), ("%.6f" % x[6]) if x[7] else "",
                                                                            str(x[8]), str(x[9])]) + "\n")
    keep = ("ts", "source", "platform", "status", "overage_status", "using_overage", "limit_type")
    with open(os.path.join(dest, "readings.jsonl"), "w", encoding="utf-8") as f:
        base = os.path.join(ddir(), "statusline.jsonl")
        for path in (base + ".1", base):
            for d in read_jsonl(path):
                out = dict((k, v) for k, v in d.items() if k in keep or k.endswith(("_pct", "_resets_at", "_status")))
                if any(k.endswith("_pct") for k in out):
                    f.write(json.dumps(out, sort_keys=True) + "\n")
    copied = []
    for name in ("bench.jsonl", "calibrations.jsonl", "tasks.jsonl", "account.jsonl"):
        src = hpath(name)
        if os.path.exists(src):
            merged = dict(((r.get("id") or row_id(r)), r) for r in read_jsonl(os.path.join(dest, name)) + read_jsonl(src))
            with open(os.path.join(dest, name), "w", encoding="utf-8") as f:
                for r in sorted(merged.values(), key=lambda r: r.get("ts") or ""):
                    if not a.with_projects:
                        r = dict((k, v) for k, v in r.items() if k not in ("project", "root"))
                    f.write(json.dumps(r, sort_keys=True) + "\n")
            copied.append(name)
    with open(os.path.join(dest, "README.md"), "w", encoding="utf-8") as f:
        f.write("# Token evaluator data: %s\n\nWritten by `evaluator.py export` on %s. Plan label: %s.\n\n"
                "- usage_daily.csv: requests and tokens per day, model and effort, from Claude Code's local logs; "
                "weighted tokens and list-price dollars as token_counter.py computes them.\n"
                "- readings.jsonl: every plan reading (percent used and reset time per window).\n"
                "- bench.jsonl, calibrations.jsonl, tasks.jsonl, account.jsonl: evaluator history.\n\n"
                "Compare several machines or plans: `evaluator.py compare --data <this repository>`.\n" % (a.label, iso(), plan_label()))
    print("Exported %d days x models of usage, readings and %s to %s." % (len(rows), ", ".join(copied) or "no history", dest))
    if a.git:
        top = os.path.abspath(a.to)
        try:
            subprocess.run(["git", "-C", top, "add", "--", a.label], check=True)
            r = subprocess.run(["git", "-C", top, "commit", "-q", "-m", "Token evaluator data: %s, %s" % (a.label, datetime.now().date())],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            print("git: %s" % ("committed" if r.returncode == 0 else "nothing new to commit"))
            if a.push:
                subprocess.run(["git", "-C", top, "push"], check=True)
                print("git: pushed")
        except (OSError, subprocess.CalledProcessError) as e:
            die("git failed in %s: %s" % (top, e), 1)
    return 0


PLATFORMS = [
    ("Claude Code in a terminal or IDE", "full", "every request is in ~/.claude/projects; plan readings from the "
     "status line logger or `limits --probe`; all commands work"),
    ("Claude Code in the Claude desktop app", "full", "the same logs on the same computer"),
    ("Claude Code on the web (cloud sessions)", "full, while the session lasts", "logs live in the session's "
     "container and go when it ends: run `evaluator.py export --to <repo> --git --push` before it does"),
    ("Claude apps: chat on web, desktop and mobile", "plan % only", "no token logs on your computer. Read Settings > "
     "Usage and record it with `evaluator.py reading`; the explain-usage skill, where listed, gives measured token "
     "totals inside a conversation. The skill itself runs there if uploaded (Settings > Capabilities > Skills)"),
    ("Agent SDK and the API", "per request", "each response's usage block; no plan windows with an API key"),
]


def cmd_platforms(a):
    for name, level, how in PLATFORMS:
        print("%s\n  measured: %s\n  %s\n" % (name, level, how))
    print("Usage on every platform signed in to the same account moves the same plan reading, but only Claude Code's "
          "usage is in the local logs. So calibrate while the other platforms are idle, and read a calibration's "
          "'calibration units finished inside it' share: well under 100% means something else was spending. Whether "
          "a point buys as much in chat as in Claude Code was not measured.")
    return 0


# ------------------------------------------------------------------ main

def main(argv=None):
    ap = argparse.ArgumentParser(description="Baseline evaluator: plan points, fixed-task costs and their change over time.")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("account")
    p.add_argument("--plan", help="label for this account's plan, e.g. free, pro, max-5x, max-20x, ultra, team")
    p.add_argument("--probe", action="store_true", help="take a fresh plan reading (one small Haiku request)")
    p = sub.add_parser("calibrate")
    p.add_argument("--points", type=int, default=1)
    p.add_argument("--model", default="sonnet")
    p.add_argument("--effort", default="low")
    p.add_argument("--workload", default="agentic", choices=("agentic", "output", "input"))
    p.add_argument("--workers", type=int, default=6)
    p.add_argument("--window", default="all")
    p.add_argument("--stop-at", type=float, default=90.0, help="stop when any window reaches this %% used")
    p.add_argument("--max-usd", type=float, default=60.0, help="stop at this list-price spend")
    p.add_argument("--max-minutes", type=float, default=90.0)
    p = sub.add_parser("percent")
    p.add_argument("--window")
    p.add_argument("--since", default="all")
    p.add_argument("--save", action="store_true", help="file the intervals as observed calibrations for this plan")
    p.add_argument("--json", action="store_true")
    p.add_argument("--coarse", action="store_true", help="also show stretches whose ticks are poorly placed")
    p.add_argument("--detail", action="store_true", help="under each stretch, the tokens of one point by model and "
                   "effort (input, cache writes, cache reads, output, thinking)")
    p.add_argument("--whole", action="store_true", help="one stretch per reset period, first tick to last: for "
                   "other sources whose running totals are minutes or hours apart")
    p = sub.add_parser("bench")
    p.add_argument("--tasks", default="all", help="all (the ten ladder tasks), ladder2 (the ladder with the two v3 tasks "
                   "in place of the level 4 and 5 tasks they replace), notools (the levels 4, 5 and 6 tasks without "
                   "tools) or task names; separated by commas, any mix of these (see --list)")
    p.add_argument("--models", default="haiku,sonnet")
    p.add_argument("--efforts", default="")
    p.add_argument("--repeat", type=int, default=3)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--timeout", type=int, default=900, help="seconds per run; a run past it is stopped and counted as failed")
    p.add_argument("--run", help="a name for this benchmark run; the same name again skips what is already saved and "
                                 "retries what ended in an error")
    p.add_argument("--stop-at", type=float, help="start no new run once any plan window reads this percent or more "
                                                 "(default: the stop_at_plan_pct standard, 90)")
    p.add_argument("--max-usd-per-run", type=float, help="Claude Code's own --max-budget-usd for each run; a run that "
                                                         "hits it is counted as failed, with its tokens")
    p.add_argument("--max-errors", type=int, default=6, help="stop after this many runs in a row end in an error")
    p.add_argument("--list", action="store_true", help="list the tasks with their levels and exit (spends nothing)")
    p = sub.add_parser("compare")
    p.add_argument("--by", default="all", choices=("task", "plan", "all"))
    p.add_argument("--period", default="month")
    p.add_argument("--split", help="compare before and after this date instead of by period")
    p.add_argument("--task")
    p.add_argument("--data", action="append", help="also read history from this folder (e.g. an export repository)")
    p = sub.add_parser("history")
    p.add_argument("--since", default="all")
    p.add_argument("--span")
    p.add_argument("--by", choices=("model", "effort", "project", "session"))
    p = sub.add_parser("reading")
    p.add_argument("pct")
    p.add_argument("--window", required=True, help="five_hour, seven_day, or the name the app shows")
    p.add_argument("--resets")
    p.add_argument("--platform", default="claude.ai")
    p = sub.add_parser("export")
    p.add_argument("--to", required=True)
    p.add_argument("--label", default="this-machine")
    p.add_argument("--git", action="store_true")
    p.add_argument("--push", action="store_true")
    p.add_argument("--with-projects", action="store_true")
    sub.add_parser("platforms")
    p = sub.add_parser("external", help="running totals of another session, computer or app on the same account")
    p.add_argument("action", choices=["add", "list"])
    p.add_argument("--source", help="a name for it, e.g. opus-max-session, laptop, phone")
    p.add_argument("--json", nargs="?", const="-", help="a pasted session record or usage block (- or no value: stdin)")
    p.add_argument("--usd", type=float)
    p.add_argument("--input", type=int)
    p.add_argument("--output", type=int)
    p.add_argument("--cache-read", type=int)
    p.add_argument("--cache-write", type=int)
    p.add_argument("--model")
    p.add_argument("--as-of", help="when the total was current (default now; a session record's updated_at)")
    p.add_argument("--idle", action="store_true",
                   help="the source was idle, so an unchanged total at a later time really means no usage in between")
    p = sub.add_parser("calibration", help="enter calibrated figures by hand or from a CSV or JSON file")
    p.add_argument("action", choices=["add", "import"])
    p.add_argument("file", nargs="?", default="-")
    p.add_argument("--window", default="seven_day")
    p.add_argument("--usd-per-point", type=float)
    p.add_argument("--plan")
    p.add_argument("--model")
    p.add_argument("--effort")
    p.add_argument("--note")
    p = sub.add_parser("model", help="the calibration model tbr.py uses automatically")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("sessions", help="usage by session, or one session (--session ID|current) with a projection")
    p.add_argument("--since", default="5h")
    p.add_argument("--session")
    p.add_argument("--window")
    p.add_argument("--recent", type=int, default=30, help="minutes the pace is measured over (default 30)")
    p.add_argument("--limit", type=int, default=20)
    a = ap.parse_args(argv)
    if not a.cmd:
        print(__doc__)
        return 0
    return {"account": cmd_account, "calibrate": cmd_calibrate, "percent": cmd_percent, "bench": cmd_bench,
            "compare": cmd_compare, "history": cmd_history, "reading": cmd_reading, "export": cmd_export,
            "platforms": cmd_platforms, "external": cmd_external, "calibration": cmd_calibration, "model": cmd_model,
            "sessions": cmd_sessions}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
