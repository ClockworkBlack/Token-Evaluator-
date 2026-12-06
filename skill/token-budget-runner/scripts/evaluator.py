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
                                                 run the fixed benchmark tasks; every run goes to history
  evaluator.py compare [--period month|week|day|Nd] [--by task|plan] [--data DIR ...] [--split DATE]
                                                 changes in task cost and in what a plan point is worth
  evaluator.py history [--since all] [--span 1d] [--by model]
                                                 the longest usage history the local logs hold, plan readings by day
  evaluator.py reading PCT --window NAME [--resets TIME] [--platform claude.ai|mobile|desktop]
                                                 record a reading you see in Settings > Usage (apps with no logs)
  evaluator.py export --to DIR [--label NAME] [--git] [--push] [--with-projects]
                                                 copy history and daily usage (numbers only) to a folder or git repo
  evaluator.py platforms                         what can be measured on each Claude platform

Records live in the data folder ($TBR_DATA_DIR, else <Claude folder>/token-budget-runner): statusline.jsonl
(every plan reading), history/*.jsonl (account, calibrations, bench, tasks). Nothing personal is written: no
e-mail, account or organisation id, prompt text or file contents.

Python 3.8+, standard library only. Commands that run Claude Code spend real usage and say so first.
"""
import argparse
import hashlib
import itertools
import json
import math
import os
import random
import re
import shutil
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

def run_claude(prompt, cwd, model, effort=None, allow=None, timeout=900, source="evaluator"):
    """One `claude -p` run. Returns Claude Code's own figures for it and every plan reading it reported.
    allow=None runs with no tools; otherwise acceptEdits plus that allowlist (nothing else is approved)."""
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
    t0 = time.time()
    res = {"session": None, "model": None, "usage": {}, "cost_usd": None, "turns": None, "is_error": True,
           "text": "", "readings": [], "capacity": {}, "denials": 0, "seconds": None, "error": None}
    try:
        p = subprocess.Popen(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
    except OSError as e:
        res["error"] = str(e)
        return res
    timer = threading.Timer(timeout, p.kill)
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
                res["text"] = d.get("result") or ""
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


def log_records():
    """Every request in this machine's Claude Code logs (token_counter's records)."""
    ns = argparse.Namespace(tool="claude", claude_dir=tc.default_claude_dir(), codex_dir=tc.default_codex_dir())
    try:
        return tc.load(ns, tc.new_stats(), {})
    except SystemExit:
        return []


def totals(recs):
    v = [0] * 6
    usd, priced, eff, out = 0.0, True, 0.0, 0
    models = defaultdict(int)
    for r in recs:
        for i in range(6):
            v[i] += r["v"][i]
        e = tc.list_usd(r["v"], r["model"])
        if e is None:
            priced = False
        else:
            usd += e
        eff += tc.effective(r["v"], r["model"])
        models[r["model"]] += 1
    return {"requests": len(recs), "input": v[0], "cache_write": v[1], "cache_read": v[2], "output": v[3],
            "tokens": v[0] + v[1] + v[2] + v[3], "weighted": round(eff), "usd": round(usd, 6) if priced else None,
            "models": dict(models)}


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


def point_intervals(rows, recs, windows=None):
    """For each window, every stretch between two observed ticks of the same period, with the local usage in it.
    'certain' counts requests surely inside the stretch, 'possible' those that may be."""
    claude = [r for r in recs if r.get("tool", "claude") == "claude"]
    out = []
    for w in sorted(set(r[1] for r in rows)):
        if windows and w not in windows:
            continue
        tk = ticks(rows, w)
        for (p1, l1, lo1, hi1), (p2, l2, lo2, hi2) in zip(tk, tk[1:]):
            if p1 != p2 or l2 <= l1:
                continue
            points = l2 - l1
            certain = totals([r for r in claude if hi1 <= r["ts"] <= lo2]) if hi1 <= lo2 else totals([])
            possible = totals([r for r in claude if lo1 <= r["ts"] <= hi2])
            unc = max((hi1 - lo1).total_seconds(), (hi2 - lo2).total_seconds())
            span = ((hi2 - lo2) / 2 + lo2 - (lo1 + (hi1 - lo1) / 2)).total_seconds()
            out.append({"window": w, "period_resets_at": p1, "from_pct": l1, "to_pct": l2, "points": points,
                        "start": hi1.isoformat(), "end": lo2.isoformat(), "minutes": round(span / 60.0, 1),
                        "tick_uncertainty_seconds": round(unc, 1),
                        # Too coarse to use: the ticks could not be placed closely enough to pin down the usage, i.e.
                        # nothing is certainly inside, or what may be inside exceeds what certainly is by over 25%.
                        "coarse": coarse_range(certain, possible),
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


def show_intervals(ivs, show_coarse=False):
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
    print("Ranges: requests certainly inside the stretch to requests possibly inside. Usage of the same account on "
          "other machines or in the Claude apps also moves the reading and is not in these figures, so true "
          "figures per point are at least these.")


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
    """The fixed benchmark suite. Each task: prompt, files, allowlist, grader. Change nothing here without
    bumping SUITE: comparisons are only made between runs of the same task text (its hash)."""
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
        "files": files, "allow": "Bash(python3 *) Read Write Glob", "grade": grade_csv, "kind": "agentic, several steps"}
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
        "kind": "answer depends on a definition beside the data"}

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
        "grade": grade_fix, "kind": "code fix with hidden tests"}

    def grade_essay(root, text):
        n = len((text or "").split())
        return 250 <= n <= 650
    tasks["explain"] = {
        "prompt": "In about 400 words of plain prose, explain how a hash map handles collisions. No headings or lists.",
        "files": {}, "allow": None, "grade": grade_essay, "kind": "writing, no tools"}
    for name, t in tasks.items():
        h = hashlib.sha256()
        h.update((SUITE + name + t["prompt"] + str(t["allow"])).encode("utf-8"))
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
    ivs = point_intervals(rows, recs, [a.window] if a.window else None)
    if a.json:
        print(json.dumps(ivs, indent=1, default=str))
    else:
        print("%d readings%s; plan '%s'." % (len(rows), "" if since is None else " since %s" % since.astimezone().strftime("%Y-%m-%d %H:%M"), plan_label()))
        show_intervals(ivs, a.coarse)
    ivs = [iv for iv in ivs if a.coarse or not iv.get("coarse")]
    if a.save and ivs:
        have = set()
        for r in read_jsonl(hpath("calibrations.jsonl")):
            for iv in r.get("intervals") or []:
                have.add((iv.get("window"), iv.get("period_resets_at"), iv.get("from_pct"), iv.get("to_pct")))
        new = [iv for iv in ivs if (iv["window"], iv["period_resets_at"], iv["from_pct"], iv["to_pct"]) not in have]
        if new:
            row = {"ts": iso(), "kind": "observed", "plan": plan_label(), "claude_code": claude_version(),
                   "workload": "observed", "model": "mixed", "effort": None, "intervals": new}
            row["id"] = row_id(row)
            append("calibrations.jsonl", row)
        print("Saved %d new interval(s) to %s." % (len(new), tc.show_path(hpath("calibrations.jsonl"))))
    return 0


# ------------------------------------------------------------------ bench

def cmd_bench(a):
    tasks = bench_tasks()
    names = list(tasks) if a.tasks == "all" else [t.strip() for t in a.tasks.split(",")]
    for n in names:
        if n not in tasks:
            die("Unknown task %s. Tasks: %s." % (n, ", ".join(tasks)))
    models = [m.strip() for m in a.models.split(",") if m.strip()]
    efforts = [e.strip() for e in a.efforts.split(",") if e.strip()] or [None]
    jobs = [(t, m, e, i) for t in names for m in models for e in efforts for i in range(1, a.repeat + 1)]
    print("Benchmark %s: %d runs (%s x %s x %s x %d). This spends real usage." % (
        SUITE, len(jobs), ",".join(names), ",".join(models), ",".join(e or "default" for e in efforts), a.repeat))
    plan, ver = plan_label(), claude_version()
    work = tempfile.mkdtemp(prefix="tbr-bench-")
    started = now()

    def one(job):
        name, model, effort, i = job
        t = tasks[name]
        base = os.path.join(work, "%s-%s-%s-%d" % (name, model, effort or "default", i))
        root = os.path.join(base, "task")
        os.makedirs(root)
        write_files(root, t["files"])
        r = run_claude(t["prompt"], root, model, effort, t["allow"], timeout=a.timeout, source="bench")
        passed = False if r["is_error"] else t["grade"](root, r["text"])
        shutil.rmtree(base, ignore_errors=True)
        return job, r, passed

    done = []
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        for fut in as_completed([pool.submit(one, j) for j in jobs]):
            job, r, passed = fut.result()
            done.append((job, r, passed))
            print("  %-10s %-8s %-8s run %d: %s, %s, %ss" % (job[0], job[1], job[2] or "default", job[3],
                                                             "passed" if passed else "FAILED", money(r["cost_usd"]), r["seconds"]), flush=True)
    shutil.rmtree(work, ignore_errors=True)
    by_session = defaultdict(list)
    for rec in log_records():
        if rec["ts"] >= started - timedelta(minutes=1):
            by_session[rec["session"]].append(rec)
    out = []
    for (name, model, effort, i), r, passed in done:
        recs = by_session.get(r["session"], [])
        t = totals(recs)
        if not recs:   # the log was not found: fall back to Claude Code's own cumulative figures
            v = [sum(x[k] for x in r["usage"].values()) for k in range(4)]
            t.update({"input": v[0], "cache_write": v[1], "cache_read": v[2], "output": v[3], "tokens": sum(v),
                      "requests": None, "source": "claude code totals"})
        efforts = sorted(set(x.get("effort", "unknown") for x in recs if not x.get("unlogged")))
        row = {"ts": iso(), "kind": "bench", "suite": SUITE, "task": name, "task_hash": tasks[name]["hash"],
               "model_asked": model, "effort_asked": effort, "models": sorted(r["usage"]), "efforts_in_log": efforts,
               "repeat": i, "passed": passed, "is_error": r["is_error"], "seconds": r["seconds"],
               "claude_code_usd": r["cost_usd"], "turns": r["turns"], "denials": r["denials"], "plan": plan,
               "claude_code": ver, "capacity": r["capacity"], "plan_readings": r["readings"][-1:] or None}
        row.update(dict((k, t[k]) for k in ("requests", "input", "cache_write", "cache_read", "output", "tokens", "weighted", "usd")))
        row["id"] = row_id(row)
        append("bench.jsonl", row)
        out.append(row)
    summarize_bench(out)
    print("Saved %d runs to %s. Run the same command next month and `evaluator.py compare` shows any change." % (
        len(out), tc.show_path(hpath("bench.jsonl"))))
    return 0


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
    print("%-11s %-8s %-8s %4s %6s %9s %11s %10s %10s" % ("task", "model", "effort", "runs", "passed", "requests",
                                                         "tokens", "weighted", "list $"))
    for (task, m, e), rs in sorted(groups.items()):
        print("%-11s %-8s %-8s %4d %6s %9s %11s %10s %10s" % (
            task, m, e, len(rs), "%d/%d" % (sum(1 for r in rs if r["passed"]), len(rs)),
            fmt(median([r.get("requests") for r in rs])), fmt(median([r.get("tokens") for r in rs])),
            fmt(median([r.get("weighted") for r in rs])), money(median([r.get("usd") or r.get("claude_code_usd") for r in rs]))))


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
    rows = defaultdict(lambda: [0, 0, 0, 0, 0, 0.0, 0.0, True])
    for r in recs:
        key = (r["ts"].astimezone().strftime("%Y-%m-%d"), r["model"], r.get("effort", "unknown"),
               tc.show_path(r["project"]) if with_projects else "")
        x = rows[key]
        x[0] += 1
        for i in range(4):
            x[1 + i] += r["v"][i]
        x[5] += tc.effective(r["v"], r["model"])
        usd = tc.list_usd(r["v"], r["model"])
        if usd is None:
            x[7] = False
        else:
            x[6] += usd
    return rows


def cmd_export(a):
    dest = os.path.join(os.path.abspath(a.to), a.label)
    os.makedirs(dest, exist_ok=True)
    recs = log_records()
    rows = daily_usage(recs, a.with_projects)
    with open(os.path.join(dest, "usage_daily.csv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("date,model,effort,%srequests,input,cache_write,cache_read,output,weighted,usd\n" % ("project," if a.with_projects else ""))
        for (d, m, e, p), x in sorted(rows.items()):
            f.write(",".join([d, m, e] + ([p.replace(",", " ")] if a.with_projects else []) +
                             [str(x[0])] + [str(int(v)) for v in x[1:5]] + [str(int(round(x[5]))), ("%.6f" % x[6]) if x[7] else ""]) + "\n")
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
    p = sub.add_parser("bench")
    p.add_argument("--tasks", default="all")
    p.add_argument("--models", default="haiku,sonnet")
    p.add_argument("--efforts", default="")
    p.add_argument("--repeat", type=int, default=3)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--timeout", type=int, default=900)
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
    a = ap.parse_args(argv)
    if not a.cmd:
        print(__doc__)
        return 0
    return {"account": cmd_account, "calibrate": cmd_calibrate, "percent": cmd_percent, "bench": cmd_bench,
            "compare": cmd_compare, "history": cmd_history, "reading": cmd_reading, "export": cmd_export,
            "platforms": cmd_platforms}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
