#!/usr/bin/env python3
"""Self-test for the token-budget-runner scripts.

Builds synthetic Claude Code logs, Codex logs and a status line log in a
temporary folder, runs every script against them, and compares the results with
answers worked out independently here. Touches nothing outside the temp folder.

  python3 selftest.py          run all checks (exit 0 = all passed)
  python3 selftest.py -v       also list the checks that passed
  python3 selftest.py --perf   add a speed test on a 100,000-request log
  python3 selftest.py --live   send ONE small real request through Claude Code (signed in) and
                               check that the counter matches the usage Claude Code itself reports
"""
import csv
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
VERBOSE = "-v" in sys.argv
RESULTS = []
NOW = datetime.now(timezone.utc).replace(microsecond=0)
UTC = timezone.utc


def ok(name, cond, detail=""):
    RESULTS.append((name, bool(cond)))
    if VERBOSE or not cond:
        print(("PASS  " if cond else "FAIL  ") + name + ("" if cond else "  -> " + str(detail)[:600]))


def run(script, args, env=None, stdin=None, cwd=None):
    e = dict(os.environ)
    e.update(env or {})
    r = subprocess.run([sys.executable, os.path.join(HERE, script)] + list(args), input=stdin,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=e, cwd=cwd)
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


def z(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def T(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC)


def write(path, lines, mode="w"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, mode, encoding="utf-8") as f:
        for line in lines:
            f.write(line + "\n")


def csv_rows(out):
    return list(csv.DictReader(io.StringIO(out)))


def sums(rows, cols=("input", "cache_write", "cache_read", "output", "requests")):
    return dict((c, sum(int(r[c]) for r in rows)) for c in cols)


# ------------------------------------------------------------------ Claude data

def crow(mid, ts, cwd, sid, model, v, cc=None, extra=None):
    u = {"input_tokens": v[0], "cache_creation_input_tokens": v[1], "cache_read_input_tokens": v[2],
         "output_tokens": v[3]}
    if cc is not None:
        u["cache_creation"] = {"ephemeral_5m_input_tokens": cc[0], "ephemeral_1h_input_tokens": cc[1]}
    d = {"type": "assistant", "timestamp": ts, "cwd": cwd, "sessionId": sid, "requestId": "req_" + mid,
         "message": {"id": mid, "model": model, "role": "assistant", "usage": u}}
    d.update(extra or {})
    return json.dumps(d)


def build_claude(cdir):
    """Returns the ground truth: message id -> (aware ts, project, session, model, [in, cw, cr, out, w5, w1])."""
    P = os.path.join(cdir, "projects")
    A, B, C, D = "/work/app", "/other/app", "/work/site two", "/work/proj-d"
    S, O, H = "claude-sonnet-5-5", "claude-opus-5-5", "claude-haiku-5-5"
    truth = {}

    def t(mid, ts, proj, sid, model, v):
        truth[mid] = (ts, proj, sid, model, v)

    lines_a = [
        crow("m1", "2026-11-02T14:05:10.5Z", A, "s-a", S, [3, 0, 50000, 10]),                    # streaming partial
        crow("m1", "2026-11-02T14:05:11.2Z", A, "s-a", S, [3, 1200, 50000, 850], (1200, 0)),     # final
        crow("m2", "2026-11-02T14:35:00Z", A, "s-a", S, [2, 977, 316685, 5175], (0, 977)),
        crow("m9", "2026-11-01T05:30:00Z", A, "s-a", S, [1, 0, 100, 10]),   # 01:30 EDT
        crow("m10", "2026-11-01T06:30:00Z", A, "s-a", S, [1, 0, 100, 10]),  # 01:30 EST (repeated hour)
        crow("m11", "2026-11-01T07:10:00Z", A, "s-a", S, [1, 0, 100, 10]),  # 02:10 EST
        crow("syn", "2026-11-02T14:06:00Z", A, "s-a", "<synthetic>", [999, 999, 999, 999],
             extra={"isApiErrorMessage": True}),
        '{"type":"assistant","message":{"usage": {"input_tokens": 5',                              # broken line
        json.dumps({"type": "user", "timestamp": "2026-11-02T14:00:00Z",
                    "message": {"role": "user", "content": "how is my \"usage\" today?"}}),
        json.dumps({"type": "assistant", "message": {"id": "m8", "model": S,                     # no timestamp
                                                     "usage": {"input_tokens": 50, "output_tokens": 50}}}),
    ]
    write(os.path.join(P, "-work-app", "s-a.jsonl"), lines_a)
    # Replay copy written on resume: zeroed counters, later timestamp (GitHub issue #95555 pattern).
    write(os.path.join(P, "-work-app", "s-a-replay.jsonl"), [
        crow("m2", "2026-11-03T09:00:00Z", A, "s-a", S, [0, 0, 0, 0], (0, 977)),
        crow("m3", "2026-11-02T15:10:00Z", A, "s-a", S, [0, 0, 0, 0], (0, 4000)),  # only a zeroed row exists
    ])
    write(os.path.join(P, "-other-app", "s-b.jsonl"), [
        crow("m4", "2026-11-02T15:59:59.999999Z", B, "s-b", O, [10, 0, 20000, 100]),
        crow("m5", "2026-11-02T16:00:00+00:00", B, "s-b", O, [5, 500, 0, 50], (500, 0)),
    ])
    write(os.path.join(P, "-work-site-two", "s-c.jsonl"), [
        crow("m6", "2026-11-03T00:00:00.1234567Z", C, "s-c", H, [1, 0, 1000, 1]),
    ])
    write(os.path.join(P, "-work-site-two", "s-c", "subagents", "agent-1.jsonl"), [
        crow("m7", "2026-11-03T00:20:00Z", C, "s-c", H, [7, 300, 9000, 70], (300, 0), {"isSidechain": True}),
    ])
    sess = [("r1", NOW - timedelta(minutes=40), [2, 39998, 0, 300]),
            ("r2", NOW - timedelta(minutes=31), [1, 999, 40000, 400]),
            ("r3", NOW - timedelta(minutes=20), [2, 1498, 41000, 500]),
            ("r4", NOW - timedelta(minutes=10), [3, 1497, 42500, 600])]
    write(os.path.join(P, "-work-proj-d", "s-sess.jsonl"),
          [crow(mid, z(ts), D, "s-sess", S, v) for mid, ts, v in sess])

    t("m1", T("2026-11-02T14:05:10"), A, "s-a", S, [3, 1200, 50000, 850, 1200, 0])
    t("m2", T("2026-11-02T14:35:00"), A, "s-a", S, [2, 977, 316685, 5175, 0, 977])
    t("m3", T("2026-11-02T15:10:00"), A, "s-a", S, [0, 4000, 0, 0, 0, 4000])
    t("m4", T("2026-11-02T15:59:59"), B, "s-b", O, [10, 0, 20000, 100, 0, 0])
    t("m5", T("2026-11-02T16:00:00"), B, "s-b", O, [5, 500, 0, 50, 500, 0])
    t("m6", T("2026-11-03T00:00:00"), C, "s-c", H, [1, 0, 1000, 1, 0, 0])
    t("m7", T("2026-11-03T00:20:00"), C, "s-c", H, [7, 300, 9000, 70, 300, 0])
    for mid, ts in (("m9", "2026-11-01T05:30:00"), ("m10", "2026-11-01T06:30:00"), ("m11", "2026-11-01T07:10:00")):
        t(mid, T(ts), A, "s-a", S, [1, 0, 100, 10, 0, 0])
    for mid, ts, v in sess:
        t(mid, ts, D, "s-sess", S, v + [0, 0])
    return truth


# ------------------------------------------------------------------ Codex data

def tc_line(ts, tot=None, last=None, rl=None):
    def u(x):
        return None if x is None else dict(zip(("input_tokens", "cached_input_tokens", "output_tokens",
                                                "reasoning_output_tokens", "total_tokens"), x))
    info = None if tot is None and last is None else {"total_token_usage": u(tot), "last_token_usage": u(last),
                                                      "model_context_window": 272000}
    if info is not None:
        info = dict((k, v) for k, v in info.items() if v is not None)
    p = {"type": "token_count", "info": info}
    if rl:
        p["rate_limits"] = rl
    return json.dumps({"timestamp": ts, "type": "event_msg", "payload": p})


def build_codex(xdir, compress):
    e1, e2 = int((NOW + timedelta(hours=1)).timestamp()), int((NOW + timedelta(days=2)).timestamp())
    f1, f2 = int((NOW + timedelta(hours=2)).timestamp()), int((NOW + timedelta(days=3)).timestamp())
    meta = lambda sid: json.dumps({"timestamp": "2026-11-02T15:00:00Z", "type": "session_meta",
                                   "payload": {"id": sid, "cwd": "/work/app", "cli_version": "0.130.0"}})
    ctx = json.dumps({"timestamp": "2026-11-02T15:00:00Z", "type": "turn_context",
                      "payload": {"model": "gpt-5.4", "cwd": "/work/app", "effort": "medium"}})
    base = [
        tc_line("2026-11-02T15:00:01Z", rl={"primary": {"used_percent": 12.5, "window_minutes": 300, "resets_at": e1},
                                            "secondary": {"used_percent": 40, "window_minutes": 10080, "resets_at": e2},
                                            "plan_type": "plus"}),
        tc_line("2026-11-02T15:01:00Z", (16293, 0, 368, 100, 16661), (16293, 0, 368, 100, 16661)),
        tc_line("2026-11-02T15:01:00.500Z", (16293, 0, 368, 100, 16661), (16293, 0, 368, 100, 16661)),  # repeat
        tc_line("2026-11-02T15:02:00Z", (36293, 15000, 868, 200, 37161), (20000, 15000, 500, 100, 20500)),
        tc_line("2026-11-02T15:03:00Z", (60000, 30000, 1000, 250, 61000)),   # no last_token_usage: use the delta
    ]
    write(os.path.join(xdir, "sessions", "2026", "11", "02", "rollout-2026-11-02T10-00-00-aaa.jsonl"),
          [meta("cx-1"), ctx] + base)
    # A fork copied into the archive: replays the same events, then adds one of its own.
    write(os.path.join(xdir, "archived_sessions", "rollout-2026-11-02T10-05-00-bbb.jsonl"),
          [meta("cx-1-fork"), ctx] + base[1:] + [
              tc_line("2026-11-02T15:10:00Z", (70000, 40000, 1100, 300, 71100), (10000, 10000, 100, 50, 10100),
                      rl={"primary": {"used_percent": 20.0, "window_minutes": 300, "resets_at": f1},
                          "secondary": {"used_percent": 41, "window_minutes": 10080, "resets_at": f2},
                          "plan_type": "plus"})])
    truth = {"input": 16293 + 5000 + 8707 + 0, "cache_read": 0 + 15000 + 15000 + 10000,
             "output": 368 + 500 + 132 + 100, "requests": 4, "limits": (20.0, 41, f1, f2)}
    zst = os.path.join(xdir, "sessions", "2026", "11", "03", "rollout-2026-11-03T01-00-00-ccc.jsonl.zst")
    os.makedirs(os.path.dirname(zst), exist_ok=True)
    raw = ("\n".join([meta("cx-z"), ctx, tc_line("2026-11-03T01:00:00Z", (1500, 500, 50, 0, 1550),
                                                 (1500, 500, 50, 0, 1550))]) + "\n").encode()
    data = compress(raw) if compress else None
    with open(zst, "wb") as f:
        f.write(data if data else b"not really zstd")
    if data:
        truth["input"] += 1000
        truth["cache_read"] += 500
        truth["output"] += 50
        truth["requests"] += 1
    truth["zst_readable"] = bool(data)
    return truth


def zstd_compressor():
    try:
        from compression import zstd
        return zstd.compress
    except ImportError:
        pass
    try:
        import zstandard
        return zstandard.ZstdCompressor().compress
    except ImportError:
        pass
    exe = shutil.which("zstd")
    if exe:
        return lambda b: subprocess.run([exe, "-c"], input=b, stdout=subprocess.PIPE).stdout
    return None


def zstd_reader_available():
    """Mirror of what token_counter can read in this Python."""
    try:
        from compression import zstd  # noqa: F401
        return True
    except ImportError:
        pass
    try:
        import zstandard  # noqa: F401
        return True
    except ImportError:
        return bool(shutil.which("zstd"))


# ------------------------------------------------------------------ tests

def test_counter(tmp):
    cdir, xdir = os.path.join(tmp, "claude"), os.path.join(tmp, "codex")
    truth = build_claude(cdir)
    comp = zstd_compressor() if zstd_reader_available() else None
    xt = build_codex(xdir, comp)
    env = {"CLAUDE_CONFIG_DIR": cdir, "CODEX_HOME": xdir, "TZ": "America/New_York",
           "CLAUDE_CODE_SESSION_ID": "s-sess"}
    tc = lambda *a: run("token_counter.py", a, env)

    # Totals, all Claude data.
    code, out, err = tc("--tool", "claude", "--since", "all", "--utc", "--csv")
    rows = csv_rows(out)
    exp = dict((c, sum(v[4][i] for v in truth.values())) for i, c in enumerate(("input", "cache_write", "cache_read", "output")))
    exp["requests"] = len(truth)
    ok("claude: totals across all logs match ground truth", code == 0 and sums(rows) == exp, (code, sums(rows), exp, err))

    # One message: streaming duplicate kept at its final value, effective weighting.
    code, out, _ = tc("--tool", "claude", "--project", "/work/app", "--since", "2026-11-02T14:00Z",
                      "--until", "2026-11-02T14:30Z", "--utc", "--effective", "--csv")
    r = csv_rows(out)
    # Sonnet 5.5: 3 + 1.25 x 1,200 + 0.05 x 50,000 + 5 x 850 = 8,253 weighted; x $2 per million = $0.0165
    want = {"input": "3", "cache_write": "1200", "cache_read": "50000", "output": "850", "effective": "8253", "requests": "1"}
    ok("claude: streaming rows merged to final values; effective = 8,253", len(r) == 1 and all(r[0][k] == v for k, v in want.items()), r)
    code, out, _ = tc("--tool", "claude", "--project", "/work/app", "--since", "2026-11-02T14:00Z",
                      "--until", "2026-11-02T14:30Z", "--utc", "--effective", "--cost", "--csv")
    r = csv_rows(out)
    ok("claude: --cost adds the list price ($0.0165 for that request)", len(r) == 1 and r[0].get("usd") == "0.0165", r)
    sys.path.insert(0, HERE)
    import token_counter as counter
    v = [100, 1000, 100000, 200, 1000, 0]       # input, cache writes, cache reads, output, 5-minute writes, 1-hour writes
    names = ("claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-2", "some-future-model")
    ok("weights: a cache read counts 0.1 on Haiku 5.5, 0.05 on Sonnet 5.5 and Opus 5.5, 0.025 on Fable 5.2, 0.1 on an unlisted model",
       [counter.effective(v, m) for m in names] == [12350.0, 7350.0, 7350.0, 4850.0, 12350.0],
       [counter.effective(v, m) for m in names])
    usd = [counter.list_usd(v, m) for m in names]
    ok("list price: $0.10, $2, $4 and $8 per million weighted tokens; none for an unlisted model",
       [None if x is None else round(x, 6) for x in usd] == [0.001235, 0.0147, 0.0294, 0.0388, None], usd)

    # Zeroed replay rows (GitHub #95555): real values win, cache_creation split recovers a lone zeroed row.
    code, out, _ = tc("--tool", "claude", "--project", "/work/app", "--since", "2026-11-02T14:30Z",
                      "--until", "2026-11-04", "--utc", "--csv")
    r = dict((x["span_start"], x) for x in csv_rows(out))
    ok("claude: zeroed replay row does not erase the real one (m2)",
       r.get("2026-11-02 14:00", {}).get("cache_read") == "316685" and r["2026-11-02 14:00"]["output"] == "5175", r)
    ok("claude: lone zeroed row recovered from cache_creation (m3 = 4,000)",
       r.get("2026-11-02 15:00", {}).get("cache_write") == "4000", r)
    ok("claude: replay timestamp ignored, original time kept", "2026-11-03 09:00" not in r, sorted(r))

    # Skipped lines are reported.
    code, out, _ = tc("--tool", "claude", "--since", "all")
    ok("claude: synthetic rows excluded, broken and undated lines reported",
       "2 unreadable lines skipped" in out and "999" not in out.split("TOTAL")[1].split("\n")[0], out[-400:])
    total_line = [line for line in out.splitlines() if line.startswith("TOTAL")][0]
    ok("table TOTAL row equals CSV sums", total_line.split()[1:5] == [format(exp[c], ",") for c in
                                                                     ("input", "cache_write", "cache_read", "output")],
       total_line)

    # Local hours across the end of daylight saving time (America/New_York, 2026-11-01).
    code, out, _ = tc("--tool", "claude", "--since", "2026-11-01T00:00Z", "--until", "2026-11-01T12:00Z", "--csv")
    r = dict((x["span_start"], x["requests"]) for x in csv_rows(out))
    tz_ok = r == {"2026-11-01 01:00": "2", "2026-11-01 02:00": "1"}
    ok("1h local spans through the DST change (01:30 EDT and 01:30 EST share 01:00)", tz_ok, r)
    code, out, _ = tc("--tool", "claude", "--since", "2026-11-01T00:00Z", "--until", "2026-11-01T12:00Z", "--csv", "--utc")
    r = dict((x["span_start"], x["requests"]) for x in csv_rows(out))
    ok("1h UTC spans keep the three requests apart",
       r == {"2026-11-01 05:00": "1", "2026-11-01 06:00": "1", "2026-11-01 07:00": "1"}, r)

    win = ("--since", "2026-10-31T00:00Z", "--until", "2026-11-04T00:00Z", "--tool", "claude", "--csv")
    code, out, _ = tc("--span", "1d", *win)
    r = dict((x["span_start"], x["requests"]) for x in csv_rows(out))
    ok("1d local spans start at local midnight", r == {"2026-11-01": "3", "2026-11-02": "7"}, r)
    code, out, _ = tc("--span", "1d", "--utc", *win)
    r = dict((x["span_start"], x["requests"]) for x in csv_rows(out))
    ok("1d UTC spans", r == {"2026-11-01": "3", "2026-11-02": "5", "2026-11-03": "2"}, r)
    code, out, _ = tc("--span", "1w", *win)
    r = dict((x["span_start"], x["requests"]) for x in csv_rows(out))
    ok("1w spans start on Monday (Sunday 1 Nov belongs to the week of 26 Oct)",
       r == {"2026-10-26": "3", "2026-11-02": "7"}, r)
    code, out, _ = tc("--span", "30m", "--since", "2026-11-02T13:00Z", "--until", "2026-11-03T01:00Z", "--tool", "claude", "--csv")
    r = dict((x["span_start"], x["requests"]) for x in csv_rows(out))
    ok("30m spans", r == {"2026-11-02 09:00": "1", "2026-11-02 09:30": "1", "2026-11-02 10:00": "1",
                          "2026-11-02 10:30": "1", "2026-11-02 11:00": "1", "2026-11-02 19:00": "2"}, r)
    code, out, _ = tc("--span", "1m", "--since", "2026-11-02T15:59Z", "--until", "2026-11-02T16:01Z", "--tool", "claude", "--csv")
    r = dict((x["span_start"], x["requests"]) for x in csv_rows(out))
    ok("1m spans split 10:59:59.999 from 11:00:00", r == {"2026-11-02 10:59": "1", "2026-11-02 11:00": "1"}, r)
    code, out, _ = tc("--span", "5h", "--anchor", "2026-11-02T09:00", *win)
    r = dict((x["span_start"], x["requests"]) for x in csv_rows(out))
    ok("5h spans aligned to an anchor (e.g. a reset time), including before it",
       r == {"2026-10-31 22:00": "3", "2026-11-02 09:00": "5", "2026-11-02 19:00": "2"}, r)
    code, out, _ = tc("--span", "7m", "--since", "2026-11-02T13:00Z", "--until", "2026-11-03T01:00Z", "--tool", "claude", "--csv")
    anchor = datetime(2000, 1, 3)
    good = True
    for x in csv_rows(out):
        s = datetime.strptime(x["span_start"], "%Y-%m-%d %H:%M")
        good = good and ((s - anchor).total_seconds() % 420 == 0)
    m1_local = datetime(2026, 11, 2, 9, 5, 10)
    mins = int((m1_local - anchor).total_seconds() // 60)
    m1_start = (anchor + timedelta(minutes=mins - mins % 7)).strftime("%Y-%m-%d %H:%M")
    ok("7m spans run on continuously from the anchor", good and m1_start in [x["span_start"] for x in csv_rows(out)],
       (m1_start, out[:300]))

    # Grouping.
    code, out, _ = tc("--tool", "claude", "--since", "all", "--utc", "--csv", "--by", "project")
    r = dict((x["project"], int(x["requests"])) for x in csv_rows(out) if x)
    agg = {}
    for x in csv_rows(out):
        agg[x["project"]] = agg.get(x["project"], 0) + int(x["requests"])
    ok("by project: same folder name in two places stays separate",
       agg == {"/work/app": 6, "/other/app": 2, "/work/site two": 2, "/work/proj-d": 4}, agg)
    code, out, _ = tc("--tool", "claude", "--since", "all", "--utc", "--csv", "--by", "session")
    agg = {}
    for x in csv_rows(out):
        agg[x["session"]] = agg.get(x["session"], 0) + int(x["requests"])
    ok("by session: subagent log counted in its parent session", agg.get("s-c") == 2, agg)
    code, out, _ = tc("--tool", "claude", "--since", "all", "--utc", "--csv", "--by", "model")
    ok("by model: no synthetic model", "<synthetic>" not in out and "claude-opus-5-5" in out, out[:300])
    code, out, _ = tc("--tool", "claude", "--since", "30m", "--csv")
    ok("relative window --since 30m", sums(csv_rows(out))["requests"] == 2, out)

    # Codex.
    code, out, err = tc("--tool", "codex", "--since", "all", "--utc", "--csv")
    s = sums(csv_rows(out))
    want = {"input": xt["input"], "cache_write": 0, "cache_read": xt["cache_read"], "output": xt["output"],
            "requests": xt["requests"]}
    ok("codex: totals (cached split out, repeats and replayed fork counted once)", s == want, (s, want, err))
    ok("codex: totals agree with the final running total of the fork (70,000 in, 1,100 out)",
       s["input"] - (1000 if xt["zst_readable"] else 0) + s["cache_read"] - (500 if xt["zst_readable"] else 0) == 70000
       and s["output"] - (50 if xt["zst_readable"] else 0) == 1100, s)
    code, out, _ = tc("--tool", "codex", "--since", "all", "--utc", "--csv", "--by", "session")
    agg = {}
    for x in csv_rows(out):
        agg[x["session"]] = agg.get(x["session"], 0) + int(x["requests"])
    ok("codex: replayed events stay with the original session", agg.get("cx-1") == 3 and agg.get("cx-1-fork") == 1, agg)
    code, out, _ = tc("--tool", "codex", "--since", "all")
    if xt["zst_readable"]:
        ok("codex: compressed .jsonl.zst log read", "compressed" not in out, out[-300:])
    else:
        ok("codex: unreadable compressed log reported, not silently dropped", "1 compressed Codex logs skipped" in out, out[-300:])
    code, out, _ = tc("--since", "all", "--utc", "--csv", "--by", "tool")
    agg = {}
    for x in csv_rows(out):
        agg[x["tool"]] = agg.get(x["tool"], 0) + int(x["requests"])
    ok("both tools together, by tool", agg == {"claude": len(truth), "codex": xt["requests"]}, agg)

    # Plan limits.
    sl = os.path.join(cdir, "token-budget-runner", "statusline.jsonl")
    r5, r7 = int((NOW + timedelta(hours=3)).timestamp()), int((NOW + timedelta(days=4)).timestamp())
    write(sl, [json.dumps({"ts": z(NOW - timedelta(hours=1)), "five_hour_pct": 10, "five_hour_resets_at": r5}),
               json.dumps({"ts": z(NOW - timedelta(minutes=2)), "five_hour_pct": 23.5, "five_hour_resets_at": r5,
                           "seven_day_pct": 41.2, "seven_day_resets_at": r7, "cost_usd": 1.23})])
    code, out, _ = tc("limits", "--json")
    try:
        lim = json.loads(out)
        cw = dict((w["window"], w) for w in lim["claude"]["windows"])
        xw = dict((w["window"], w) for w in lim["codex"]["windows"])
        good = (cw["five_hour"]["used_pct"] == 23.5 and cw["five_hour"]["resets_at"] == r5 and
                cw["seven_day"]["used_pct"] == 41.2 and xw["primary"]["used_pct"] == xt["limits"][0] and
                xw["secondary"]["used_pct"] == xt["limits"][1] and xw["primary"]["resets_at"] == xt["limits"][2] and
                lim["codex"]["plan_type"] == "plus" and cw["five_hour"]["reset_passed"] is False)
    except Exception as e:
        good, out = False, "%s %s" % (e, out)
    ok("limits: latest Claude status line reading and latest Codex rate limits", good, out)
    code, out, _ = tc("limits")
    ok("limits: readable report", "5-hour window" in out and "23.5% used" in out and "primary (300 min)" in out, out)

    # Session analysis.
    code, out, _ = tc("session", "--json")
    try:
        s = json.loads(out)
        good = (s["session"] == "s-sess" and s["requests"] == 4 and s["context_first"] == 40000 and
                s["context_now"] == 44000 and abs(s["growth_per_request"] - 1333.3) < 0.1 and
                s["output_per_request"] == 450.0 and s["spent_tokens"] == 169300 and
                abs(s["next"]["5"] - 242250) <= 1)
    except Exception as e:
        good, out = False, "%s %s" % (e, out)
    ok("session: context, growth, spend and 5-request projection", good, out)
    code, out, _ = tc("session", "--spent")
    last = out.strip().splitlines()[-1] if out.strip() else ""
    ok("session --spent: the measured spend is the last line, so trimming the output cannot drop it",
       code == 0 and last.startswith("MEASURED (Claude Code log, session s-sess): spent 169,300 tokens")
       and last.endswith("; 4 requests so far, each further one about 45,783 more"), out)
    code, out, _ = tc("session", "--tool", "codex", "--id", "cx-1", "--json")
    try:
        s = json.loads(out)
        good = s["requests"] == 3 and s["context_now"] == 23707 and s["context_first"] == 16293
    except Exception as e:
        good, out = False, "%s %s" % (e, out)
    ok("session: Codex context = input tokens of the latest request", good, out)
    code, out, err = run("token_counter.py", ["--since", "all"], {"CLAUDE_CONFIG_DIR": os.path.join(tmp, "none"),
                                                                  "CODEX_HOME": os.path.join(tmp, "none")})
    ok("no logs at all: clear message and exit code 2", code == 2 and "No Claude Code logs" in err, (code, err))
    return env


def test_statusline(tmp, env):
    cdir = os.path.join(tmp, "claude2")
    e = {"CLAUDE_CONFIG_DIR": cdir}
    r5 = int((NOW + timedelta(hours=2)).timestamp())
    data = {"session_id": "abc", "model": {"id": "claude-opus-5-5", "display_name": "Opus 5.5"},
            "workspace": {"current_dir": "/work/app"}, "cost": {"total_cost_usd": 0.5},
            "context_window": {"total_input_tokens": 50000, "used_percentage": 25},
            "rate_limits": {"five_hour": {"used_percentage": 23.5, "resets_at": r5},
                            "seven_day": {"used_percentage": 41.2, "resets_at": r5 + 86400}}}
    log = os.path.join(cdir, "token-budget-runner", "statusline.jsonl")
    code, out, _ = run("statusline_logger.py", [], e, json.dumps(data).encode())
    ok("status line: prints model, context, plan usage and cost",
       code == 0 and "Opus 5.5" in out and "5h 24%" in out and "week 41%" in out and "$0.50" in out, out)
    n1 = len(open(log).read().splitlines()) if os.path.exists(log) else 0
    run("statusline_logger.py", [], e, json.dumps(data).encode())
    n2 = len(open(log).read().splitlines())
    data["cost"]["total_cost_usd"] = 0.75
    run("statusline_logger.py", [], e, json.dumps(data).encode())
    n3 = len(open(log).read().splitlines())
    ok("status line: logs a reading only when something changes", (n1, n2, n3) == (1, 1, 2), (n1, n2, n3))
    data["effort"] = {"level": "xhigh"}
    code, out, _ = run("statusline_logger.py", [], e, json.dumps(data).encode())
    last = json.loads(open(log).read().splitlines()[-1])
    ok("status line: the effort level is shown and recorded", "Opus 5.5/xhigh" in out and last.get("effort") == "xhigh", (out, last))
    code, out, _ = run("statusline_logger.py", ["--quiet"], e, json.dumps(data).encode())
    ok("status line: --quiet prints nothing", code == 0 and out == "", out)
    code, out, _ = run("statusline_logger.py", [], e, b"not json")
    ok("status line: bad input never breaks it", code == 0 and out.strip() != "", (code, out))
    code, out, _ = run("token_counter.py", ["limits", "--json", "--tool", "claude"], {"CLAUDE_CONFIG_DIR": cdir,
                                                                                     "CODEX_HOME": os.path.join(tmp, "none")})
    try:
        good = json.loads(out)["claude"]["windows"][0]["used_pct"] == 23.5
    except Exception:
        good = False
    ok("status line log is what `limits` reads", good, out)
    return cdir


def test_tbr(tmp, counter_env, sl_dir):
    root = os.path.join(tmp, "my task é")
    os.makedirs(os.path.join(root, "out", "sub"))
    t = lambda *a, **k: run("tbr.py", a, k.get("env"), k.get("stdin"), k.get("cwd", root))
    request = "Clean the data.\nKeep  double  spaces, unicode é, tabs\there, and no final newline".encode("utf-8")
    code, out, err = t("init", "Sales cleanup", stdin=request)
    with open(os.path.join(root, "handoff", "context", "request.md"), "rb") as f:
        saved = f.read()
    ok("tbr init: request saved byte-for-byte", code == 0 and saved == request, (code, err))
    code, _, err = t("init", "again", stdin=b"x")
    ok("tbr init: refuses to overwrite an existing task", code == 2 and "already exists" in err, (code, err))
    code, out, _ = t("verify")
    ok("checkpoint: verify passes straight after init, with no handoff sealed", code == 0 and "VERIFIED" in out, out)
    code, _, _ = t("decision", stdin="Report revenue in EUR, not USD.".encode())
    with open(os.path.join(root, "handoff", "context", "decisions.md"), encoding="utf-8") as f:
        ok("tbr decision: appended verbatim", code == 0 and "Report revenue in EUR, not USD." in f.read())
    plan = ("BUDGET 1,000,000 tokens | RESERVE 100,000 | SPEND SOURCE token_counter\n"
            "SESSION sonnet/medium | NEEDS B\n# | step | tier | model/effort | est high | done when\n"
            "0 | setup | - | - | 2 requests | request.md saved\n"
            "1 | clean and merge | A | haiku/low | 140k | 1176 rows\n"
            "2 | summary | B | sonnet/medium | 90k | totals match\n"
            "3 | report | B | sonnet/medium | 50k | file exists\nTOTAL 280k | FITS yes\n")
    with open(os.path.join(root, "handoff", "PLAN.md"), "w", encoding="utf-8") as f:
        f.write(plan)
    code, out, _ = t("plan")
    ok("tbr plan: a complete plan passes gate G1", code == 0 and "PLAN OK: 3 steps" in out, out)
    with open(os.path.join(root, "handoff", "PLAN.md"), "w", encoding="utf-8") as f:
        f.write(plan.replace("| 90k | totals match", "| 90k | ").replace("| A | haiku/low", "| X | haiku/low"))
    code, out, _ = t("plan")
    ok("tbr plan: an empty column and a bad tier are named", code == 1 and "step 2: fill all 6 columns" in out
       and "step 1: tier must be A, B, C or D" in out, out)
    with open(os.path.join(root, "handoff", "PLAN.md"), "w", encoding="utf-8") as f:
        f.write(plan)
    code, out, _ = t("check", "1", "--", sys.executable, "-c", "print('rows ok 1176')")
    ev = open(os.path.join(root, "handoff", "checks", "step-1.txt"), encoding="utf-8").read()
    ok("tbr check: output saved as evidence with exit code", code == 0 and "rows ok 1176" in ev and "[exit 0]" in ev, ev)
    code, out, _ = t("check", "2", "--sh", "echo failing; exit 3")
    ev = open(os.path.join(root, "handoff", "checks", "step-2.txt"), encoding="utf-8").read()
    ok("tbr check: failing check returns its exit code", code == 3 and "[exit 3]" in ev, (code, ev))
    for name in ("out/a b.csv", "out/é.csv", "-lead.csv", "out/sub/x.txt"):
        with open(os.path.join(root, *name.split("/")), "w", encoding="utf-8") as f:
            f.write("data " + name)
    code, _, err = t("log", "1", "done", "12k tokens", "out/a b.csv")
    ok("tbr log: refuses an unlabelled spend figure", code == 2 and "MEASURED or ESTIMATED" in err, err)
    code, _, err = t("log", "1", "done", "ESTIMATED 12k", "out/missing.csv")
    ok("tbr log: refuses a file that does not exist", code == 2 and "not found" in err, err)
    code, _, err = t("log", "1", "done", "MEASURED 12,000 tokens", "out/a b.csv", "out/é.csv", "./-lead.csv")
    code2, _, _ = t("log", "2", "done", "ESTIMATED 3k", "out/a b.csv", "sub/x.txt", cwd=os.path.join(root, "out"))
    arts = open(os.path.join(root, "handoff", "ARTIFACTS.txt"), encoding="utf-8").read().splitlines()
    ok("tbr log: paths recorded relative to the task folder, no duplicates, works from a subfolder",
       code == 0 and code2 == 0 and arts == ["out/a b.csv", "out/é.csv", "-lead.csv", "out/sub/x.txt"], (code, code2, arts, err))

    g = lambda *a: t("gate", *a)[0]
    ok("tbr gate: exactly at the limit is GO", g("--budget", "100000", "--spent", "50000", "--next", "40000") == 0)
    ok("tbr gate: one token over is STOP", g("--budget", "100000", "--spent", "50000", "--next", "40001") == 3)
    ok("tbr gate: k/M suffixes", g("--budget", "120k", "--spent", "1.5M", "--next", "1") == 3)
    ok("tbr gate: percent budgets", g("--budget", "100%", "--spent", "80%", "--next", "15%", "--reserve", "5%") == 0)
    ok("tbr gate: dollar budgets", g("--budget", "$10", "--spent", "$8.50", "--next", "$0.60") == 3)
    code, out, _ = t("estimate", "--turns", "5", "--context", "40000", "--growth", "1000", "--output", "400")
    ok("tbr estimate: formula (5x40,000 + 1,000x15 + 5x400 = 217,000; high 325,500)",
       "expected 217,000" in out and "high 325,500" in out and "expected 41,000, high 82,000" in out and "about 90,000 weighted" in out, out)
    snap_a = json.dumps({"requests": 4, "tokens": {"input": 8, "cacheWrite": 45992, "cacheRead": 120000, "output": 400}})
    snap_b = json.dumps({"requests": 8, "tokens": {"input": 16, "cacheWrite": 53984, "cacheRead": 294000, "output": 1200}})
    code, out, err = t("estimate", "--turns", "4", "--usage", snap_a, "--usage", snap_b)
    ok("tbr estimate --usage: two snapshots give context 47,000, growth 1,000, and 198,800 for 4 requests",
       code == 0 and "context 47,000" in out and "growth 1,000" in out and "expected 198,800" in out, (out, err))
    code, out, err = t("estimate", "--turns", "5", "--from", "claude", env=counter_env)
    ok("tbr estimate --from claude: uses the measured session", code == 0 and "MEASURED" in out and "44,000" in out
       and "expected 242,250" in out, (out, err))

    # Measured gate: spend and the next step's estimate come from the session log (s-sess, 4 requests).
    code, out, err = t("gate", "--budget", "1M", "--spent", "auto", "--turns", "5", env=counter_env)
    ok("tbr gate --spent auto --turns: measured spend 169,300 + measured high 363,374 is GO",
       code == 0 and "MEASURED spend of session s-sess: 169,300 tokens over 4 requests" in out
       and "high 363,374 tokens" in out and out.splitlines()[-1].startswith("GO"), (out, err))
    code, out, err = t("gate", "--budget", "500k", "--spent", "auto", "--turns", "5", env=counter_env)
    ok("tbr gate --spent auto: the same figures stop a 500k budget", code == 3 and "STOP" in out, (out, err))
    code, out, err = t("gate", "--budget", "1M", "--spent", "auto", "--next", "1", "--unit", "weighted", env=counter_env)
    # The next 5 requests, weighted: context 44,000, growth 1,333.3, output 450 per request, cache reads x0.05:
    # 0.05 x 233,333 + 2 x 6,667 + 5 x 2,250 = 36,250; the high figure is twice that.
    code, out, err = t("gate", "--budget", "1M", "--spent", "auto", "--turns", "5", "--unit", "weighted", env=counter_env)
    ok("tbr gate --unit weighted --turns: the estimate uses the session model's cache-read weight (high 72,499)",
       code == 0 and "high 72,499 weighted tokens" in out, (out, err))
    # Sonnet 5.5 session: 8 + 1.25 x 43,992 + 0.05 x 123,500 + 5 x 1,800 = 70,173
    ok("tbr gate --unit weighted: measured weighted spend 70,173", code == 0 and "70,173 weighted tokens" in out, (out, err))
    code, out, err = t("estimate", "--turns", "5", "--from", "claude", env=counter_env)
    ok("tbr estimate --from claude: weighted figure uses the session model's cache-read weight (0.05)",
       code == 0 and "cache reads x0.05" in out, (out, err))
    code, out, err = t("estimate", "--turns", "5", "--context", "40000", "--growth", "1000", "--output", "400", "--read-weight", "0.025")
    ok("tbr estimate --read-weight 0.025: 0.025 x 210,000 + 2 x 5,000 + 5 x 2,000 = 25,250",
       code == 0 and "expected 25,250, high 50,500" in out, (out, err))
    code, _, err = t("gate", "--budget", "1M", "--spent", "auto", "--next", "1",
                     env={"CLAUDE_CONFIG_DIR": os.path.join(tmp, "no-logs"), "CODEX_HOME": os.path.join(tmp, "none")})
    ok("tbr gate --spent auto: with no session log it says so instead of guessing", code == 2 and "--spent" in err, err)

    code, out, _ = t("seal")
    ok("tbr seal: refuses without HANDOFF.md", code == 1 and "does not exist" in out, out)
    tool = os.path.join(HERE, "tbr.py")
    good_body = [("Original request", "handoff/context/request.md (verbatim)"),
                 ("Decisions and constraints", "handoff/context/decisions.md (EUR, not USD)"),
                 ("Done", "Step 1: out/a b.csv, evidence handoff/checks/step-1.txt\nStep 2: summary"),
                 ("In progress", "Nothing half-done."),
                 ("Remaining steps", "3 | report | B | sonnet/medium | 50k | file exists"),
                 ("Next action", "Run the gate for step 3, then write the report."),
                 ("Open questions", "none"),
                 ("Budget", "Spent 15,000 of 1,000,000 MEASURED (token_counter session)"),
                 ("Resume prompt", "Use the token-budget-runner skill. Resume the task in %s: run python3 %s status "
                                   "and continue from what it prints. Budget: 1,000,000 tokens." % (root, tool))]
    body = dict(good_body)

    def handoff(skip=None, empty=None, **change):
        text = "# HANDOFF Sales cleanup\n"
        for h, v in good_body:
            if h == skip:
                continue
            text += "\n## %s\n%s\n" % (h, "" if h == empty else change.get(h.split()[0], v))
        with open(os.path.join(root, "handoff", "HANDOFF.md"), "w", encoding="utf-8") as f:
            f.write(text)
    handoff(skip="Open questions")
    code, out, _ = t("seal")
    ok("tbr seal: missing section named", code == 1 and "missing section '## Open questions'" in out, out)
    handoff(empty="Budget")
    code, out, _ = t("seal")
    ok("tbr seal: empty section named", code == 1 and "'## Budget' is empty" in out, out)
    # A handoff that is complete in form but leaves something out must not seal (9 planted omissions).
    planted = [("a done step left out of Done", {"Done": "Step 1: out/a b.csv"}, "step 2 is logged done"),
               ("a remaining step left out", {"Remaining": "none"}, "step 3 is not logged done"),
               ("the user's decisions not carried", {"Decisions": "none"}, "does not point to handoff/context/decisions.md"),
               ("no next action", {"Next": "None."}, "'## Next action' must give one concrete action"),
               ("unlabelled spend", {"Budget": "Spent about 15,000"}, "MEASURED or ESTIMATED"),
               ("resume prompt without the task folder", {"Resume": "Resume with python3 %s status" % tool}, "must contain the task folder"),
               ("resume prompt without the script path", {"Resume": "Resume the task in %s: run tbr.py status" % root},
                "must give the path of tbr.py")]
    caught = []
    for name, change, expect in planted:
        handoff(**change)
        code, out, _ = t("seal")
        caught.append((name, code == 1 and expect in out and not os.path.exists(os.path.join(root, "handoff", "SEALED"))))
    t("gate", "--budget", "1M", "--spent", "0", "--next", "1", "--step", "3")
    handoff()
    code, out, _ = t("seal")
    caught.append(("a started step described as nothing in progress", code == 1 and "step 3 was started and not logged done" in out))
    handoff(In="Step 2: fine")
    code, out, _ = t("seal")
    caught.append(("a started step missing from In progress", code == 1 and "step 3 was started and not logged done" in out))
    ok("tbr seal: all 9 planted omissions are refused and named", all(c for _n, c in caught) and len(caught) == 9,
       [n for n, c in caught if not c])
    ledger = open(os.path.join(root, "handoff", "LEDGER.md"), encoding="utf-8").read()
    ok("tbr gate --step: a GO is recorded as started; a STOP is not",
       "3 | started | " in ledger and t("gate", "--budget", "10", "--spent", "9", "--next", "5", "--step", "9")[0] == 3
       and "9 | started" not in open(os.path.join(root, "handoff", "LEDGER.md"), encoding="utf-8").read(), ledger)
    handoff(Done="Steps 1-2: cleaned and summarised", In="Step 3: report half written in out/report.md; rebuild it")
    with open(os.path.join(root, "out", "report.md"), "w", encoding="utf-8") as f:
        f.write("half a rep")
    code, out, _ = t("seal")
    ok("tbr seal: complete handoff sealed and verified (a 'Steps 1-2' range counts)", code == 0 and "SEALED" in out, out)
    # A public repository must never need an organisation or account ID in its handoff: a project-relative or ${CLAUDE_SKILL_DIR}
    # path to tbr.py seals just as the absolute one does.
    for label, portable_path in (("${CLAUDE_SKILL_DIR}", "${CLAUDE_SKILL_DIR}/scripts/tbr.py"),
                                 ("project-relative", "skill/token-budget-runner/scripts/tbr.py")):
        handoff(Done="Steps 1-2: cleaned and summarised", In="Step 3: report half written in out/report.md; rebuild it",
                Resume="Use the token-budget-runner skill. Resume the task in %s: run python3 %s status and continue from what it prints. "
                       "Budget: 1,000,000 tokens." % (root, portable_path))
        code, out, _ = t("seal")
        ok("tbr seal: a %s path to tbr.py (no organisation or account ID in the file) seals" % label, code == 0 and "SEALED" in out, out)
    handoff(Done="Steps 1-2: cleaned and summarised", In="Step 3: report half written in out/report.md; rebuild it",
            Resume="Resume the task in %s: run tbr.py status" % root)
    code, out, _ = t("seal")
    ok("tbr seal: a bare 'tbr.py' with no path is still refused, and the message names the portable forms",
       code == 1 and "${CLAUDE_SKILL_DIR}/scripts/tbr.py" in out and "organisation ID" in out, out)
    handoff(Done="Steps 1-2: cleaned and summarised", In="Step 3: report half written in out/report.md; rebuild it")
    code, out, _ = t("seal")
    ok("tbr seal: sealed again with the absolute path", code == 0 and "SEALED" in out, out)
    handoff(Done="Steps 1-2: cleaned and summarised", In="Step 3: report half written in out/report.md; rebuild it",
            Resume="Resume the task in %s: run python3 /root/.claude/skills/synced/00000000-0000-4000-8000-000000000000_11111111-1111-4111-8111-111111111111/token-budget-runner/scripts/tbr.py status" % root)
    code, out, _ = t("seal")
    ok("tbr seal: an installed-skill path holding an ID seals but warns it is not for a public repo",
       code == 0 and "SEALED" in out and "NOTE:" in out and "${CLAUDE_SKILL_DIR}" in out, out)
    handoff(Done="Steps 1-2: cleaned and summarised", In="Step 3: report half written in out/report.md; rebuild it")
    code, out, _ = t("seal")
    code, out, _ = t("status")
    ok("tbr status: the resume brief is built from the records, not from HANDOFF.md",
       code == 0 and "Keep  double  spaces, unicode é, tabs\there" in out and "Report revenue in EUR, not USD." in out
       and "1 | done | clean and merge" in out and "3 | STARTED, NOT FINISHED | report | B | sonnet/medium | 50k | file exists" in out
       and "Next step: 3. It was started and not logged done" in out and "recorded files verify" in out
       and "out/report.md (10 bytes)" in out and "and current" in out, out)
    if shutil.which("sha256sum"):
        r = subprocess.run(["sha256sum", "-c", "--quiet", "handoff/MANIFEST.sha256"], cwd=root,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        ok("manifest readable by the system sha256sum -c", r.returncode == 0, r.stderr)
    code, out, _ = t("verify", cwd=os.path.join(root, "out", "sub"))
    ok("tbr verify: passes, from any subfolder", code == 0 and "VERIFIED" in out, out)
    p = os.path.join(root, "out", "a b.csv")
    keep = open(p, "rb").read()
    with open(p, "ab") as f:
        f.write(b"x")
    code, out, _ = t("verify")
    ok("tbr verify: a changed file is caught, with the step to redo",
       code == 1 and "CHANGED  out/a b.csv" in out and "redo step 2" in out, out)
    code, out, _ = t("status")
    ok("tbr status: exits 1 and names the step to redo when a recorded file changed",
       code == 1 and "DO NOT VERIFY" in out and "redo step 2" in out, out)
    with open(p, "wb") as f:
        f.write(keep)
    os.rename(os.path.join(root, "out", "é.csv"), os.path.join(tmp, "moved.csv"))
    code, out, _ = t("verify")
    ok("tbr verify: a missing file is caught", code == 1 and "MISSING  out/é.csv" in out, out)
    os.rename(os.path.join(tmp, "moved.csv"), os.path.join(root, "out", "é.csv"))
    with open(os.path.join(root, "handoff", "context", "decisions.md"), "a", encoding="utf-8") as f:
        f.write("tampered")
    code, out, _ = t("verify")
    ok("tbr verify: a changed decision record is caught", code == 1 and "decisions.md" in out, out)

    later = (datetime.now().astimezone() + timedelta(hours=2)).replace(second=0, microsecond=0)
    code, out, err = t("schedule", "--tool", "claude", "--at", later.strftime("%Y-%m-%dT%H:%M"),
                       "--model", "sonnet", "--effort", "medium")
    line = next((x.strip() for x in out.splitlines() if x.strip().startswith("echo ")), "")
    good = code == 0 and ("at -t %s" % later.strftime("%Y%m%d%H%M")) in line and body["Resume prompt"] in out
    if good and shutil.which("bash"):
        r = subprocess.run(["bash", "-c", line.rsplit(" | at ", 1)[0]], stdout=subprocess.PIPE)
        rebuilt = r.stdout.decode().strip()
        good = (rebuilt.startswith("cd '%s' && claude -p '" % root) and body["Resume prompt"] in rebuilt and
                " --model sonnet --effort medium " in rebuilt and "--allowedTools 'Bash(python3 *) Read Edit Write'" in rebuilt)
        r2 = subprocess.run(["bash", "-n", "-c", rebuilt])
        good = good and r2.returncode == 0
    ok("tbr schedule: exact time, tier flags, prompt from the handoff, shell quoting survives", good, (out, err))
    code2, out2, _ = t("schedule", "--tool", "codex", "--at", later.strftime("%Y-%m-%dT%H:%M"))
    ok("tbr schedule: the Claude Code prompt carries the rules for a run nobody watches (no shell variables, files inside the folder)",
       "Nobody is watching this run" in line and "no shell variables" in line and "inside the task folder" in line
       and code2 == 0 and "Nobody is watching" not in out2, (line, out2))
    code, _, err = t("schedule", "--tool", "claude", "--at", later.strftime("%Y-%m-%dT%H:%M"), "--model", "x; rm -rf ~")
    ok("tbr schedule: refuses a model name that could inject a command", code == 2, err)
    code, out, err = t("schedule", "--tool", "codex", "--at", "2020-01-01T00:00")
    ok("tbr schedule: refuses a time in the past", code == 2 and "already passed" in err, err)
    code, out, err = t("schedule", "--tool", "claude", "--at", "auto", env={"CLAUDE_CONFIG_DIR": sl_dir,
                                                                           "CODEX_HOME": os.path.join(tmp, "none")})
    r5 = datetime.fromtimestamp(int((NOW + timedelta(hours=2)).timestamp()), UTC) + timedelta(minutes=5)
    ok("tbr schedule --at auto: measured reset time + 5 minutes",
       code == 0 and r5.astimezone().strftime("%Y-%m-%dT%H:%M") in out and "MEASURED" in out, (out, err))
    with open(os.path.join(root, "handoff", "context", "decisions.md"), "r+", encoding="utf-8") as f:
        text = f.read()
        f.seek(0)
        f.truncate()
        f.write(text[:-len("tampered")])
    code, out, _ = t("complete")
    ok("tbr complete: refuses while a plan step is not logged done", code == 1 and "step 3 not logged done" in out, out)
    code, out, _ = t("log", "3", "done", "ESTIMATED 4k", "out/report.md")
    code2, out2, _ = t("status")
    ok("tbr status: a step logged after the seal marks the handoff as out of date",
       code == 0 and code2 == 0 and "trust the plan and ledger above" in out2 and "Next step: none left" in out2
       and "out/report.md" not in out2.split("Checkpoint")[1], out2)
    os.remove(os.path.join(root, "handoff", "MANIFEST.sha256"))
    code, out, _ = t("status")
    ok("tbr status: a task folder without a checkpoint is reported, not failed", code == 0 and "Checkpoint: none" in out, out)
    code, out, _ = t("complete")
    code2, out2, _ = t("status")
    ok("tbr status: reports COMPLETE", code == 0 and "COMPLETE" in out2, (out, out2))


def test_perf(tmp):
    cdir = os.path.join(tmp, "perf")
    path = os.path.join(cdir, "projects", "-p", "big.jsonl")
    os.makedirs(os.path.dirname(path))
    with open(path, "w") as f:
        for i in range(100000):
            ts = z(NOW - timedelta(seconds=i * 30))
            f.write(crow("p%d" % i, ts, "/p", "big", "claude-sonnet-5-5", [1, 10, 1000, 20], (10, 0)) + "\n")
            if i % 3 == 0:  # streaming duplicate
                f.write(crow("p%d" % i, ts, "/p", "big", "claude-sonnet-5-5", [1, 10, 1000, 5]) + "\n")
    size = os.path.getsize(path) / 1e6
    t0 = time.time()
    code, out, _ = run("token_counter.py", ["--since", "all", "--span", "1d", "--tool", "claude", "--csv"],
                       {"CLAUDE_CONFIG_DIR": cdir})
    dt = time.time() - t0
    s = sums(csv_rows(out))
    ok("perf: 100,000 requests (%.0f MB) counted exactly in %.1fs" % (size, dt),
       code == 0 and s["requests"] == 100000 and s["output"] == 2000000 and dt < 60, (s, dt))


def live_check():
    """Send one real request through Claude Code and compare its own usage figures with the counter's."""
    exe = shutil.which("claude")
    if not exe:
        print("LIVE CHECK NOT RUN: the `claude` command is not on PATH.")
        return 2
    work = tempfile.mkdtemp(prefix="tbr-live-")
    try:
        r = subprocess.run([exe, "-p", "Reply with exactly: OK", "--output-format", "json", "--model", "haiku"],
                           cwd=work, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
        d = json.loads(r.stdout.decode("utf-8", "replace"))
        if isinstance(d, list):
            d = [x for x in d if isinstance(x, dict) and x.get("type") == "result"][-1]
    except Exception as e:
        print("LIVE CHECK NOT RUN: could not run Claude Code (%s)." % e)
        return 2
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if d.get("is_error") or not d.get("session_id"):
        print("LIVE CHECK NOT RUN: Claude Code returned an error: %s" % str(d.get("result"))[:200])
        return 2
    u = d.get("usage") or {}
    api = [int(u.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens",
                                        "output_tokens")]
    sys.path.insert(0, HERE)
    import token_counter as tc
    recs = tc.read_claude(os.path.join(tc.default_claude_dir(), "projects"), tc.new_stats())
    mine = [x for x in recs.values() if x["session"] == d["session_id"]]
    log = [sum(x["v"][i] for x in mine) for i in range(4)]
    print("Session %s: %d request(s) in the log, %s turn(s) reported." % (d["session_id"], len(mine), d.get("num_turns")))
    print("%-12s %14s %14s" % ("", "Claude Code", "counter"))
    wrong = []
    for name, x, y in zip(("input", "cache_write", "cache_read", "output"), api, log):
        print("%-12s %14s %14s  %s" % (name, format(x, ","), format(y, ","), "match" if x == y else "DIFFERENT"))
        if x != y:
            wrong.append(name)
    if not mine:
        print("LIVE CHECK FAILED: no log found for this session under %s." % tc.default_claude_dir())
        return 1
    if wrong:
        print("LIVE CHECK FAILED for: %s. On this Claude Code version the session log records different figures "
              "than Claude Code reports. Treat the counter as a lower bound for those columns and rely on "
              "`token_counter.py limits` and /usage for plan usage." % ", ".join(wrong))
        return 1
    print("LIVE CHECK PASSED: the counter matches Claude Code's own figures for a real request.")
    return 0


def test_model_switch_compactions(tmp):
    """A conversation that ran on Fable, compacted, switched to Opus and compacted again: each model's unlogged
    compaction usage belongs to the compaction it ran, not spread over both."""
    cdir = os.path.join(tmp, "claude-switch")
    F, O = "claude-fable-5-2", "claude-opus-5-5"
    names = ("inputTokens", "cacheCreationInputTokens", "cacheReadInputTokens", "outputTokens",
             "cacheCreationEphemeral5mInputTokens", "cacheCreationEphemeral1hInputTokens")
    day = "2026-11-11T%s:00Z"
    write(os.path.join(cdir, "projects", "-sw", "s-sw.jsonl"), [
        crow("w1", day % "15:00", "/w/sw", "s-sw", F, [2, 1000, 20000, 50], (1000, 0)),
        json.dumps({"type": "system", "subtype": "compact_boundary", "timestamp": day % "15:02", "sessionId": "s-sw",
                    "compactMetadata": {"trigger": "auto", "preTokens": 30000}}),
        crow("w2", day % "15:10", "/w/sw", "s-sw", O, [2, 1000, 20000, 50], (1000, 0)),
        json.dumps({"type": "system", "subtype": "compact_boundary", "timestamp": day % "15:12", "sessionId": "s-sw",
                    "compactMetadata": {"trigger": "auto", "preTokens": 40000}}),
        crow("w3", day % "15:20", "/w/sw", "s-sw", O, [2, 1000, 20000, 50], (1000, 0)),
        json.dumps({"type": "cost-state", "sessionId": "s-sw", "modelUsage": {
            F: dict(zip(names, [2, 1000, 50000, 550, 1000, 0])), O: dict(zip(names, [4, 2000, 80000, 900, 2000, 0]))}}),
    ])
    env = {"CLAUDE_CONFIG_DIR": cdir, "CODEX_HOME": os.path.join(tmp, "none"), "CLAUDE_CODE_SESSION_ID": "none"}
    code, out, err = run("token_counter.py", ["--tool", "claude", "--since", "all", "--span", "1m", "--by", "model",
                                              "--csv", "--utc"], env)
    got = dict(((x["span_start"][11:16], x["model"]), int(x["cache_read"])) for x in csv_rows(out))
    ok("unlogged compaction usage goes to the compaction its model ran: Fable's to the Fable-era one, Opus's to the "
       "Opus-era one", got.get(("15:02", F)) == 30000 and got.get(("15:12", O)) == 40000
       and (("15:12", F) not in got) and (("15:02", O) not in got), (got, err))


def test_real_shapes(tmp):
    """Log shapes found in real Claude Code 2.1.337 sessions (tests/live/counter in the repository):
    forked sessions, the unlogged compaction and side requests, subagent files, effort."""
    cdir = os.path.join(tmp, "claude-real")
    P = os.path.join(cdir, "projects")
    H, S = "claude-haiku-5-5", "claude-sonnet-5-5"
    env = {"CLAUDE_CONFIG_DIR": cdir, "CODEX_HOME": os.path.join(tmp, "none"), "CLAUDE_CODE_SESSION_ID": "none"}
    tc = lambda *a: run("token_counter.py", ("--tool", "claude") + a if a[0] not in ("session", "limits") else a, env)
    names = ("inputTokens", "cacheCreationInputTokens", "cacheReadInputTokens", "outputTokens",
             "cacheCreationEphemeral5mInputTokens", "cacheCreationEphemeral1hInputTokens")
    cost = lambda sid, usage: json.dumps({"type": "cost-state", "sessionId": sid, "modelUsage": dict(
        (m, dict(zip(names, v))) for m, v in usage.items())})
    boundary = lambda ts, sid, pre: json.dumps({"type": "system", "subtype": "compact_boundary", "timestamp": ts,
                                                "sessionId": sid, "compactMetadata": {"trigger": "auto", "preTokens": pre}})
    day = "2026-11-10T%s:00Z"
    f = [("f1", [2, 9000, 16000, 80]), ("f2", [2, 120, 25000, 70]), ("f3", [2, 60, 25100, 6])]
    for proj, orig, fork in (("-fork1", "zz-orig", "aa-fork"), ("-fork2", "aa-orig", "zz-fork")):  # both read orders
        ids = [proj + m for m, _v in f]
        write(os.path.join(P, proj, orig + ".jsonl"),
              [crow(ids[i], day % ("10:0%d" % i), "/w" + proj, orig, H, f[i][1]) for i in (0, 1)] +
              [cost(orig, {H: [4, 9120, 41000, 150, 9120, 0]})])
        write(os.path.join(P, proj, fork + ".jsonl"),
              [crow(ids[i], day % ("10:0%d" % i), "/w" + proj, fork, H, f[i][1], extra={"requestSessionId": orig})
               for i in (0, 1)] + [crow(ids[2], day % "10:05", "/w" + proj, fork, H, f[2][1]),
                                   cost(fork, {H: [6, 9180, 66100, 156, 9180, 0]})])
    # A fork whose parent's log no longer exists: the copied rows still belong to the parent, not to the fork.
    write(os.path.join(P, "-fork3", "lone-fork.jsonl"),
          [crow("-fork3" + f[i][0], day % ("10:0%d" % i), "/w-fork3", "lone-fork", H, f[i][1], extra={"requestSessionId": "gone-orig"})
           for i in (0, 1)] + [crow("-fork3f3", day % "10:05", "/w-fork3", "lone-fork", H, f[2][1])])
    write(os.path.join(P, "-cmp", "s-cmp.jsonl"), [
        crow("c1", day % "11:00", "/w/cmp", "s-cmp", H, [2, 9000, 16000, 100], (0, 9000), {"effort": "low"}),
        crow("c2", day % "11:01", "/w/cmp", "s-cmp", H, [2, 100, 25000, 50], (100, 0), {"effort": "low"}),
        boundary(day % "11:02", "s-cmp", 26000),
        cost("s-cmp", {H: [3004, 9265, 65896, 850, 265, 9000]}),      # 3,000 + 165 + 24,896 + 700 not logged as a row
        crow("c3", day % "11:10", "/w/cmp", "s-cmp", H, [2, 9500, 16000, 60], (0, 9500), {"effort": "low"}),
        boundary(day % "11:11", "s-cmp", 60000),                       # compacted again; the run has not ended
    ])
    write(os.path.join(P, "-sub", "s-sub.jsonl"), [
        crow("m1", day % "12:00", "/w/sub", "s-sub", H, [2, 9000, 16000, 100], extra={"effort": "high"}),
        crow("m2", day % "12:03", "/w/sub", "s-sub", H, [2, 500, 26000, 40], extra={"effort": "high"}),
        cost("s-sub", {H: [4, 9500, 42000, 140, 9500, 0], S: [6, 12100, 12000, 80, 12100, 0]}),
    ])
    write(os.path.join(P, "-sub", "s-sub", "subagents", "agent-1.jsonl"), [
        crow("x1", day % "12:01", "/w/sub", "s-sub", S, [3, 12000, 0, 50], extra={"isSidechain": True}),
        crow("x2", day % "12:02", "/w/sub", "s-sub", S, [3, 100, 12000, 30], extra={"isSidechain": True}),
        crow("x3", day % "12:30", "/w/sub", "s-sub", S, [3, 50, 12100, 20], extra={"isSidechain": True}),  # later run
    ])
    write(os.path.join(P, "-side", "s-side.jsonl"), [
        crow("i1", day % "13:00", "/w/side", "s-side", H, [2, 26184, 0, 4], (0, 26184)),
        cost("s-side", {H: [1172, 26184, 0, 20, 0, 26184]}),           # the title request of an interactive session
    ])
    write(os.path.join(P, "-alias", "s-alias.jsonl"), [
        crow("a1", day % "14:00", "/w/alias", "s-alias", H, [10, 0, 1000, 50]),
        cost("s-alias", {"haiku-alias": [15, 0, 1200, 57, 0, 0]}),     # model named differently in the totals
    ])
    code, out, err = tc("--since", "all", "--span", "1d", "--by", "session", "--csv", "--utc")
    r = dict((x["session"], x) for x in csv_rows(out))
    got = dict((k, int(r[k]["requests"])) for k in ("zz-orig", "aa-fork", "aa-orig", "zz-fork") if k in r)
    ok("real logs: a forked session's copied rows are counted once and credited to the original, in either read order",
       got == {"zz-orig": 2, "aa-fork": 1, "aa-orig": 2, "zz-fork": 1} and int(r["zz-orig"]["cache_read"]) == 41000, (got, err))
    ok("real logs: with the parent's log gone, a fork is still charged only its own request (25,168 tokens, not 75,442)",
       "lone-fork" in r and int(r["lone-fork"]["requests"]) == 1 and int(r["lone-fork"]["total"]) == 25168
       and "gone-orig" in r and int(r["gone-orig"]["requests"]) == 2, (r.get("lone-fork"), r.get("gone-orig")))
    cmp_want = {"input": 3006, "cache_write": 18765, "cache_read": 81896, "output": 910, "requests": 4}
    ok("real logs: the unlogged compaction request is added from Claude Code's cost-state total",
       "s-cmp" in r and dict((k, int(r["s-cmp"][k])) for k in cmp_want) == cmp_want, r.get("s-cmp"))
    ok("real logs: subagent rows are covered by the same total, so nothing is added twice",
       "s-sub" in r and [int(r["s-sub"][k]) for k in ("input", "cache_write", "cache_read", "output", "requests")]
       == [13, 21650, 66100, 240, 5], r.get("s-sub"))
    ok("real logs: an interactive session's unlogged side request is added (1,170 in, 16 out)",
       "s-side" in r and [int(r["s-side"][k]) for k in ("input", "cache_write", "cache_read", "output")] == [1172, 26184, 0, 20],
       r.get("s-side"))
    code, out, _ = tc("--since", "all", "--span", "1d", "--by", "model", "--csv", "--utc")
    r = dict((x["model"], x) for x in csv_rows(out))
    ok("real logs: totals under another model name add only the difference, as model 'unknown'",
       "unknown" in r and [int(r["unknown"][k]) for k in ("input", "cache_write", "cache_read", "output")] == [5, 0, 200, 7], r)
    code, out, _ = tc("--since", "all", "--span", "1d", "--by", "effort", "--csv", "--utc")
    r = dict((x["effort"], int(x["requests"])) for x in csv_rows(out))
    ok("real logs: --by effort reads the effort recorded on each request, and an unlogged compaction request takes "
       "the effort of the conversation that made it", r.get("low") == 4 and r.get("high") == 2, r)
    code, out, _ = tc("--since", "all", "--span", "1d", "--utc")
    ok("real logs: the footer says what was added and what cannot be counted yet",
       "includes 30,159 tokens in 3 unlogged request rows" in out
       and "NOT included: 1 compaction request(s), at least 60,000 tokens read" in out
       and "2 forked session(s) not checked" in out, out[-700:])
    code, out, _ = tc("session", "--id", "s-sub", "--json")
    try:
        j = json.loads(out)
        good = (j["context_now"], j["main_requests"], j["subagent_requests"], j["efforts"]) == (26502, 2, 3, ["high", "unknown"])
    except Exception:
        good = False
    ok("session: context comes from the main conversation even when a subagent replied last", good, out)
    code, out, _ = tc("session", "--id", "s-cmp")
    ok("session: shows effort, the unlogged row and the compaction not yet counted",
       "effort low" in out and "unlogged rows 1" in out and "NOT included: 1 compaction request(s)" in out, out)
    code, out, _ = tc("session", "--id", "s-cmp", "--spent")
    lines = out.strip().splitlines()
    ok("session --spent: what is not counted is said before the spend line",
       len(lines) >= 2 and "NOT included: 1 compaction request(s)" in "\n".join(lines[:-1])
       and lines[-1].startswith("MEASURED (Claude Code log, session s-cmp): spent "), out)


def test_steps(tmp):
    """token_counter.py steps: one row per request, the cache check (hit, miss after a pause, compaction), list-price
    cost by kind, subagents kept apart, --last, --json and --chart."""
    cdir = os.path.join(tmp, "claude-steps")
    proj = os.path.join(cdir, "projects", "-work-steps")
    os.makedirs(os.path.join(proj, "s-steps", "subagents"))
    S = "claude-sonnet-5-5"
    main = [("q1", "2026-11-20T10:00:00Z", [2, 10000, 0, 100]),     # start
            ("q2", "2026-11-20T10:01:00Z", [2, 500, 10000, 50]),    # hit: 10,000 re-read
            ("q3", "2026-11-20T10:21:00Z", [2, 10600, 0, 40]),      # miss after 20 minutes: 10,500 written again
            ("q4", "2026-11-20T10:22:00Z", [2, 300, 10600, 30]),    # hit
            ("q5", "2026-11-20T10:23:00Z", [2, 2000, 1000, 20])]    # compacted: context 10,902 -> 3,002
    with open(os.path.join(proj, "s-steps.jsonl"), "w") as fh:
        for mid, ts, v in main:
            fh.write(crow(mid, ts, "/work/steps", "s-steps", S, v) + "\n")
    with open(os.path.join(proj, "s-steps", "subagents", "agent-x1.jsonl"), "w") as fh:
        for mid, ts, v in (("x1a", "2026-11-20T10:05:00Z", [2, 4000, 0, 10]), ("x1b", "2026-11-20T10:05:30Z", [2, 100, 4000, 10])):
            fh.write(crow(mid, ts, "/work/steps", "s-steps", S, v, extra={"isSidechain": True}) + "\n")
    env = {"CLAUDE_CONFIG_DIR": cdir, "CODEX_HOME": os.path.join(tmp, "none"), "CLAUDE_CODE_SESSION_ID": "none"}
    code, out, err = run("token_counter.py", ("steps", "--id", "s-steps", "--json"), env)
    try:
        j = json.loads(out)["conversations"]["main"]
        checks = [r["check"] for r in j["rows"]]
        extra = j["rows"][2]["extra_usd"]
        summ = j["summary"]
    except Exception:
        checks, extra, summ = None, None, {}
    ok("steps: one row per request with the cache check start, hit, miss, hit, compacted",
       checks == ["start", "hit", "miss", "hit", "compacted"], out[:300] + err)
    ok("steps: a miss costs the re-written tokens at the write price less the read price (10,500 x $2.50 - x $0.10 per M)",
       extra is not None and abs(extra - 0.0252) < 1e-6, extra)
    ok("steps: totals by kind and the reading share", summ.get("tokens") == {"input": 10, "cache_write": 23400, "cache_read": 21600, "output": 240}
       and summ.get("misses") == 1 and summ.get("compactions") == 1 and 0 < (summ.get("reading_share") or 0) < 1, summ)
    code, out, _ = run("token_counter.py", ("steps", "--id", "s-steps", "--agent", "list"), env)
    ok("steps --agent list: the main conversation and the subagent, apart", "main" in out and "agent-x1" in out and " 5 requests" in out, out)
    code, out, _ = run("token_counter.py", ("steps", "--id", "s-steps", "--agent", "x1"), env)
    ok("steps --agent: a subagent's own chain (start, then a hit)", "subagent agent-x1: 2 requests" in out and "cache hit: 4,000 of 4,000" in out, out)
    chart = os.path.join(tmp, "steps.html")
    code, out, _ = run("token_counter.py", ("steps", "--id", "s-steps", "--last", "2", "--chart", chart), env)
    rows = [l for l in out.splitlines() if re.match(r"^\s+\d+ \d\d:\d\d ", l)]
    ok("steps --last 2 --chart: two rows printed, totals for all five, a chart page written",
       len(rows) == 2 and "1 misses" in out and os.path.exists(chart) and "<svg" in open(chart).read(), out)


def test_probe(tmp):
    """`limits --probe` against a stand-in `claude` (not on Windows)."""
    if os.name == "nt":
        return
    bindir, cdir = os.path.join(tmp, "bin-probe"), os.path.join(tmp, "claude-probe")
    os.makedirs(bindir)
    stub = os.path.join(bindir, "claude")
    with open(stub, "w") as f:
        f.write("#!%s\n" % sys.executable + "import os\nprint(os.environ.get('STUB_EVENTS', ''))\n")
    os.chmod(stub, 0o755)
    reset = int((NOW + timedelta(hours=3)).timestamp())
    event = {"type": "rate_limit_event", "rate_limit_info": {
        "status": "allowed", "resetsAt": reset + 86400, "rateLimitType": "seven_day",
        "unifiedWindows": {"seven_day": {"utilization": 0.09, "resetsAt": reset + 86400, "status": "allowed"}}}}
    env = {"PATH": bindir + os.pathsep + os.environ.get("PATH", ""), "CLAUDE_CONFIG_DIR": cdir,
           "CODEX_HOME": os.path.join(tmp, "none"), "STUB_EVENTS": json.dumps(event)}
    code, out, err = run("token_counter.py", ["limits", "--probe", "--tool", "claude"], env)
    ok("limits --probe: a weekly-only plan (as measured live) is read without a status line",
       code == 0 and "from the probe" in out and "weekly" in out and "9% used" in out and "5-hour" not in out, (out, err))
    root = os.path.join(tmp, "probe-task")
    os.makedirs(root)
    run("tbr.py", ["init", "t"], env, b"x", root)
    code, out, err = run("tbr.py", ["schedule", "--tool", "claude", "--at", "auto"], env, None, root)
    week = datetime.fromtimestamp(reset + 86400, UTC) + timedelta(minutes=5)
    ok("tbr schedule --at auto: with only a weekly window it waits for the weekly reset and says so",
       code == 0 and week.astimezone().strftime("%Y-%m-%dT%H:%M") in out and "seven_day window, 9% used" in out, (out, err))
    ok("tbr schedule --at auto: says when the window is far from used up (the plan limit is not what stopped the work)",
       "NOTE: that window is only 9% used" in out, out)
    event["rate_limit_info"]["unifiedWindows"]["five_hour"] = {"utilization": 0.425, "resetsAt": reset}
    env["STUB_EVENTS"] = json.dumps(event)
    code, out, err = run("token_counter.py", ["limits", "--probe", "--json", "--tool", "claude"], env)
    try:
        w = dict((x["window"], x["used_pct"]) for x in json.loads(out)["claude"]["windows"])
    except Exception:
        w = None
    ok("limits --probe: every window Claude Code reports is recorded", w == {"five_hour": 42.5, "seven_day": 9.0}, (out, err))
    event["rate_limit_info"]["unifiedWindows"]["five_hour"] = {"utilization": 0.97, "resetsAt": reset}
    env["STUB_EVENTS"] = json.dumps(event)
    run("token_counter.py", ["limits", "--probe", "--tool", "claude"], env)
    code, out, err = run("tbr.py", ["schedule", "--tool", "claude", "--at", "auto"], env, None, root)
    soon = datetime.fromtimestamp(reset, UTC) + timedelta(minutes=5)
    ok("tbr schedule --at auto: a nearly used-up 5-hour window is the one waited for, with no such note",
       code == 0 and soon.astimezone().strftime("%Y-%m-%dT%H:%M") in out and "five_hour window, 97% used" in out
       and "NOTE:" not in out, (out, err))
    env["STUB_EVENTS"] = json.dumps({"type": "result", "result": "OK"})
    code, out, err = run("token_counter.py", ["limits", "--probe", "--tool", "claude"], env)
    ok("limits --probe: no plan limits reported (API key) is said plainly, nothing recorded",
       code == 1 and "reported no plan limits" in err, (code, out, err))


def test_live_stub(tmp):
    """Exercise live_check against a stand-in `claude` command (not on Windows)."""
    if os.name == "nt":
        return
    bindir, cdir = os.path.join(tmp, "bin"), os.path.join(tmp, "claude-live")
    os.makedirs(bindir)
    stub = os.path.join(bindir, "claude")
    with open(stub, "w") as f:
        f.write("#!%s\n" % sys.executable + '''import json, os
api = json.loads(os.environ["STUB_API"]); log = json.loads(os.environ["STUB_LOG"])
if os.environ.get("STUB_ERR"):
    print(json.dumps({"type": "result", "is_error": True, "result": "Authentication error", "session_id": "x"})); raise SystemExit(1)
k = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
d = os.path.join(os.environ["CLAUDE_CONFIG_DIR"], "projects", "-tmp-live"); os.makedirs(d, exist_ok=True)
row = {"type": "assistant", "timestamp": "2026-12-06T16:00:00Z", "cwd": os.getcwd(), "sessionId": "live-1",
       "message": {"id": "msg_live", "model": "claude-haiku-5-5", "usage": dict(zip(k, log))}}
open(os.path.join(d, "live-1.jsonl"), "w").write(json.dumps(row) + "\\n")
print(json.dumps({"type": "result", "is_error": False, "session_id": "live-1", "num_turns": 1, "result": "OK",
                  "usage": dict(zip(k, api))}))
''')
    os.chmod(stub, 0o755)
    env = {"PATH": bindir + os.pathsep + os.environ.get("PATH", ""), "CLAUDE_CONFIG_DIR": cdir,
           "STUB_API": "[4, 1200, 41000, 250]", "STUB_LOG": "[4, 1200, 41000, 250]"}
    code, out, _ = run("selftest.py", ["--live"], env)
    ok("live check: passes when the log matches Claude Code's figures", code == 0 and "LIVE CHECK PASSED" in out, out)
    env["STUB_LOG"] = "[1, 1200, 41000, 8]"
    code, out, _ = run("selftest.py", ["--live"], env)
    ok("live check: an under-recording log is caught and named", code == 1 and "FAILED for: input, output" in out, out)
    env["STUB_ERR"] = "1"
    code, out, _ = run("selftest.py", ["--live"], env)
    ok("live check: a signed-out Claude Code is reported, not counted as a pass", code == 2 and "NOT RUN" in out, out)


# ------------------------------------------------------------------ evaluator and the task report

STUB_CLAUDE = r"""#!%(py)s
# Stand-in for `claude -p`: each call raises the plan reading by STUB_STEP_<window> percent, writes one request to a
# session log and reports Claude Code's own figures, like the real stream-json output.
import fcntl, json, os, sys, time, uuid
from datetime import datetime, timezone
if "-p" not in sys.argv:
    print("9.9.9 (Claude Code)")
    sys.exit(0)
state = os.environ["STUB_STATE"]
with open(state + ".lock", "a") as lk:
    fcntl.flock(lk, fcntl.LOCK_EX)
    try:
        n = int(open(state).read() or 0)
    except (OSError, ValueError):
        n = 0
    open(state, "w").write(str(n + 1))
sid = str(uuid.uuid4())
windows = {}
for w in ("five_hour", "seven_day"):
    step = float(os.environ.get("STUB_STEP_" + w, "0"))
    if step:
        windows[w] = {"utilization": (10.0 + n * step) / 100.0, "resetsAt": 1999999999, "status": "allowed"}
print(json.dumps({"type": "system", "subtype": "init", "session_id": sid, "model": "claude-haiku-5-5"}), flush=True)
if n < int(os.environ.get("STUB_FAIL_FIRST", "0")):
    print(json.dumps({"type": "result", "subtype": "error_during_execution", "is_error": True, "session_id": sid,
                      "result": os.environ.get("STUB_FAIL_TEXT", "API Error: 529 overloaded")}), flush=True)
    sys.exit(1)
print(json.dumps({"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "unifiedWindows": windows,
                  "overageStatus": "rejected", "isUsingOverage": False}}), flush=True)
time.sleep(float(os.environ.get("STUB_SLEEP", "0.15")))
v = [10, 1000, 20000, 200]
proj = os.path.join(os.environ["CLAUDE_CONFIG_DIR"], "projects", "-stub")
os.makedirs(proj, exist_ok=True)
ts = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
row = {"type": "assistant", "timestamp": ts, "cwd": os.getcwd(), "sessionId": sid,
       "message": {"id": "msg_" + sid, "model": "claude-haiku-5-5", "role": "assistant",
                   "usage": {"input_tokens": v[0], "cache_creation_input_tokens": v[1], "cache_read_input_tokens": v[2],
                             "output_tokens": v[3], "cache_creation": {"ephemeral_5m_input_tokens": 0,
                                                                      "ephemeral_1h_input_tokens": v[1]}}}}
open(os.path.join(proj, sid + ".jsonl"), "a").write(json.dumps(row) + "\n")
mu = {"claude-haiku-5-5": {"inputTokens": v[0], "cacheCreationInputTokens": v[1], "cacheReadInputTokens": v[2],
                           "outputTokens": v[3], "costUSD": 0.0004, "contextWindow": 1000000, "maxOutputTokens": 128000}}
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "session_id": sid, "num_turns": 1,
                  "total_cost_usd": 0.0004, "result": os.environ.get("STUB_TEXT", "OK"), "modelUsage": mu,
                  "permission_denials": []}), flush=True)
"""


def ev_env(tmp, name, **extra):
    base = os.path.join(tmp, name)
    bindir = os.path.join(base, "bin")
    os.makedirs(bindir)
    stub = os.path.join(bindir, "claude")
    with open(stub, "w") as f:
        f.write(STUB_CLAUDE % {"py": sys.executable})
    os.chmod(stub, 0o755)
    env = {"PATH": bindir + os.pathsep + os.environ.get("PATH", ""), "CLAUDE_CONFIG_DIR": os.path.join(base, "claude"),
           "TBR_DATA_DIR": os.path.join(base, "data"), "CODEX_HOME": os.path.join(base, "none"),
           "STUB_STATE": os.path.join(base, "calls")}
    os.makedirs(env["CLAUDE_CONFIG_DIR"])
    env.update(extra)
    return env


def test_rates(tmp):
    cdir = os.path.join(tmp, "claude-rates")
    proj = os.path.join(cdir, "projects", "-r")
    os.makedirs(proj)
    # A model the table does not know (price 3, cache read 0.08) and Sonnet billed at 2.5 instead of 2.
    for i, (inp, w1, cr, out) in enumerate([(100, 2000, 50000, 900), (5, 30000, 900000, 4000), (2000, 500, 1000, 50)]):
        for model, p, r in (("claude-newmodel-9", 3.0, 0.08), ("claude-sonnet-5-5", 2.5, 0.05)):
            usd = p * (inp + 2.0 * w1 + r * cr + 5.0 * out) / 1e6
            mu = {model: {"inputTokens": inp, "cacheCreationInputTokens": w1, "cacheReadInputTokens": cr,
                          "outputTokens": out, "cacheCreationEphemeral5mInputTokens": 0,
                          "cacheCreationEphemeral1hInputTokens": w1, "costUSD": usd}}
            write(os.path.join(proj, "%s-%d.jsonl" % (model, i)), [json.dumps({"type": "cost-state", "modelUsage": mu})])
    env = {"CLAUDE_CONFIG_DIR": cdir, "TBR_DATA_DIR": os.path.join(tmp, "data-rates"), "CODEX_HOME": os.path.join(tmp, "none")}
    code, out, err = run("token_counter.py", ["rates", "--json"], env)
    try:
        rep = dict((r["model"], r) for r in json.loads(out)["models"])
        new, son = rep["claude-newmodel-9"], rep["claude-sonnet-5-5"]
        good = (new["status"] == "NOT IN TABLE" and new["fitted"]["usd_per_million_input"] == 3.0
                and new["fitted"]["cache_read_weight"] == 0.08 and son["status"] == "PRICE DIFFERS"
                and son["fitted"]["usd_per_million_input"] == 2.5)
    except Exception as e:
        good, out = False, "%s %s %s" % (e, out, err)
    ok("rates: a new model's price and cache-read weight are learned from Claude Code's cost figures; a changed "
       "price is flagged", good, out)
    code, out, err = run("token_counter.py", ["rates", "--save"], env)
    code2, out2, _ = run("token_counter.py", ["rates", "--json"], env)
    try:
        st = dict((r["model"], r["status"]) for r in json.loads(out2)["models"])
        good = st == {"claude-newmodel-9": "matches", "claude-sonnet-5-5": "matches"}
    except Exception:
        good = False
    ok("rates --save: saved prices take precedence over the built-in table", good, (out, out2))


def test_intervals():
    sys.path.insert(0, HERE)
    import evaluator as ev
    t0 = NOW - timedelta(hours=2)
    m = lambda x: t0 + timedelta(minutes=x)
    rows = [(m(0), "seven_day", 10.0, 1, None), (m(10), "seven_day", 10.6, 1, None), (m(10.5), "seven_day", 11.0, 1, None),
            (m(30), "seven_day", 11.8, 1, None), (m(30.4), "seven_day", 12.0, 1, None), (m(40), "seven_day", 12.0, 1, None),
            # after a reset (new period) the reading starts again; no interval may span the two periods
            # after a reset the new period climbs past the old level; it has one tick only, so no full point
            (m(50), "seven_day", 13.0, 2, None), (m(51), "seven_day", 13.5, 2, None), (m(52), "seven_day", 14.0, 2, None)]
    rec = lambda x, v: {"ts": m(x), "v": v, "model": "claude-haiku-5-5", "tool": "claude"}
    recs = [rec(5, [0, 0, 0, 100, 0, 0]), rec(10.2, [0, 0, 0, 100, 0, 0]), rec(15, [0, 0, 0, 1000, 0, 0]), rec(20, [0, 0, 0, 2000, 0, 0]),
            rec(30.2, [0, 0, 0, 400, 0, 0]), rec(35, [0, 0, 0, 8000, 0, 0])]
    ivs = ev.point_intervals(rows, recs)
    good = (len(ivs) == 1 and ivs[0]["from_pct"] == 11 and ivs[0]["to_pct"] == 12 and ivs[0]["certain"]["output"] == 3000
            and ivs[0]["possible"]["output"] == 3500 and not ivs[0]["coarse"])
    ok("percent: one point is the usage between two ticks; certain and possible ranges; a reset starts a new period",
       good, ivs)
    rows2 = [(m(0), "w", 1.0, 1, None), (m(30), "w", 1.0, 1, None), (m(31), "w", 2.0, 1, None), (m(32), "w", 3.0, 1, None)]
    ivs = ev.point_intervals(rows2, recs)
    ok("percent: a stretch with nothing certainly inside it is flagged coarse, not reported as a measurement",
       len(ivs) == 1 and ivs[0]["coarse"], ivs)
    rows3 = [(m(0), "w", 1.0, 1, None), (m(14), "w", 1.0, 1, None), (m(16), "w", 2.0, 1, None), (m(29), "w", 2.0, 1, None),
             (m(36), "w", 3.0, 1, None)]
    ivs = ev.point_intervals(rows3, recs)
    ok("percent: a stretch whose possible usage is over 1.25 times its certain usage is flagged coarse",
       len(ivs) == 1 and ivs[0]["certain"]["output"] == 2000 and ivs[0]["possible"]["output"] == 11400 and ivs[0]["coarse"], ivs)


def test_graders(tmp):
    sys.path.insert(0, HERE)
    import evaluator as ev
    tasks = ev.bench_tasks()
    ok("bench: task hashes are stable, so runs months apart are compared only on identical tasks",
       [t["hash"] for t in tasks.values()] == [t["hash"] for t in ev.bench_tasks().values()] and len([t for t in tasks.values() if not t.get("spare")]) == 10, "")
    root = os.path.join(tmp, "grade", "task")
    os.makedirs(root)
    ev.write_files(root, tasks["csv-merge"]["files"])
    truth = {}
    for reg in ("north", "south", "west"):
        tot = 0
        for line in open(os.path.join(root, "data", reg + ".csv")).read().splitlines()[1:]:
            d, sku, units, price = line.split(",")
            if units.strip():
                tot += int(units) * round(float(price) * 100)
        truth[reg] = tot / 100.0
    os.makedirs(os.path.join(root, "out"))
    with open(os.path.join(root, "out", "summary.json"), "w") as f:
        json.dump(truth, f)
    right = tasks["csv-merge"]["grade"](root, "DONE")
    truth["west"] += 1
    with open(os.path.join(root, "out", "summary.json"), "w") as f:
        json.dump(truth, f)
    ok("bench graders: csv-merge passes the right totals and fails a wrong one", right and not tasks["csv-merge"]["grade"](root, ""), "")
    ev.write_files(root, tasks["definition"]["files"])
    rev = 0
    wrong = 0
    for line in open(os.path.join(root, "data", "orders.csv")).read().splitlines()[1:]:
        _i, d, st, amt = line.split(",")
        if int(d[5:7]) <= 3:
            if st in ("paid", "refund"):
                rev += round(float(amt) * 100)
            if st == "paid":
                wrong += round(float(amt) * 100)
    g = tasks["definition"]["grade"]
    ok("bench graders: definition passes revenue net of refunds and fails paid-only",
       g(root, "%.2f" % (rev / 100.0)) and g(root, "**%s**" % format(rev / 100.0, ",.2f")) and not g(root, "%.2f" % (wrong / 100.0)), "")
    ev.write_files(root, tasks["bugfix"]["files"])
    before = tasks["bugfix"]["grade"](root, "")
    with open(os.path.join(root, "stats.py"), "w") as f:
        f.write("import re\n\ndef median(xs):\n    s = sorted(xs)\n    n = len(s)\n    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2\n\n"
                "def parse_duration(text):\n    u = {'h': 3600, 'm': 60, 's': 1}\n    return sum(int(a) * u[b] for a, b in re.findall(r'(\\d+)([hms])', text))\n")
    ok("bench graders: bugfix fails the shipped code and passes a correct fix (hidden cases)", not before and tasks["bugfix"]["grade"](root, ""), "")
    g = tasks["explain"]["grade"]
    ok("bench graders: explain accepts about 400 words and rejects 50", g(root, "word " * 400) and not g(root, "word " * 50), "")


def test_evaluator(tmp):
    if os.name == "nt":
        return
    env = ev_env(tmp, "ev-cal", STUB_STEP_seven_day="0.1", STUB_STEP_five_hour="0.5", STUB_SLEEP="0.12")
    code, out, err = run("evaluator.py", ["account", "--plan", "Pro"], env)
    ok("account: the plan label is stored", code == 0 and "Plan label        pro" in out, (out, err))
    code, out, err = run("evaluator.py", ["calibrate", "--points", "1", "--model", "haiku", "--workers", "1",
                                          "--max-minutes", "1.5", "--max-usd", "1"], env)
    try:
        rows = [json.loads(x) for x in open(os.path.join(env["TBR_DATA_DIR"], "history", "calibrations.jsonl"))]
        cal = rows[-1]
        week = [iv for iv in cal["intervals"] if iv["window"] == "seven_day" and not iv["coarse"]]
        five = [iv for iv in cal["intervals"] if iv["window"] == "five_hour"]
        n_calls = int(open(env["STUB_STATE"]).read())
        # 0.1 points a call: a full point is 10 calls, each one request of known cost.
        per = week[0]["certain"]["requests"] / float(week[0]["points"]) if week else None
        good = (code == 0 and cal["stop"] == "done" and cal["plan"] == "pro" and week and 8 <= per <= 11
                and five and all(iv["coarse"] for iv in five) and 20 <= n_calls <= 30
                and cal["capacity"]["claude-haiku-5-5"]["context_window"] == 1000000)
    except Exception as e:
        good, cal = False, "%s %s %s" % (e, out, err)
    ok("calibrate: runs until the slow window has moved a full point between two ticks, measures it (about 10 "
       "requests a point here), and flags the fast window's 2-call points as too coarse", good, (out[-1500:], err[-500:]))
    ok("calibrate: says how much of the measured usage was its own workload",
       "calibration units finished inside it" in out, out[-800:])
    code, out, err = run("evaluator.py", ["percent", "--save"], env)
    ok("percent: the same readings give the figure again at no cost, and --save files it once",
       code == 0 and "seven_day" in out and "Saved 0 new" in out, (out, err))
    env2 = ev_env(tmp, "ev-bench", STUB_TEXT=" ".join(["word"] * 400))
    code, out, err = run("evaluator.py", ["bench", "--tasks", "explain", "--models", "haiku", "--repeat", "2", "--workers", "1"], env2)
    try:
        rows = [json.loads(x) for x in open(os.path.join(env2["TBR_DATA_DIR"], "history", "bench.jsonl"))]
        good = (code == 0 and len(rows) == 2 and all(r["passed"] and r["requests"] == 1 and r["tokens"] == 21210
                                                    and r["task"] == "explain" and r["plan"] == "unlabelled" for r in rows))
    except Exception as e:
        good, rows = False, "%s %s %s" % (e, out, err)
    ok("bench: each run is graded and its requests and tokens are read from the session log", good, rows)
    env2b = ev_env(tmp, "ev-bench-run", STUB_TEXT=" ".join(["word"] * 400))
    bench_file = os.path.join(env2b["TBR_DATA_DIR"], "history", "bench.jsonl")
    args = ["bench", "--tasks", "explain,sum", "--models", "haiku", "--efforts", "low,high", "--repeat", "2", "--workers", "2", "--run", "r1"]
    code, out, err = run("evaluator.py", args, env2b)
    rows = [json.loads(x) for x in open(bench_file)]
    mine = [r for r in rows if r.get("run") == "r1"]
    ok("bench --run: every run is saved with its level, suite, exact token split and Claude Code's own totals",
       code == 0 and len(mine) == 8 and all(r["level"] in (1, 3) and r["source"] == "session log"
                                            and (r["input"], r["cache_write"], r["cache_read"], r["output"]) == (10, 1000, 20000, 200)
                                            and r["claude_code_tokens"]["tokens"] == 21210 for r in mine)
       and sum(1 for r in mine if r["task"] == "sum" and not r["passed"]) == 4, (out[-600:], err[-300:]))
    code, out, err = run("evaluator.py", args, env2b)
    ok("bench --run: the same name again runs nothing that is already saved",
       code == 0 and "8 already saved and skipped" in out and len([1 for x in open(bench_file)]) == len(rows), out[-600:])
    env3 = ev_env(tmp, "ev-bench-stop", STUB_TEXT="7182", STUB_STEP_seven_day="5")
    code, out, err = run("evaluator.py", ["bench", "--tasks", "sum", "--models", "haiku", "--repeat", "8", "--workers", "1",
                                          "--run", "r2", "--stop-at", "20"], env3)
    rows3 = [json.loads(x) for x in open(os.path.join(env3["TBR_DATA_DIR"], "history", "bench.jsonl"))]
    # readings 10, 15, 20: the third run's reading is the stop; the run already started by then still finishes
    ok("bench --stop-at: no new run starts once a plan window reads the stop percent, and what ran is kept",
       code == 3 and "STOPPED EARLY" in out and len(rows3) in (3, 4) and all(r["passed"] for r in rows3), (out[-600:], err[-300:]))
    env4 = ev_env(tmp, "ev-bench-err", STUB_TEXT="7182", STUB_FAIL_FIRST="2")
    args4 = ["bench", "--tasks", "sum", "--models", "haiku", "--repeat", "3", "--workers", "1", "--run", "r3"]
    code, out, err = run("evaluator.py", args4, env4)
    hist4 = os.path.join(env4["TBR_DATA_DIR"], "history")
    n_ok, n_err = len(open(os.path.join(hist4, "bench.jsonl")).readlines()), len(open(os.path.join(hist4, "bench_errors.jsonl")).readlines())
    code2, out2, err2 = run("evaluator.py", args4, env4)
    ok("bench: a run that ends in an error is filed apart, not counted as a result, and tried again by the same --run",
       code == 4 and n_ok == 1 and n_err == 2 and code2 == 0 and "1 already saved and skipped" in out2
       and len(open(os.path.join(hist4, "bench.jsonl")).readlines()) == 3, (out[-400:], out2[-400:], err2[-300:]))
    env5 = ev_env(tmp, "ev-bench-outlimit", STUB_TEXT="7182", STUB_FAIL_FIRST="1",
                  STUB_FAIL_TEXT="API Error: Claude's response exceeded the 128000 output token maximum.")
    code, out, err = run("evaluator.py", ["bench", "--tasks", "sum", "--models", "haiku", "--repeat", "2", "--workers", "1", "--run", "r4"], env5)
    hist5 = os.path.join(env5["TBR_DATA_DIR"], "history")
    rows5 = [json.loads(l) for l in open(os.path.join(hist5, "bench.jsonl"))]
    ok("bench: a reply that runs past the model's output limit is the run's own failure: saved as a failed result, not retried",
       code == 0 and len(rows5) == 2 and not os.path.exists(os.path.join(hist5, "bench_errors.jsonl"))
       and [r.get("fail_reason") for r in rows5] == ["output limit", None] and [r["passed"] for r in rows5] == [False, True],
       (out[-400:], err[-300:]))
    # compare: four runs a month; a 30% rise is flagged, a steady task is not.
    hist = os.path.join(tmp, "ev-cmp")
    os.makedirs(hist)
    lines = []
    for month, toks in (("2026-10", [100, 102, 98, 101]), ("2026-11", [130, 128, 131, 133])):
        for i, t in enumerate(toks):
            lines.append(json.dumps({"ts": "%s-1%dT12:00:00+00:00" % (month, i), "task": "a", "task_hash": "h1",
                                     "model_asked": "haiku", "effort_asked": None, "passed": True, "tokens": t * 1000,
                                     "requests": 3, "weighted": t * 100, "usd": t / 1e4, "id": "a%s%d" % (month, i)}))
            lines.append(json.dumps({"ts": "%s-1%dT12:00:00+00:00" % (month, i), "task": "b", "task_hash": "h2",
                                     "model_asked": "haiku", "effort_asked": None, "passed": True, "tokens": 50000 + i * 100,
                                     "requests": 2, "weighted": 5000, "usd": 0.005, "id": "b%s%d" % (month, i)}))
    write(os.path.join(hist, "m1", "bench.jsonl"), lines)
    cal = [{"ts": "2026-10-05T00:00:00+00:00", "plan": "pro", "workload": "agentic", "id": "c1", "intervals": [
               {"window": "five_hour", "points": 1, "minutes": 3, "coarse": False, "from_pct": 1, "to_pct": 2,
                "certain": {"usd": 0.2, "weighted": 1000, "tokens": 9000, "requests": 4, "output": 1},
                "possible": {"usd": 0.22, "weighted": 1100, "tokens": 9500, "requests": 5, "output": 1}}]},
           {"ts": "2026-10-05T00:00:00+00:00", "plan": "ultra", "workload": "agentic", "id": "c2", "intervals": [
               {"window": "seven_day", "points": 1, "minutes": 14, "coarse": False, "from_pct": 1, "to_pct": 2,
                "certain": {"usd": 10.0, "weighted": 3e6, "tokens": 2e7, "requests": 400, "output": 1},
                "possible": {"usd": 10.4, "weighted": 3.1e6, "tokens": 2.1e7, "requests": 410, "output": 1}}]}]
    write(os.path.join(hist, "m2", "calibrations.jsonl"), [json.dumps(c) for c in cal])
    code, out, err = run("evaluator.py", ["compare", "--data", hist], ev_env(tmp, "ev-cmp-env"))
    ok("compare: a task whose tokens rose 30% month on month is flagged CHANGED; a steady one is not",
       code == 0 and "CHANGED +30%" in out and out.count("no clear change") >= 1, out)
    ok("compare --by plan: each plan's windows side by side, and a benchmark run as a share of each window",
       "plan pro, window five_hour" in out and "plan ultra, window seven_day" in out and "$0.2100" in out
       and "runs fill it" in out, out)
    code, out, err = run("evaluator.py", ["reading", "37", "--window", "five_hour", "--platform", "mobile"], env2)
    sys.path.insert(0, HERE)
    os.environ["TBR_DATA_DIR"] = env2["TBR_DATA_DIR"]
    try:
        import evaluator as ev
        got = [r for r in ev.readings() if r[1] == "five_hour" and r[2] == 37.0]
    finally:
        del os.environ["TBR_DATA_DIR"]
    ok("reading: a percentage seen in the Claude apps is recorded like any other reading", code == 0 and len(got) == 1, out)
    dest = os.path.join(tmp, "ev-export")
    code, out, err = run("evaluator.py", ["export", "--to", dest, "--label", "laptop"], env2)
    files = sorted(os.listdir(os.path.join(dest, "laptop"))) if os.path.isdir(os.path.join(dest, "laptop")) else []
    body = "".join(open(os.path.join(dest, "laptop", f)).read() for f in files)
    usage = list(csv.DictReader(io.StringIO(open(os.path.join(dest, "laptop", "usage_daily.csv")).read()))) if files else []
    ok("export: usage by day, readings and history are written; no session id, folder or prompt goes with them",
       code == 0 and {"usage_daily.csv", "readings.jsonl", "bench.jsonl", "README.md"} <= set(files)
       and sum(int(r["requests"]) for r in usage) == 2 and "session_id" not in body and env2["CLAUDE_CONFIG_DIR"] not in body
       and "word word" not in body, (out, err, files))


def test_task_report(tmp):
    root = os.path.join(tmp, "report-task")
    os.makedirs(root)
    env = {"CLAUDE_CONFIG_DIR": os.path.join(tmp, "report-claude"), "TBR_DATA_DIR": os.path.join(tmp, "report-data"),
           "CODEX_HOME": os.path.join(tmp, "none")}
    code, out, _ = run("tbr.py", ["init", "t", "--mode", "go"], env, b"do it", root)
    ok("init --mode go: the mode is recorded and Make It Go's rules are stated", code == 0 and "Mode: go" in out
       and "Make It Go" in out and open(os.path.join(root, "handoff", "MODE")).read().strip() == "go", out)
    write(os.path.join(root, "handoff", "PLAN.md"), [
        "BUDGET 100k tokens | RESERVE 10% | SPEND SOURCE MEASURED", "SESSION sonnet/medium | NEEDS B",
        "# | step | tier | model/effort | est high | done when", "1 | a | A | haiku/low | 5k | x", "2 | b | B | sonnet/medium | 12k | y",
        "TOTAL 17k | FITS yes"])
    m = [{"event": "init", "session": "s1", "spent_tokens": 1000, "plan_pct": {"seven_day": 20.0}},
         {"event": "gate", "step": "1", "unit": "tokens", "session": "s1", "spent_tokens": 1000, "est_expected_tokens": 5000, "est_high": 7500, "turns": "3", "requests": 2},
         {"event": "log", "step": "1", "status": "done", "session": "s1", "spent_tokens": 7000, "requests": 5},
         {"event": "gate", "step": "2", "unit": "tokens", "session": "s1", "spent_tokens": 7000, "est_expected_tokens": 4000, "est_high": 6000, "turns": "2", "requests": 5},
         {"event": "log", "step": "2", "status": "done", "session": "s1", "spent_tokens": 14000, "requests": 8}]
    write(os.path.join(root, "handoff", "metrics.jsonl"), [json.dumps(x) for x in m])
    for n in ("1", "2"):
        write(os.path.join(root, "handoff", "LEDGER.md"), ["%s | done | MEASURED | - | x" % n], "a")
        write(os.path.join(root, "handoff", "checks", "step-%s.txt" % n), ["$ check", "[exit %d] x" % (0 if n == "1" else 1)])
    code, out, err = run("tbr.py", ["report", "--json", "--verdict", "partial"], env, None, root)
    try:
        j = json.loads(out)
        st = dict((s["step"], s) for s in j["steps"])
        good = (st["1"]["actual"] == 6000 and st["2"]["actual"] == 7000 and st["1"]["plan_high"] == 5000
                and abs(j["precision"]["mean_abs_error"] - (0.2 + 0.75) / 2) < 1e-9 and j["precision"]["within_high"] == 1
                and j["total"]["tokens"] == 13000 and j["checks_passed"] == 1 and j["checks"] == 2 and j["verdict"] == "partial"
                and j["mode"] == "go")
    except Exception as e:
        good, out = False, "%s %s %s" % (e, out, err)
    ok("report: per step, actual = spend at log minus spend at gate, against the gate's estimate and the plan's; "
       "task total, checks passed and the user's verdict", good, out)
    hist = os.path.join(env["TBR_DATA_DIR"], "history", "tasks.jsonl")
    ok("report: filed in the evaluator's history for estimate-accuracy trends", os.path.exists(hist)
       and json.loads(open(hist).read().splitlines()[-1])["total"]["tokens"] == 13000, "")
    code, out, _ = run("tbr.py", ["complete", "--force"], env, None, root)
    ok("complete: in Make It Go mode every task gets its report by default", "run `tbr.py report` and show it" in out, out)
    root2 = os.path.join(tmp, "report-task2")
    os.makedirs(root2)
    run("tbr.py", ["init", "t2"], env, b"x", root2)
    code, out, _ = run("tbr.py", ["complete"], env, None, root2)
    ok("complete: in interactive mode (the default) the report is mandatory", "mandatory" in out, out)
    code, out, _ = run("tbr.py", ["standards", "--set", "report_after_go=always", "--set", "budget=$5"], env, None, root2)
    code, out, _ = run("tbr.py", ["standards"], env, None, root2)
    ok("standards: Make It Go's defaults are stored and shown with where each comes from",
       "report_after_go    always" in out and "$5" in out and "(default)" in out, out)
    code, out, _ = run("tbr.py", ["complete", "--force"], env, None, root)
    ok("complete: with report_after_go=always, Make It Go mode shows the report without asking", "standards: always" in out, out)
    os.makedirs(env["TBR_DATA_DIR"], exist_ok=True)
    reset = int(time.time()) + 86400
    write(os.path.join(env["TBR_DATA_DIR"], "statusline.jsonl"), [json.dumps(
        {"ts": datetime.now(timezone.utc).isoformat(), "source": "probe", "seven_day_pct": 93.0, "seven_day_resets_at": reset})])
    code, out, _ = run("tbr.py", ["gate", "--budget", "100k", "--spent", "1k", "--next", "1k", "--step", "1"], env, None, root2)
    ok("gate: Make It Go's stop_at_plan_pct (default 90) stops a step when a recent reading is above it, even with "
       "budget left", code == 3 and "stop_at_plan_pct" in out and "seven_day 93%" in out, out)
    run("tbr.py", ["standards", "--set", "stop_at_plan_pct=95"], env, None, root2)
    code, out, _ = run("tbr.py", ["gate", "--budget", "100k", "--spent", "1k", "--next", "1k"], env, None, root2)
    ok("gate: below the standard's percentage it goes ahead", code == 0 and out.startswith("GO"), out)
    logdir = os.path.join(tmp, "log-to")
    run("tbr.py", ["standards", "--set", "log_to=" + logdir], env, None, root2)
    code, out, err = run("tbr.py", ["report", "--json"], env, None, root)
    ok("report: with log_to in the standards, the history is exported there after each report",
       code == 0 and os.path.exists(os.path.join(logdir, "this-machine", "tasks.jsonl")) and "Logged to" in err, (out[-300:], err))
    # plan usage lines, the usage and time sections, and the new modes' complete messages
    code, out, _ = run("tbr.py", ["report"], env, None, root)
    ok("report: no 5-hour window reported -> one plain line; weekly before and after; usage and time shown",
       "5-hour: not reported by this account" in out and "Weekly: 20% before, 93% after, change +73 points" in out
       and "## Time" in out and "Estimated: no time estimate" in out and "Total usage:" in out
       and "- Step 1: estimated" in out, out)
    root3 = os.path.join(tmp, "report-task3")
    os.makedirs(root3)
    run("tbr.py", ["init", "p", "--mode", "project"], env, b"x", root3)
    write(os.path.join(root3, "handoff", "PLAN.md"), [
        "# | step | tier | model/effort | est high | time | done when", "1 | a | A | haiku/low | 5k | 2 min | x",
        "2 | b | B | sonnet/medium | 12k | 1h 30m | y"])
    write(os.path.join(root3, "handoff", "metrics.jsonl"), [json.dumps(
        {"event": "init", "ts": "2026-12-01T10:00:00Z", "plan_pct": {"seven_day": 20.0, "five_hour": 10.0}})])
    write(os.path.join(env["TBR_DATA_DIR"], "statusline.jsonl"), [json.dumps(
        {"ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "five_hour_pct": 35.0,
         "five_hour_resets_at": int(time.time()) + 3600, "seven_day_pct": 25.0, "seven_day_resets_at": int(time.time()) + 86400})])
    code, out, _ = run("tbr.py", ["report", "--json"], env, None, root3)
    try:
        j = json.loads(out)
        good = (j["plan_usage"]["five_hour"]["change"] == 25.0 and j["plan_usage"]["seven_day"]["change"] == 5.0
                and j["time"]["estimated_seconds"] == 92 * 60 and "usage" in j and j["mode"] == "interactive")
    except Exception as e:
        good = False
    ok("report json: weekly and 5-hour before, after and change; estimated time summed from the plan's time column", good, out)
    code, out, _ = run("tbr.py", ["report"], env, None, root3)
    ok("report: with a 5-hour window reported, both lines show before, after and the change",
       "Weekly: 20% before, 25% after, change +5 points" in out and "5-hour: 10% before, 35% after, change +25 points" in out
       and "Estimated: 1 h 32 min (from the plan's time column)" in out, out)
    code, out, _ = run("tbr.py", ["complete", "--force"], env, None, root3)
    ok("complete: Interactive (also under its old name, project) always runs the report and the summary", "report.py summary" in out and "mandatory" in out, out)
    root4 = os.path.join(tmp, "report-task4")
    os.makedirs(root4)
    code, out, _ = run("tbr.py", ["init", "s", "--mode", "skip"], env, b"x", root4)
    ok("init --mode skip (old name of Make It Go): says what it does, adds the skill's permission rules, and says plainly it cannot change "
       "Claude Code's own permission mode", code == 0 and "Mode: go" in out and "cannot change Claude Code's own permission mode" in out
       and "--permission-mode" in out and os.path.exists(os.path.join(root4, ".claude", "settings.json")), out)
    st4 = json.load(open(os.path.join(root4, ".claude", "settings.json")))["permissions"]["allow"]
    ok("Make It Go init allows the session tools (read, open, name, tag, message, send later) and never interrupt or archive",
       all("mcp__claude-code-remote__%s" % n in st4 for n in ("list_sessions", "get_session", "list_events", "create_session", "send_message", "set_session_title"))
       and not any(("interrupt" in r or "archive" in r) for r in st4), st4)
    code, out, _ = run("tbr.py", ["permissions", "--sessions", "read"], env, None, root4)
    ok("permissions --sessions read lists only the reading tools", "list_events" in out and "create_session" not in out, out)
    code, out, _ = run("tbr.py", ["complete", "--force"], env, None, root4)
    ok("complete: Make It Go reports by default", "Make It Go mode: run `tbr.py report`" in out, out)
    proj = os.path.join(tmp, "perm-proj")
    os.makedirs(os.path.join(proj, ".claude"))
    write(os.path.join(proj, ".claude", "settings.json"), [json.dumps({"model": "sonnet", "permissions": {"allow": ["Bash(npm test)"]}})])
    code, out, _ = run("tbr.py", ["permissions", "--apply", "--project", proj], env)
    code2, out2, _ = run("tbr.py", ["permissions", "--apply", "--project", proj], env)
    d = json.load(open(os.path.join(proj, ".claude", "settings.json")))
    allow = d["permissions"]["allow"]
    ok("permissions --apply: adds exact rules for the skill's five scripts, keeps existing settings, backs up once, "
       "and adds nothing twice", code == 0 and d["model"] == "sonnet" and "Bash(npm test)" in allow and len(allow) == 6
       and all(os.path.join(HERE, n) in " ".join(allow) for n in ("tbr.py", "token_counter.py", "evaluator.py", "handover.py", "orchestrate.py"))
       and os.path.exists(os.path.join(proj, ".claude", "settings.json.bak")) and "0 rule(s) added" in out2, (out, out2, allow))


def test_budget(tmp):
    """tbr.py budget: the explanation with this account's figures, any amount in any unit, conversions, the task's
    budget used by the gate, and the estimate given measured figures plus an --output (it once crashed there)."""
    sys.path.insert(0, HERE)
    import token_counter as counter
    cdir = os.path.join(tmp, "bud-claude")
    v = [0, 0, 0, 100000]
    write(os.path.join(cdir, "projects", "-b", "s1.jsonl"),
          [crow("b1", z(NOW - timedelta(minutes=5)), "/b", "s1", "claude-sonnet-5-5", v),
           crow("b2", z(NOW - timedelta(minutes=4)), "/b", "s1", "claude-sonnet-5-5", v)])
    per_token = 2 * counter.list_usd(v + [0, 0], "claude-sonnet-5-5") / 200000.0
    env = {"TBR_DATA_DIR": os.path.join(tmp, "bud-data"), "CLAUDE_CONFIG_DIR": cdir, "CODEX_HOME": os.path.join(tmp, "none")}
    root = os.path.join(tmp, "bud-task")
    os.makedirs(root)
    run("tbr.py", ["init", "budget task"], env, b"do it", cwd=root)
    code, out, err = run("tbr.py", ["gate", "--spent", "1", "--next", "1"], env, cwd=root)
    ok("gate: with no --budget and none set for the task, it says how to set one", code == 2 and "tbr.py budget" in err, (out, err))
    run("evaluator.py", ["calibration", "add", "--window", "seven_day", "--usd-per-point", "5", "--plan", "pro"], env)
    run("evaluator.py", ["calibration", "add", "--window", "seven_day", "--usd-per-point", "7", "--plan", "pro"], env)
    code, out, err = run("tbr.py", ["budget"], env, cwd=root)
    ok("budget: explains the three units in plain words, with this account's dollars per point",
       code == 0 and "ASK the user" in out and "cap on how much of your plan" in out and "Percent of your weekly limit" in out
       and "Dollars at list price" in out and "Tokens." in out and "at least $5.00" in out and "3% budget is $15.00" in out, (out, err))
    code, out, err = run("tbr.py", ["budget", "3%"], env, cwd=root)
    saved = json.load(open(os.path.join(root, "handoff", "BUDGET.json")))
    tok = "{:,}".format(int(round(15.0 / per_token)))
    ok("budget 3%: points of the weekly limit, converted at the lowest dollars per point ($15.00) and to tokens at this "
       "session's measured dollars per token; saved for the task",
       code == 0 and "= $15.00 at list price" in out and tok in out and saved["unit"] == "points"
       and saved["window"] == "seven_day" and saved["usd"] == 15.0, (out, err, saved, tok))
    code, out, err = run("tbr.py", ["gate", "--spent", "12", "--next", "1"], env, cwd=root)
    code2, out2, _ = run("tbr.py", ["gate", "--spent", "13", "--next", "1"], env, cwd=root)
    ok("gate without --budget uses the task's 3% ($15, less the 10% reserve): $12 + $1 is GO, $13 + $1 is STOP",
       code == 0 and "GO" in out and code2 == 3 and "STOP" in out2, (out, err, out2))
    code, out, err = run("tbr.py", ["gate", "--spent", "1", "--next", "1", "--unit", "tokens"], env, cwd=root)
    code2, out2, _ = run("tbr.py", ["gate", "--spent", "12", "--next", "1", "--unit", "usd"], env, cwd=root)
    code3, out3, _ = run("tbr.py", ["gate", "--spent", "13", "--next", "1", "--unit", "usd"], env, cwd=root)
    ok("gate: a task budget in percent is never read as another unit (tokens refused; usd uses its $15 conversion, "
       "so $12 + $1 is GO and $13 + $1 is STOP, not 3 read as $3)",
       code == 2 and "leave out --unit" in err and code2 == 0 and code3 == 3, (err, out2, out3))
    code, out, err = run("tbr.py", ["budget", "$10"], env, cwd=root)
    code2, out2, _ = run("tbr.py", ["budget", "2.5M", "tokens", "--default"], env, cwd=root)
    std = json.load(open(os.path.join(env["TBR_DATA_DIR"], "standards.json")))
    ok("budget: custom amounts in dollars ($10 = 2.00 points) and tokens (2.5M tokens, unquoted); --default keeps it for "
       "later tasks", code == 0 and "BUDGET $10.00" in out and "2.00 points" in out and "BUDGET 2,500,000 tokens" in out2
       and std.get("budget") == "2.5M tokens", (out, out2, std))
    # "use the estimate": the normal amount for this task
    root2 = os.path.join(tmp, "bud-task2")
    os.makedirs(root2)
    run("tbr.py", ["init", "estimate task"], env, b"do it", cwd=root2)
    code, out, err = run("tbr.py", ["budget", "use", "the", "estimate"], env, cwd=root2)
    ok("budget 'use the estimate' with no plan and no past tasks says to write the plan first",
       code == 2 and "write the plan" in err, (out, err))
    write(os.path.join(root2, "handoff", "PLAN.md"), ["# | step | tier | model/effort | est high | done when",
                                                     "1 | a | A | haiku/low | 120k | x", "2 | b | B | sonnet/medium | 60k | y"])
    code, out, err = run("tbr.py", ["budget", "--ask"], env, cwd=root2)
    code2, out2, _ = run("tbr.py", ["budget", "estimate"], env, cwd=root2)
    b2 = json.load(open(os.path.join(root2, "handoff", "BUDGET.json")))
    ok("budget: the question offers 'use the estimate', and it sets the plan's high total plus the 10% reserve "
       "(180,000 / 0.9 = 200,000 tokens), so the plan fits exactly",
       'say "use the estimate"' in out and "The estimate here: 200,000 tokens" in out and code2 == 0
       and b2["unit"] == "tokens" and abs(b2["amount"] - 200000) < 1e-6, (out, out2, b2))
    write(os.path.join(root2, "handoff", "PLAN.md"), ["# | step | tier | model/effort | est high | done when",
                                                     "1 | a | A | haiku/low | $4.50 | x", "2 | b | B | sonnet/medium | $4.50 | y"])
    code, out, err = run("tbr.py", ["budget", "normal"], env, cwd=root2)
    code2, out2, err2 = run("tbr.py", ["budget", "normal", "--default"], env, cwd=root2)
    ok("budget: a plan in dollars gives a dollar budget ($9 / 0.9 = $10.00); the estimate cannot become the default",
       code == 0 and "BUDGET $10.00 (the estimate" in out and code2 == 2, (out, err, err2))
    # --spent auto counts the task's spend from its init, not the whole session's
    write(os.path.join(cdir, "projects", "-b", "s1.jsonl"),
          [crow("b3", z(NOW - timedelta(minutes=1)), "/b", "s1", "claude-sonnet-5-5", v)], mode="a")
    one = counter.list_usd(v + [0, 0], "claude-sonnet-5-5")
    f2 = lambda x: ("%.2f" % x).rstrip("0").rstrip(".")
    code, out, err = run("tbr.py", ["gate", "--budget", "100", "--unit", "usd", "--spent", "auto", "--next", "0"], env, cwd=root)
    code2, out2, _ = run("tbr.py", ["gate", "--budget", "100", "--unit", "usd", "--spent", "auto", "--next", "0",
                                    "--whole-session"], env, cwd=root)
    ok("gate --spent auto: a task begun partway through a session counts only the session's spend since the task's "
       "init (one request here, not three); --whole-session counts all of it",
       ("this task (since its init" in out and "GO: spent %s +" % f2(one) in out
        and "GO: spent %s +" % f2(3 * one) in out2 and "this task" not in out2), (out, err, out2, one))
    code, out, err = run("tbr.py", ["budget", "lots"], env, cwd=root)
    ok("budget: an amount without a number is refused with examples", code == 2 and "e.g. 3%" in err, err)
    code, out, err = run("tbr.py", ["estimate", "--turns", "3", "--from", "claude", "--output", "2500", "--growth", "1k"], env, cwd=root)
    ok("estimate --from claude with a given --output and --growth (text such as 1k) uses them in place of the measured "
       "ones", code == 0 and "output 2,500/request" in out and "growth 1,000/request" in out, (out, err))


def test_skill_text():
    """Claude Code replaces $0, $1... in SKILL.md with the words typed after the skill's name, so a dollar sign followed
    by a digit would be garbled ('$0.004' once read 'Next.004'). The text must not contain one."""
    text = open(os.path.join(HERE, "..", "SKILL.md"), encoding="utf-8").read()
    bad = [m.group(0) for m in re.finditer(r".{12}\$[0-9]", text)]
    ok("SKILL.md has no dollar sign followed by a digit (Claude Code substitutes those with the skill's arguments)",
       not bad, bad[:3])


def test_calibration_features(tmp):
    """Other sources' running totals, whole-period points, hand-entered calibrations, the calibration model that
    tbr.py applies on its own, per-session drill-down, characters per token, and the mode question."""
    sys.path.insert(0, HERE)
    import evaluator as ev
    base = NOW - timedelta(hours=3)
    m = lambda x: base + timedelta(minutes=x)
    # readings: 30 -> 31 at minute 10, 31 -> 32 at minute 40 (no reading in between), 32 -> 33 at minute 41
    rows = [(m(0), "w", 30.0, 1, None), (m(9.9), "w", 30.0, 1, None), (m(10), "w", 31.0, 1, None),
            (m(39.9), "w", 31.0, 1, None), (m(40), "w", 32.0, 1, None), (m(40.9), "w", 32.0, 1, None),
            (m(41), "w", 33.0, 1, None)]
    rec = lambda x, out: {"ts": m(x), "v": [0, 0, 0, out, 0, 0], "model": "claude-haiku-5-5", "tool": "claude"}
    recs = [rec(20, 1000)]
    snaps = {"other": [dict(_t=m(5), usd=100.0, input=0, output=0, cache_read=0, cache_write=0, model="claude-opus-5-5"),
                       dict(_t=m(45), usd=130.0, input=0, output=1000, cache_read=0, cache_write=0, model="claude-opus-5-5")]}
    whole = ev.point_intervals(rows, recs, whole=True, external=snaps)
    good = (len(whole) == 1 and whole[0]["points"] == 2 and whole[0]["possible"]["external_usd"] == 30.0
            and whole[0]["certain"]["external_usd"] == 0 and whole[0]["external_sources"] == ["other"] and whole[0]["coarse"])
    ok("percent --whole: one stretch from the first tick to the last (31% to 33%); another source's running totals "
       "add $30 that may be inside it, none certainly (its snapshots fall outside the ticks), so it is flagged coarse",
       good, whole)
    four = [dict(snaps["other"][0]), dict(snaps["other"][0], _t=m(12), usd=105.0), dict(snaps["other"][0], _t=m(38), usd=125.0),
            dict(snaps["other"][1])]
    pts = [iv for iv in ev.point_intervals(rows, recs, external={"other": four}) if iv["from_pct"] == 31]
    ok("percent: another source's certain usage in a point is between its snapshots inside the ticks ($125 - $105 = $20); "
       "its possible usage between those outside them ($130 - $100 = $30)",
       len(pts) == 1 and pts[0]["certain"]["external_usd"] == 20.0 and pts[0]["possible"]["external_usd"] == 30.0, pts)
    adj = ev.point_intervals(rows, recs, external={"other": snaps["other"][1:]})
    ok("percent: a source with no snapshot before a stretch is listed as not covered, not counted as zero",
       adj and all(iv["external_not_covered"] == ["other"] for iv in adj), adj)
    env = {"TBR_DATA_DIR": os.path.join(tmp, "cal-data"), "CLAUDE_CONFIG_DIR": os.path.join(tmp, "cal-claude"),
           "CODEX_HOME": os.path.join(tmp, "none")}
    rec_json = json.dumps({"ccr": {"updated_at": "2026-12-06T19:17:24.820984Z", "session_context": {"model": "claude-opus-5-5"},
                                   "external_metadata": {"usage": {"cache_read_tokens": 1965198974, "cache_write_tokens": 32196418,
                                                                   "cost_usd": 744.0543241, "input_tokens": 249708,
                                                                   "output_tokens": 10326580}}}})
    code, out, err = run("evaluator.py", ["external", "add", "--source", "s2", "--json", "-"], env, rec_json.encode())
    code2, out2, _ = run("evaluator.py", ["external", "add", "--source", "s2", "--json", "-"], env, rec_json.encode())
    saved = ev.read_jsonl(os.path.join(env["TBR_DATA_DIR"], "external.jsonl"))
    ok("external add: a pasted session record gives the running total as of its own update time, and the same "
       "total twice is kept once", code == 0 and len(saved) == 1 and saved[0]["usd"] == 744.0543241
       and saved[0]["as_of"].startswith("2026-12-06T19:17:24") and saved[0]["cache_read"] == 1965198974
       and "nothing added" in out2, (out, err, out2, saved))
    later_json = rec_json.replace("19:17:24.820984Z", "19:48:28.732520Z")
    code, out, _ = run("evaluator.py", ["external", "add", "--source", "s2", "--json", "-"], env, later_json.encode())
    n_stale = len(ev.read_jsonl(os.path.join(env["TBR_DATA_DIR"], "external.jsonl")))
    code2, out2, _ = run("evaluator.py", ["external", "add", "--source", "s2", "--idle", "--json", "-"], env, later_json.encode())
    n_idle = len(ev.read_jsonl(os.path.join(env["TBR_DATA_DIR"], "external.jsonl")))
    ok("external add: a later record with unchanged totals is not taken as zero usage in between (a running session's "
       "totals refresh only at turn ends), unless --idle says the source was idle",
       n_stale == 1 and "usage since then is unknown" in out and n_idle == 2, (out, out2, n_stale, n_idle))
    with open(os.path.join(env["TBR_DATA_DIR"], "external.jsonl"), "w") as f:
        f.write(json.dumps(saved[0]) + "\n")     # back to the one snapshot, for the checks below
    code, out, err = run("evaluator.py", ["calibration", "add", "--window", "five_hour", "--usd-per-point", "2.5",
                                          "--plan", "pro"], env)
    write(os.path.join(tmp, "cal.csv"), ["window,usd_per_point,plan,model", "five_hour,3.5,pro,sonnet", "seven_day,30,pro,"])
    code2, out2, err2 = run("evaluator.py", ["calibration", "import", os.path.join(tmp, "cal.csv")], env)
    run("evaluator.py", ["account", "--plan", "pro"], env)
    code3, out3, _ = run("evaluator.py", ["model", "--json"], env)
    try:
        mj = json.loads(out3)
        good = (mj["windows"]["five_hour"]["usd_per_point_low"] == 2.5 and mj["windows"]["five_hour"]["usd_per_point_median"] == 3.0
                and mj["windows"]["seven_day"]["usd_per_point_median"] == 30.0)
    except Exception:
        good, mj = False, out3
    ok("calibration add/import: figures typed in or read from a CSV go straight into the calibration model",
       code == 0 and code2 == 0 and good, (out, err, out2, err2, mj))
    root = os.path.join(tmp, "cal-task")
    os.makedirs(root)
    run("tbr.py", ["init", "c", "--mode", "go"], env, b"x", root)
    code, out, err = run("tbr.py", ["gate", "--unit", "points", "--window", "five_hour", "--budget", "4", "--spent", "7",
                                    "--next", "1.5"], env, None, root)
    ok("gate --unit points: a plan-percent budget is converted at the lowest measured dollars per point ($2.50), "
       "so 4 points = $10, and $7 spent + $1.50 next fits under $10 less the 10% reserve",
       "budget 4 points = $10.00" in out and code == 0, (out, err))
    code, out, err = run("tbr.py", ["gate", "--unit", "points", "--window", "five_hour", "--budget", "4", "--spent", "8.5",
                                    "--next", "1"], env, None, root)
    ok("gate --unit points: STOP once dollars spent plus the next step pass the converted budget less the reserve",
       code == 3 and "STOP" in out, (out, err))
    hist = os.path.join(env["TBR_DATA_DIR"], "history", "tasks.jsonl")
    write(hist, [json.dumps({"ts": "2026-12-01T00:00:00+00:00", "id": "t%d" % i, "steps": [
        {"actual": 2000 * (i + 1), "gate_expected": 1000 * (i + 1), "gate_expected_uncorrected": 1000 * (i + 1)}]})
        for i in range(3)], "a")
    run("evaluator.py", ["model"], env)
    code, out, _ = run("tbr.py", ["estimate", "--turns", "2", "--context", "10000", "--growth", "0", "--output", "0"], env)
    code2, out2, _ = run("tbr.py", ["estimate", "--turns", "2", "--context", "10000", "--growth", "0", "--output", "0",
                                    "--no-learned"], env)
    ok("learned correction: after 3 steps that took twice their estimate, estimates are doubled with no step by the "
       "user (and --no-learned turns it off)", "CORRECTED x2.00, learned from 3 measured steps" in out
       and "expected 40,000 tokens" in out and "expected 20,000 tokens" in out2, (out, out2))
    # sessions: two sessions in the logs
    P = os.path.join(env["CLAUDE_CONFIG_DIR"], "projects", "-s")
    t1, t2 = z(NOW - timedelta(minutes=50)), z(NOW - timedelta(minutes=10))
    write(os.path.join(P, "sa.jsonl"), [crow("sa1", t1, "/w", "sa", "claude-sonnet-5-5", [0, 0, 0, 100000]),
                                        crow("sa2", t2, "/w", "sa", "claude-sonnet-5-5", [0, 0, 0, 100000])])
    write(os.path.join(P, "sb.jsonl"), [crow("sb1", t2, "/w", "sb", "claude-haiku-5-5", [0, 0, 0, 100000])])
    code, out, err = run("evaluator.py", ["sessions", "--since", "2h", "--window", "seven_day"], env)
    ok("sessions: each session's requests and dollars, its share, and its plan points from the calibration model "
       "($2.00 of Sonnet at $30 a point = 0.07)", code == 0 and "$2.00" in out and "0.07" in out and "sb" in out
       and "97.6%" in out, (out, err))
    code, out, err = run("evaluator.py", ["sessions", "--since", "2h", "--session", "sa", "--window", "seven_day",
                                          "--recent", "60"], env)
    ok("sessions --session: one session drilled down, mid-run: tokens by kind, dollars by model, plan points and "
       "the pace of the last hour", code == 0 and "MEASURED tokens   200,000" in out and "0.07 points of seven_day" in out
       and "$2.00 an hour" in out, (out, err))
    # characters per token
    P2 = os.path.join(tmp, "cpt-claude", "projects", "-c")
    lines = []
    for i in range(25):
        lines.append(json.dumps({"type": "assistant", "timestamp": t1, "sessionId": "c", "message": {
            "id": "c%d" % i, "model": "claude-haiku-5-5", "role": "assistant",
            "content": [{"type": "text", "text": "x" * 300}], "usage": {"output_tokens": 100}}}))
    lines.append(json.dumps({"type": "assistant", "timestamp": t1, "sessionId": "c", "message": {
        "id": "th", "model": "claude-haiku-5-5", "role": "assistant",
        "content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": "y" * 50}], "usage": {"output_tokens": 900}}}))
    write(os.path.join(P2, "c.jsonl"), lines)
    code, out, _ = run("token_counter.py", ["textrate", "--json"], {"CLAUDE_CONFIG_DIR": os.path.join(tmp, "cpt-claude")})
    code2, out2, _ = run("token_counter.py", ["textrate", "--json"], {"CLAUDE_CONFIG_DIR": os.path.join(tmp, "empty-claude")})
    try:
        good = json.loads(out)["value"] == 3.0 and "built in" in json.loads(out2)["source"]
    except Exception:
        good = False
    ok("textrate: characters per output token measured from text-only replies (replies with thinking left out); "
       "the built-in measurement where there are no logs", good, (out, out2))
    # the mode question
    env_m = {"TBR_DATA_DIR": os.path.join(tmp, "mode-data")}
    c1, o1, _ = run("tbr.py", ["mode"], env_m, None, tmp)
    c2, o2, _ = run("tbr.py", ["mode"], env_m, None, tmp)
    run("tbr.py", ["mode", "go"], env_m, None, tmp)
    c3, o3, _ = run("tbr.py", ["mode"], env_m, None, tmp)
    r4 = os.path.join(tmp, "mode-task")
    os.makedirs(r4)
    c4, o4, _ = run("tbr.py", ["init", "m"], env_m, b"x", r4)
    run("tbr.py", ["mode", "--clear"], env_m, None, tmp)
    c5, o5, _ = run("tbr.py", ["mode"], env_m, None, tmp)
    ok("mode: the first task asks with the full explanation, later ones with one line, until a default is saved; "
       "the default is then used by every task until cleared",
       "ASK the user, as a card" in o1 and "Make It Go   I run straight through" in o1
       and o2.startswith("ASK, as a card, every time") and "DEFAULT go" in o3 and "Mode: go" in o4
       and o5.startswith("ASK, as a card, every time"), (o1, o2, o3, o4, o5))


def test_pricing(tmp):
    """Per-request pricing, the price table, thinking, the split by model and effort, characters per token, count."""
    sys.path.insert(0, HERE)
    import token_counter as counter
    import evaluator as ev
    import units
    import tbr
    import handover

    # -- the price table
    ok("price table: every priced model in models.json follows the structure the weights assume (5-minute write 1.25x, "
       "1-hour write 2x, output 5x input), so none is skipped", counter.PRICING.get("skipped") == []
       and "models.json" in counter.PRICING["source"], counter.PRICING)
    want = {"claude-opus-5-5": (0.05, 4.0), "claude-opus-5": (0.1, 5.0), "claude-opus-4-8": (0.1, 5.0),
            "claude-sonnet-5": (0.1, 2.0), "claude-sonnet-4-6": (0.1, 3.0), "claude-haiku-4-5": (0.1, 1.0),
            "claude-fable-5-1": (0.025, 10.0), "claude-fable-5": (0.1, 10.0), "claude-mythos-5-1": (0.025, 10.0)}
    got = dict((m, counter.rate(m)) for m in want)
    ok("price table: older models are priced from models.json too (Opus 5 $5 and x0.1, Fable 5.1 $10 and x0.025, "
       "Mythos as its Fable twin)", got == want, got)
    ids = {"claude-opus-5-5[1m]": 4.0, "us.anthropic.claude-opus-5-5": 4.0, "claude-haiku-4-5-20251001": 1.0,
           "anthropic.claude-haiku-4-5-20251001-v1:0": 1.0, "claude-opus-4-5@20251101": 5.0, "CLAUDE-SONNET-5-5": 2.0,
           "claude-opus-4-1-20250805": None, "claude-opus-5-9": None, "gpt-5": None}
    got = dict((m, counter.rate(m)[1]) for m in ids)
    ok("price table: an id with a date, a provider prefix or [1m] finds its model; an id with one more version "
       "number is a different model and stays unpriced", got == ids, got)
    data = os.path.join(tmp, "data-collide")
    os.makedirs(data)
    with open(os.path.join(data, "rates.json"), "w") as f:
        json.dump({"models": [{"prefix": "claude-opus-5", "cache_read_weight": 0.1, "usd_per_million_input": 5.0},
                              {"prefix": "claude-newfam", "cache_read_weight": 0.2, "usd_per_million_input": 7.0}]}, f)
    os.environ["TBR_DATA_DIR"] = data
    try:
        counter.load_rates()
        got = (counter.rate("claude-opus-5-5"), counter.rate("claude-opus-5"), counter.rate("claude-opus-5-20260101"),
               counter.rate("claude-newfam-3-1"))
    finally:
        os.environ.pop("TBR_DATA_DIR", None)
        counter.load_rates()
    ok("price table: a saved price for claude-opus-5 does not reprice claude-opus-5-5 (it did: $5 and x0.1 instead "
       "of $4 and x0.05); a family prefix still covers its versions",
       got == ((0.05, 4.0), (0.1, 5.0), (0.1, 5.0), (0.2, 7.0)), got)

    # -- each request priced from its own usage block
    cdir = os.path.join(tmp, "claude-pricing")
    P = os.path.join(cdir, "projects", "-p")
    O, H, S, F = "claude-opus-5-5", "claude-haiku-5-5", "claude-sonnet-5-5", "claude-fable-5-2"
    ts = "2026-12-01T10:00:%02dZ"
    v = [100, 1000, 100000, 200]            # base on Opus 5.5: 100 + 1,250 + 5,000 + 1,000 = 7,350 weighted = $0.0294

    def row(mid, sid, model, vec, usage=None, extra=None, cc=(None, 0)):
        d = json.loads(crow(mid, ts % (len(mid) % 50), "/p", sid, model, vec, (vec[1] if cc[0] is None else cc[0], cc[1])))
        d["message"]["usage"].update(usage or {})
        d.update(extra or {})
        return json.dumps(d)

    it = lambda kind, vec, model=None: dict({"type": kind, "input_tokens": vec[0], "cache_creation_input_tokens": vec[1],
                                             "cache_read_input_tokens": vec[2], "output_tokens": vec[3]},
                                            **({"model": model} if model else {}))
    def refusal_row(mid, sid, cat, fell_back, out_tokens=0):
        if fell_back:
            d = json.loads(row(mid, sid, "claude-opus-4-8", [412, 0, 0, 264], {"iterations": [
                {"type": "message", "model": "claude-fable-5", "input_tokens": 535, "output_tokens": 0,
                 "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0},
                {"type": "fallback_message", "model": "claude-opus-4-8", "input_tokens": 412, "output_tokens": 264,
                 "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}]}))
            d["message"]["content"] = [{"type": "fallback", "from": {"model": "claude-fable-5"},
                                        "to": {"model": "claude-opus-4-8"}, "trigger": {"type": "refusal", "category": cat}},
                                       {"type": "text", "text": "Hi! How can I help you today?"}]
            d["message"]["stop_reason"], d["message"]["stop_details"] = "end_turn", None
        else:
            d = json.loads(row(mid, sid, F, [412, 0, 0, out_tokens]))
            d["message"]["stop_reason"], d["message"]["content"] = "refusal", []
            if cat != "absent":
                d["message"]["stop_details"] = {"type": "refusal", "category": cat, "explanation": "declined"}
        return json.dumps(d)

    write(os.path.join(P, "p.jsonl"), [
        row("std", "p-std", O, v, {"speed": "standard", "inference_geo": "global", "service_tier": "standard"}),
        row("fast", "p-fast", O, v, {"speed": "fast", "inference_geo": "global"}),
        row("us", "p-us", O, v, {"speed": "standard", "inference_geo": "us"}),
        row("fastus", "p-fastus", O, v, {"speed": "fast", "inference_geo": "us"}),
        row("search", "p-search", O, v, {"server_tool_use": {"web_search_requests": 3, "web_fetch_requests": 2}}),
        row("h-at", "p-h-at", H, [1000, 0, 99000, 100]),                 # prompt exactly 100,000: base card
        row("h-over", "p-h-over", H, [1001, 0, 99000, 100]),             # 100,001: every token kind x5
        # one response, two model calls: 60,000 and 120,000 prompt tokens; only the second is over the threshold
        row("h-iter", "p-h-iter", H, [2000, 0, 178000, 200],
            {"iterations": [it("message", [1000, 0, 59000, 100]), it("message", [1000, 0, 119000, 100])]}),
        # an advisor's call inside a Sonnet response: its tokens are Opus tokens
        row("adv", "p-adv", S, [500, 0, 20000, 300],
            {"iterations": [it("message", [500, 0, 20000, 300]), it("advisor_message", [20000, 0, 0, 400], O)]}),
        # Fable declined, Opus 4.8 answered: each model's call is its own
        row("fb", "p-fb", "claude-opus-4-8", [3000, 0, 0, 800],
            {"iterations": [it("message", [3000, 0, 0, 50]), it("fallback_message", [3000, 0, 0, 800], "claude-opus-4-8")]},
            {"requestedModel": F}),
        row("think", "p-think", F, [10, 0, 0, 200], {"output_tokens_details": {"thinking_tokens": 150}},
            {"effort": "high", "perTurnEffort": "low"}),
    ] + [refusal_row(*x) for x in (
        # the refusals-and-fallback docs' own example (verbatim usage): Fable 5 declined (cyber) before any output,
        # Opus 4.8 answered; a cyber refusal before output is not billed, its tokens are still reported
        ("doc-fb", "p-doc-fb", "cyber", True), ("doc-fb-bio", "p-doc-fb-bio", "bio", True),
        # plain refusals on Fable 5.2, 412 input tokens: before output in cyber or a null category (free), in bio
        # (billed), mid-stream (billed: 30 output tokens), and with no category logged (priced as billed)
        ("r-cyber", "p-r-cyber", "cyber", False), ("r-null", "p-r-null", None, False), ("r-bio", "p-r-bio", "bio", False),
        ("r-mid", "p-r-mid", "cyber", False, 30), ("r-none", "p-r-none", "absent", False))])
    env = {"CLAUDE_CONFIG_DIR": cdir, "TBR_DATA_DIR": os.path.join(tmp, "data-pricing"), "CODEX_HOME": os.path.join(tmp, "none")}
    code, out, err = run("token_counter.py", ["--tool", "claude", "--since", "all", "--span", "1d", "--utc", "--by",
                                              "session,model,effort", "--cost", "--effective", "--thinking", "--csv"], env)
    rows = csv_rows(out)
    r = dict(((x.get("session"), x.get("model")), x) for x in rows)
    usd = lambda sid, model: (r.get((sid, model)) or {}).get("usd")
    ok("--by takes several keys at once (session,model,effort), each its own CSV column",
       code == 0 and rows and all(k in rows[0] for k in ("session", "model", "effort", "thinking")), (out[:300], err))
    refusals = dict((k + ("/" + m if k.startswith("p-doc") else ""), usd(k, m)) for k, m in (("p-doc-fb", "claude-fable-5"), ("p-doc-fb", "claude-opus-4-8"),
                    ("p-doc-fb-bio", "claude-fable-5"), ("p-r-cyber", F), ("p-r-null", F), ("p-r-bio", F),
                    ("p-r-mid", F), ("p-r-none", F)))
    ok("refusals, as the docs bill them: in the docs' fallback example the declined Fable 5 attempt (cyber, before "
       "any output) costs $0 and Opus 4.8 its own $0.0087; in bio the declined attempt is billed ($0.0053)",
       refusals["p-doc-fb/claude-fable-5"] in ("0", "0.0", "0.0000")
       and refusals["p-doc-fb/claude-opus-4-8"] == "0.0087" and refusals["p-doc-fb-bio/claude-fable-5"] == "0.0053",
       refusals)
    ok("refusals: a plain refusal before any output is free in cyber or a null category, billed in bio ($0.0033), "
       "billed mid-stream ($0.0045), and priced as billed when no category was logged; tokens are kept either way",
       refusals["p-r-cyber"] in ("0", "0.0", "0.0000") and refusals["p-r-null"] in ("0", "0.0", "0.0000")
       and refusals["p-r-bio"] == "0.0033" and refusals["p-r-mid"] == "0.0045" and refusals["p-r-none"] == "0.0033"
       and (r.get(("p-r-cyber", F)) or {}).get("input") == "412", (refusals, r.get(("p-r-cyber", F))))
    ok("fast mode: a request whose usage says speed fast costs twice the table price ($0.0588, not $0.0294); the "
       "standard request beside it is unchanged", usd("p-std", O) == "0.0294" and usd("p-fast", O) == "0.0588"
       and r[("p-fast", O)]["effective"] == "14700", (usd("p-std", O), usd("p-fast", O)))
    ok("US-only inference: x1.1 on every token kind ($0.0323), and on top of fast mode ($0.0647)",
       usd("p-us", O) == "0.0323" and usd("p-fastus", O) == "0.0647", (usd("p-us", O), usd("p-fastus", O)))
    ok("web searches: $10 per 1,000 on top of the tokens (3 searches: $0.0294 + $0.03); fetches are free",
       usd("p-search", O) == "0.0594", usd("p-search", O))
    ok("Haiku 5.5 long prompt: a request of exactly 100,000 prompt tokens is on the base card ($0.0011), one of "
       "100,001 pays 5x on every token kind ($0.0057)", usd("p-h-at", H) == "0.0011" and usd("p-h-over", H) == "0.0057"
       and r[("p-h-over", H)]["effective"] == "57005", (usd("p-h-at", H), usd("p-h-over", H)))
    ok("a response that ran the model twice is priced call by call: 60,000 and 120,000 prompt tokens cost "
       "7,400 + 5 x 13,400 = 74,400 weighted, not 5 x 20,800 as one 180,000-token request",
       (r.get(("p-h-iter", H)) or {}).get("effective") == "74400" and r[("p-h-iter", H)]["requests"] == "1", r.get(("p-h-iter", H)))
    a_s, a_o = r.get(("p-adv", S)) or {}, r.get(("p-adv", O)) or {}
    ok("an advisor's call inside a response is counted under the advisor's model (20,000 in, 400 out on Opus), "
       "the rest under the model that answered",
       [a_s.get(k) for k in ("input", "cache_read", "output")] == ["500", "20000", "300"]
       and [a_o.get(k) for k in ("input", "output")] == ["20000", "400"], (a_s, a_o))
    f_f, f_o = r.get(("p-fb", F)) or {}, r.get(("p-fb", "claude-opus-4-8")) or {}
    ok("a declined request that fell back: the first call belongs to the model that was asked for, the answer to "
       "the model that gave it", [f_f.get(k) for k in ("input", "output")] == ["3000", "50"]
       and [f_o.get(k) for k in ("input", "output")] == ["3000", "800"], (f_f, f_o))
    th = r.get(("p-think", F)) or {}
    ok("thinking: the tokens the log records as reasoning are shown as part of output (150 of 200), and the effort "
       "is the one the request was sent with (perTurnEffort)", th.get("thinking") == "150" and th.get("output") == "200"
       and th.get("effort") == "low", th)
    code, out, err = run("token_counter.py", ["--tool", "claude", "--since", "all", "--span", "1d", "--utc", "--cost"], env)
    ok("the footer says which requests were priced off the base table and how many web searches are in the dollars",
       "2 on fast mode" in out and "2 on US-only inference" in out and "2 on a long prompt" in out
       and "3 web search(es), $0.03" in out, out[-700:])

    # -- rates: totals that hold specially priced requests are left out of the flat-price check
    rdir = os.path.join(tmp, "claude-rates-fast")
    rp = os.path.join(rdir, "projects", "-r")
    usd2 = 2 * 4.0 * 7350 / 1e6
    mu = {O: {"inputTokens": 100, "cacheCreationInputTokens": 1000, "cacheReadInputTokens": 100000, "outputTokens": 200,
              "cacheCreationEphemeral5mInputTokens": 1000, "cacheCreationEphemeral1hInputTokens": 0, "costUSD": usd2}}
    write(os.path.join(rp, "r-fast.jsonl"), [row("rf", "r-fast", O, v, {"speed": "fast"}),
                                             json.dumps({"type": "cost-state", "modelUsage": mu})])
    env_r = {"CLAUDE_CONFIG_DIR": rdir, "TBR_DATA_DIR": os.path.join(tmp, "data-rates-fast"), "CODEX_HOME": os.path.join(tmp, "none")}
    code, out, err = run("token_counter.py", ["rates", "--save", "--json"], env_r)
    try:
        d = json.loads(out)
        good = d["session_totals_left_out"] == 1 and d["models"] == [] and not os.path.exists(
            os.path.join(env_r["TBR_DATA_DIR"], "rates.json")) or json.load(open(os.path.join(env_r["TBR_DATA_DIR"], "rates.json")))["models"] == []
    except Exception as e:
        good, out = False, "%s %s %s" % (e, out, err)
    ok("rates: a session run in fast mode is left out of the flat-price check, so `rates --save` cannot learn a "
       "doubled price for every Opus request", good, out)

    # -- the split by model and effort
    recs = [x for x in counter.read_claude(os.path.join(cdir, "projects"), counter.new_stats()).values()
            if not x["session"].startswith(("p-r-", "p-doc-"))]     # the refusal rows have their own checks
    split = dict(((x["model"], x["effort"]), x) for x in counter.breakdown(recs))
    one = split.get((F, "low")) or {}
    ok("breakdown: one row per model and effort with requests, tokens by kind, thinking, weighted and dollars "
       "(the declined Fable call lands on its own effort row)", one.get("thinking") == 150 and one.get("output") == 200
       and one.get("requests") == 1 and (split.get((F, "unknown")) or {}).get("output") == 50
       and abs(sum(x["usd"] for x in split.values()) - sum(counter.rec_usd(x) for x in recs)) < 1e-5, split)
    t = ev.totals(recs)
    ok("evaluator totals: per-request prices, thinking and web searches, and the same split by model and effort",
       t["thinking"] == 150 and t["web_searches"] == 3 and len(t["by_model_effort"]) == len(split)
       and abs(t["usd"] - sum(counter.rec_usd(x) for x in recs)) < 1e-6, t)
    import contextlib
    buf = io.StringIO()
    iv = {"window": "seven_day", "from_pct": 10, "to_pct": 12, "points": 2, "minutes": 30.0, "coarse": False,
          "certain": t, "possible": t}
    with contextlib.redirect_stdout(buf):
        ev.show_intervals([iv], detail=True)
    txt = buf.getvalue()
    ok("percent --detail: under each stretch, the tokens of ONE point by model and effort (a 2-point stretch "
       "shows half of each figure: 75 of the 150 thinking tokens)", "one point, by model and effort" in txt
       and re.search(r"claude-fable-5-2\s+low\s+0\.5\s+5\s+0\s+0\s+100\s+75\s", txt), txt)

    # -- weights that depend on the model, outside the counter
    u = {"input": 1000, "cacheWrite": 100, "cacheRead": 10000, "output": 200}
    ok("units: cache reads weigh 0.1 on Haiku 5.5, 0.05 on Opus 5.5 and 0.025 on Fable 5.2 (2,700 / 2,450 weighted "
       "of the same usage), and a dated id finds its price",
       [units.effective_tokens(u, m) for m in (None, H, O, F)] == [3200.0, 3200.0, 2700.0, 2450.0]
       and abs(units.cost_usd({"input": 1e6}, "claude-haiku-4-5-20251001") - 1.0) < 1e-9
       and abs(units.cost_usd({"input": 1e6}, "claude-opus-4-5") - 5.0) < 1e-9,
       [units.effective_tokens(u, m) for m in (None, H, O, F)])
    raw, plain = tbr.estimate_cost(98000, 1000, 500, 5, 2.0, 0.1)
    _raw, tiered = tbr.estimate_cost(98000, 1000, 500, 5, 2.0, 0.1, (100000, 5.0))
    # requests send 99k, 100k, 101k, 102k, 103k: the last three are over 100,000 and cost 5x
    by_hand = sum((0.1 * (98000 + 1000 * i) + 2000 + 2500) * (5 if 98000 + 1000 * (i + 1) > 100000 else 1) for i in range(5))
    ok("estimate: on a model with a long-prompt price, the requests that send over its threshold cost 5x "
       "(3 of these 5), and nothing changes for other models", abs(tiered - by_hand) < 1e-6 and tiered > 2.5 * plain
       and abs(plain - (0.1 * (5 * 98000 + 1000 * 10) + 2 * 5000 + 5 * 2500)) < 1e-6, (plain, tiered, by_hand))
    base = handover.cost(180000, 2500, 1100, 15, True)
    ok("fresh-session check: the cost of carrying on uses the session model's own cache-read weight (re-reading "
       "180,000 tokens 15 times costs half as much at 0.05 as at 0.1) and its long-prompt price",
       abs(base - (15 * 180000 * 0.1 + 2500 * 2 * 15 + 2500 * 0.1 * 105 + 15 * 1100 * 5 + 180000 * 1.9)) < 1e-6
       and handover.cost(180000, 2500, 1100, 15, True, 0.05) < base - 0.05 * 15 * 180000 + 1
       and abs(handover.cost(180000, 2500, 1100, 15, True, 0.1, (100000, 5.0)) - 5 * base) < 1e-6,
       (base, handover.cost(180000, 2500, 1100, 15, True, 0.05)))
    st = counter.session_stats([x for x in recs if x["session"] == "p-h-over"])
    ok("session --json carries what the estimate and the fresh-session check need: the model's cache-read weight "
       "and its long-prompt price", st["read_weight"] == 0.1 and st["long_prompt"] == [100000, 5.0]
       and st["priced_off_base"] == {"long_prompt": 1}, st)

    # -- characters per token: input measured from what each step added to the prompt
    tdir = os.path.join(tmp, "claude-textrate")
    lines, prompt = [], 10000
    for i in range(13):
        lines.append(json.dumps({"type": "assistant", "timestamp": ts % i, "sessionId": "t", "message": {
            "id": "t%d" % i, "model": S, "role": "assistant", "content": [{"type": "tool_use", "id": "x", "name": "Read", "input": {}}],
            "usage": {"input_tokens": 5, "cache_read_input_tokens": prompt - 5, "output_tokens": 100,
                      "output_tokens_details": {"thinking_tokens": 40}}}}))
        lines.append(json.dumps({"type": "user", "timestamp": ts % i, "sessionId": "t", "message": {
            "role": "user", "content": [{"type": "tool_result", "tool_use_id": "x", "content": [{"type": "text", "text": "c" * 3000}]}]}}))
        prompt += 1000 + (100 - 40)        # 3,000 characters became 1,000 tokens; the reply returns without its thinking
    write(os.path.join(tdir, "projects", "-t", "t.jsonl"), lines)
    code, out, err = run("token_counter.py", ["textrate", "--json"], {"CLAUDE_CONFIG_DIR": tdir})
    try:
        d = json.loads(out)
        good = d["input"]["value"] == 3.0 and d["input"]["by_model"] == {S: 3.0} and "12 steps" in d["input"]["source"] \
            and "built in" in d["source"]
    except Exception as e:
        good, out = False, "%s %s %s" % (e, out, err)
    ok("textrate: characters per INPUT token measured from the logs: what a step's new material added to the next "
       "prompt, the reply's thinking not counted as sent back (3,000 characters -> 1,000 tokens = 3.0)", good, out)

    # -- count: estimated on this computer unless --exact asks the token counting endpoint
    doc = os.path.join(tmp, "count-me.txt")
    with open(doc, "w") as f:
        f.write("c" * 6000)
    env_c = {"CLAUDE_CONFIG_DIR": tdir, "PATH": os.path.join(tmp, "no-bin"), "PYTHONPATH": ""}
    code, out, err = run("token_counter.py", ["count", doc, "--model", S, "--json", "--exact"], env_c)
    try:
        d = json.loads(out)
        f0 = d["files"][0]
        good = (d["exact"] is False and d["tokens"] == 2240 and f0["kind"] == "prose"
                and "2.68 characters per token (prose text, new tokenizer" in f0["how"]
                and f0["tokens_low"] < 2240 < f0["tokens_high"] and f0["tokens_via_read"] == 2240 + 128 + 2)
    except Exception as e:
        good, out = False, "%s %s %s" % (e, out, err)
    ok("count: with no way to reach the token counting endpoint, the figure is ESTIMATED at the measured characters "
       "per token for that kind of text and the model's tokenizer (6,000 characters of prose -> 2,240 tokens, likely "
       "range around it), plus the Read tool's line numbers (one line: 2,370)", good, out)
    ok("tokenizers: Haiku 4.5, Sonnet 4.6 and dated or prefixed ids of them are on the older tokenizer; Opus 4.7, 4.8 "
       "and every 5.x model on the current one (claude-opus-4 does not swallow claude-opus-4-7)",
       [counter.tokenizer(m) for m in ("claude-haiku-4-5-20251001", "us.anthropic.claude-sonnet-4-6", "claude-opus-4-1",
                                       "claude-opus-4-7", "claude-opus-4-8", "claude-fable-5-2", "claude-haiku-5-5")]
       == ["old", "old", "old", "new", "new", "new", "new"])
    kinds = [counter.text_kind(n, t) for n, t in (("a.py", ""), ("b.json", ""), ("c.md", ""), ("d.log", ""),
             ("x.txt", json.dumps([{"a": [1, 2, {"b": "c"}], "name": "n%d" % i} for i in range(5)])), ("x.txt", "The quick brown fox jumps over the lazy dog. " * 20),
             ("x.txt", "drwxr-xr-x  2 root root 4096 Dec 10 10:00 bin\n" * 20),
             ("x.txt", "def f(a, b):\n    return {'k': a[0] + b[1]}  # (x)\n" * 20))]
    ok("kind of text: from the content (JSON, prose, command output, code), else from the extension",
       kinds == ["code", "json", "prose", "output", "json", "prose", "output", "code"], kinds)
    ok("older tokenizer: the same prose is fewer tokens on Haiku 4.5 than on Haiku 5.5 (3.48 against 2.68 characters "
       "per token, measured)", counter.text_rate("prose", "claude-haiku-4-5") == 3.483
       and counter.text_rate("prose", "claude-haiku-5-5") == 2.678)
    fake = os.path.join(tmp, "fake-sdk", "anthropic")
    os.makedirs(fake)
    with open(os.path.join(fake, "__init__.py"), "w") as f:
        f.write("class _R:\n    input_tokens = 4325\n"
                "class _F:\n    input_tokens = 5\n"
                "class _M:\n    def count_tokens(self, model, messages):\n"
                "        assert model == 'claude-sonnet-5-5'\n"
                "        if messages[0]['content'] == 'x':\n            return _F()\n"
                "        assert len(messages[0]['content']) == 6000\n        return _R()\n"
                "class Anthropic:\n    messages = _M()\n")
    env_c["PYTHONPATH"] = os.path.dirname(fake)
    code, out, err = run("token_counter.py", ["count", doc, "--model", S, "--exact"], env_c)
    code2, out2, _ = run("token_counter.py", ["count", doc, "--model", S], env_c)
    ok("count: with --exact, where the endpoint answers, its figure is used and labelled MEASURED (the model's own "
       "count, less the message framing found by counting one character: 4,325 - 4 = 4,321); without --exact the endpoint is never called and the text stays on this computer",
       code == 0 and "MEASURED for claude-sonnet-5-5: 4,321 tokens" in out
       and "ESTIMATED for claude-sonnet-5-5: 2,240 tokens" in out2 and "Nothing left this computer" in out2, (out, out2, err))


def main():
    if "--live" in sys.argv:
        return live_check()
    # The checks build their own Claude and data folders; a data folder set for real use must not leak into them.
    os.environ.pop("TBR_DATA_DIR", None)
    tmp = tempfile.mkdtemp(prefix="tbr-selftest-")
    try:
        env = test_counter(tmp)
        sl = test_statusline(tmp, env)
        test_tbr(tmp, env, sl)
        test_real_shapes(tmp)
        test_steps(tmp)
        test_probe(tmp)
        test_live_stub(tmp)
        test_rates(tmp)
        test_pricing(tmp)
        test_model_switch_compactions(tmp)
        test_intervals()
        test_graders(tmp)
        test_evaluator(tmp)
        test_task_report(tmp)
        test_skill_text()
        test_calibration_features(tmp)
        test_budget(tmp)
        if "--perf" in sys.argv:
            test_perf(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    failed = [n for n, good in RESULTS if not good]
    print("\n%d checks, %d passed, %d failed (Python %s)" % (len(RESULTS), len(RESULTS) - len(failed), len(failed),
                                                           sys.version.split()[0]))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
