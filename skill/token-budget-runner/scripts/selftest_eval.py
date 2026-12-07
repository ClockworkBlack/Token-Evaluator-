#!/usr/bin/env python3
"""Offline self-test for evaluate.py (fake claude output through an injectable runner)."""
import json, os, sys, tempfile, io, contextlib, subprocess, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import evaluate as ev

PASS = FAIL = 0
def check(name, cond):
    global PASS, FAIL
    if cond: PASS += 1
    else:
        FAIL += 1; print("FAIL:", name)

GOOD = open(os.path.join(ev.ROOT, "tests/tier-round1/answers/haiku-low-1/answers.py")).read()
def fake_json(model, text, actual=None, err=False, cost=0.05):
    actual = actual or model
    return json.dumps({"is_error": err, "result": text, "duration_ms": 4000, "duration_api_ms": 3500,
        "total_cost_usd": cost, "usage": {"input_tokens": 10, "cache_creation_input_tokens": 1000,
        "cache_read_input_tokens": 2000, "output_tokens": 500, "output_tokens_details": {"thinking_tokens": 100}},
        "modelUsage": {actual: {"costUSD": cost}}})

calls = []
def runner(prompt, model, effort, cwd, timeout):
    calls.append((model, effort, cwd, os.listdir(cwd)))
    if model == "bogus":
        return "Error: unknown model", 1
    if model == "claude-opus-4-1":
        return fake_json(model, "```python\n" + GOOD + "\n```", actual="claude-opus-5-5", cost=0.2), 0
    if model == "weak":
        return fake_json(model, "```python\ndef compare_semver(a,b):return 0\nANSWERS={}\n```", cost=0.01), 0
    return fake_json(model, "Here:\n```python\n" + GOOD + "\n```", cost=0.05 if effort == "low" else 0.5), 0

# parse
r = ev.parse_cli_json(fake_json("m", "x", actual="n"), "m")
check("actual model", r["actual_model"] == "n" and r["model_mismatch"])
check("eff tokens", abs(r["effective_tokens"] - (10 + 1000 * 1.25 + 200 + 2500)) < 1e-6)
check("thinking", r["thinking"] == 100)
try: ev.parse_cli_json("garbage", "m"); check("junk raises", False)
except ValueError: check("junk raises", True)
check("grade parse", ev.parse_grade("haiku-low-1   6/6  B1 ok") == (6, 6))
check("code extract", "def " in ev.extract_code("a\n```python\ndef f(): pass\n```\n"))
check("models current", "claude-haiku-5-5" in ev.resolve_models("current") and "claude-haiku-4-5" not in ev.resolve_models("current"))
check("efforts all", ev.resolve_efforts("all") == ev.EFFORTS)

d = tempfile.mkdtemp()
argv = ["run", "--suite", "tier1", "--models", "claude-opus-4-1,weak,bogus,good", "--efforts", "low,high",
        "--reps", "1", "--parallel", "3", "--out", d, "--quiet"]
with contextlib.redirect_stdout(io.StringIO()):
    ev.main(argv, runner=runner)
recs = ev.read_runs(d)
check("8 records", len(recs) == 8)
check("fresh empty cwd", all(c[3] == [] for c in calls))
op = [x for x in recs if x["model"] == "claude-opus-4-1"][0]
check("mismatch flagged", op["model_mismatch"] and op["actual_model"] == "claude-opus-5-5" and op["pass"] == 6)
check("bogus is error", all(x["error"] for x in recs if x["model"] == "bogus"))
check("weak fails", [x for x in recs if x["model"] == "weak"][0]["pass"] < 6)
n = len(calls)
with contextlib.redirect_stdout(io.StringIO()):
    ev.main(argv, runner=runner)
check("resume skips good", len(calls) - n == 2 and True)  # only the 2 bogus errors retried

# summarize + routing
rows = ev.aggregate(ev.read_runs(d))
good = {(r["model"], r["effort"]): r for r in rows}
check("pass counts", good[("good", "low")]["passed"] == 6 and good[("good", "low")]["of"] == 6)
check("wilson range", 0 < good[("good", "low")]["ci_low"] < 1)
rt = ev.routing(rows, min_results=1)["tier1"]
check("routing picks cheapest equal", rt["recommended"]["model"] == "weak" or rt["recommended"]["effort"] == "low")
check("routing not weak", rt["recommended"]["model"] != "weak")
out = io.StringIO()
with contextlib.redirect_stdout(out):
    ev.main(["summarize", d, "--advanced"])
check("table text", "passed (95% range)" in out.getvalue() and "ran as claude-opus-5-5" in out.getvalue())
check("routing.json written", os.path.exists(os.path.join(d, "routing.json")))
out = io.StringIO()
with contextlib.redirect_stdout(out):
    ev.main(["summarize", d, "--json"])
check("json output", "routing" in json.loads(out.getvalue()))

# custom suite
d2 = tempfile.mkdtemp()
def r2(prompt, model, effort, cwd, timeout):
    return fake_json(model, "42"), 0
with contextlib.redirect_stdout(io.StringIO()):
    ev.main(["run", "--suite", "custom", "--task", "6x7?", "--expect", "42", "--models", "m", "--efforts", "low", "--out", d2, "--quiet"], runner=r2)
    ev.main(["run", "--suite", "custom", "--task", "6x7?", "--check", "grep -q 42 answer.txt", "--models", "m", "--efforts", "high", "--out", d2, "--quiet"], runner=r2)
check("custom expect+check", [x["pass"] for x in ev.read_runs(d2)] == [1, 1])
# dry run makes no calls
n = len(calls); out = io.StringIO()
with contextlib.redirect_stdout(out):
    ev.main(["run", "--models", "current", "--efforts", "all", "--dry-run"], runner=runner)
check("dry run", len(calls) == n and "Estimated total" in out.getvalue())
# route: packaged defaults, and a user's own routing.json wins
out = io.StringIO()
with contextlib.redirect_stdout(out):
    rc = ev.main(["route", "--tier", "C"])
check("route tier C built-in", rc in (0, None) and "opus at high effort" in out.getvalue() and "built-in" in out.getvalue())
home = tempfile.mkdtemp(); os.environ["TBR_HOME"] = home
json.dump({"tiers": {"C": {"model": "sonnet", "effort": "high", "for": "x"}}}, open(os.path.join(home, "routing.json"), "w"))
out = io.StringIO()
with contextlib.redirect_stdout(out):
    ev.main(["route", "--tier", "C"])
check("route user override", "sonnet at high effort" in out.getvalue() and "your saved routing" in out.getvalue())
del os.environ["TBR_HOME"]
# efforts_for: 'all' respects each model's supported efforts (isolated from any real saved prefs)
import tempfile as _tf
_iso = _tf.mkdtemp()
_old_cwd = os.getcwd()
os.environ["TBR_HOME"] = os.path.join(_iso, "home")
os.chdir(_iso)
check("efforts_for catalog", ev.efforts_for("claude-opus-4-5", "all") == ["low", "medium", "high"]
      and ev.efforts_for("claude-haiku-4-5", "all") == ["default"]
      and ev.efforts_for("claude-future-9", "all") == ev.EFFORTS and ev.efforts_for("claude-opus-5-5", "low,high") == ["low", "high"])
# bundled measured priors: an estimate with no user history starts from them, not from a guess
_est = ev.estimate(["claude-sonnet-5-5"], ["medium"], "tier2", 1, search_dir=os.path.join(_iso, "none"))
check("estimate: no history uses the measured priors shipped with the skill",
      _est["rows"][0]["source"].startswith("measured, shipped with the skill") and _est["rows"][0]["cost_usd"] > 0)
_pri = ev.build_priors([os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tests", "eval-mass", "tier2")])
check("priors: built from runs.jsonl with n, cost, seconds and pass counts",
      all(set(v) >= {"n", "cost_usd", "seconds", "passed", "total"} for m in _pri.get("tier2", {}).values() for v in m.values()) and bool(_pri.get("tier2")))
# the saved exclusion (x.eval.exclude_efforts) drops an effort from "all" but not from a named list
import prefs as _prefs
_prefs.set_("x.eval.exclude_efforts", "max", "alltime", _iso)
check("exclude_efforts max: 'all' leaves max out, a named effort still runs",
      "max" not in ev.efforts_for("claude-future-9", "all") and ev.efforts_for("claude-future-9", "all") == ["low", "medium", "high", "xhigh"]
      and ev.efforts_for("claude-sonnet-5-5", "max") == ["max"])
os.chdir(_old_cwd)
del os.environ["TBR_HOME"]

# ============================================================ harder suites (tier3, tier3tools) with throwaway stub graders
check("tier1 routing skipped below 15 results", "skipped" in ev.routing(rows)["tier1"])
check("SUITES entries unpack via [:2], suite_opts", all(len(ev.SUITES[x][:2]) == 2 for x in ev.SUITES)
      and ev.suite_opts("tier1") == {} and ev.suite_opts("tier3tools") == {"tools": True} and ev.suite_opts("nope") == {}
      and ev.SUITES["tier3"][:2] == ("tests/tier3-hard", "grade3.py")
      and ev.SUITES["tier3tools"][:2] == ("tests/tier3-tools", "grade3t.py"))
bp = ev.build_parser()
_a = bp.parse_args(["run", "--suite", "tier3", "--max-usd-per-run", "3"])
check("--max-usd-per-run parsed", _a.max_usd_per_run == 3.0)
with contextlib.redirect_stdout(io.StringIO()) as _h:
    try: bp.parse_args(["run", "--help"])
    except SystemExit: pass
check("run help text lists suites and the cap", "tier3tools" in _h.getvalue() and "max-usd-per-run" in _h.getvalue())

STUB_T3 = '''import sys, os, json
f = sys.argv[1]
p = os.path.join(f, "answers.py")
src = open(p).read() if os.path.exists(p) else ""
if "HANG" in src:
    import time; time.sleep(60)
ids = ["A1","A2","A3","B1","B2","B3","C1","C2","C3","D1","D2","D3"]
good = ids[:8] if "def " in src else []
print(os.path.basename(f), "%d/12 " % len(good), " ".join(i + (" ok" if i in good else " FAIL") for i in ids))
print("TASKS " + json.dumps({i: (1.0 if i in good else 0.0) for i in ids}))
print("SCORE %s/12" % float(len(good)))
'''
STUB_TT = '''import sys, os, json
f = sys.argv[1]
ids = ["E1","E2","E3","E4"]
good = [i for i in ids if os.path.exists(os.path.join(f, i.lower(), "out.txt")) and "ok" in open(os.path.join(f, i.lower(), "out.txt")).read()]
print(os.path.basename(f), "%d/4 " % len(good), " ".join(i + (" ok" if i in good else " FAIL") for i in ids))
print("TASKS " + json.dumps({i: (1.0 if i in good else 0.0) for i in ids}))
print("SCORE %s/4" % float(len(good)))
'''
_root = tempfile.mkdtemp(prefix="selftest-root-")
for d, gname, gsrc in (("tests/tier3-hard", "grade3.py", STUB_T3), ("tests/tier3-tools", "grade3t.py", STUB_TT)):
    os.makedirs(os.path.join(_root, d))
    open(os.path.join(_root, d, gname), "w").write(gsrc)
    open(os.path.join(_root, d, "TASKS.md"), "w").write("# Tasks\n\nINSTRUCTION PARAGRAPH\n\nBODY of " + d + "\n")
for e in ("e1", "e2", "e3", "e4"):
    os.makedirs(os.path.join(_root, "tests/tier3-tools/given", e))
    open(os.path.join(_root, "tests/tier3-tools/given", e, "README.md"), "w").write("readme " + e)
_old_root = ev.ROOT
ev.ROOT = _root
_old_home = os.environ.get("TBR_HOME")
os.environ["TBR_HOME"] = tempfile.mkdtemp()
os.environ["TBR_SECRET"] = "x"

check("tier3 prompt: heading and paragraph dropped, no-tools override",
      ev.tier_prompt("tier3") == "# Tasks\n\n" + ev.OVERRIDE + "BODY of tests/tier3-hard\n")
check("tier3tools prompt uses TOOL_OVERRIDE", ev.tier_prompt("tier3tools") == "# Tasks\n\n" + ev.TOOL_OVERRIDE + "BODY of tests/tier3-tools\n"
      and "Bash for python3" in ev.TOOL_OVERRIDE and "do not use tools" not in ev.tier_prompt("tier3tools"))

# --- NDJSON parsing
def ndjson(model, tool_inputs, text="done", is_error=False, subtype="success", cost=0.3):
    ev_ = [{"type": "system", "subtype": "init"}]
    for i, (nm, inp) in enumerate(tool_inputs):
        ev_.append({"type": "assistant", "message": {"id": "m%d" % i, "content": [{"type": "text", "text": "x"}, {"type": "tool_use", "id": "t%d" % i, "name": nm, "input": inp}]}})
        ev_.append({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t%d" % i}]}})
    ev_.append({"type": "result", "subtype": subtype, "is_error": is_error, "result": text, "duration_ms": 9000, "duration_api_ms": 8000,
                "total_cost_usd": cost, "num_turns": len(tool_inputs) + 1,
                "usage": {"input_tokens": 5, "cache_creation_input_tokens": 100, "cache_read_input_tokens": 200, "output_tokens": 50},
                "modelUsage": {model: {"costUSD": cost}}})
    return "\n".join(json.dumps(x) for x in ev_) + "\n"
_pr = ev.parse_cli_json(ndjson("m", [("Write", {"file_path": "a", "content": "SECRETBODY"}), ("Bash", {"command": "python3 -V"})]), "m")
check("ndjson: result event used, tool inputs in own field, counts", _pr["result"] == "done" and _pr["tool_calls"] == 2 and _pr["requests"] == 2
      and _pr["tool_inputs"][0][0] == "Write" and _pr["num_turns"] == 3 and _pr["cost_usd"] == 0.3)
check("single JSON object has no tool fields", "tool_inputs" not in ev.parse_cli_json(fake_json("m", "x"), "m"))
try: ev.parse_cli_json('{"type": "assistant"}\n{"type": "user"}\n', "m"); check("ndjson without result raises", False)
except ValueError: check("ndjson without result raises", True)

# --- audit unit tests
W = os.path.join(tempfile.gettempdir(), "tbr-eval-ABC123"); RD = os.path.join(_root, "run1")
def aud(*strings):
    return ev.audit_tool_inputs([("Bash", {"command": x}) for x in strings], W, RD)
for good_s in ("python3 -m unittest 2>/dev/null", "#!/usr/bin/env python3\nprint(1)", "mask = ~mask", 'print("...")',
               "from . import slug", '"https://example.com/a/b"', "python3 -I e1/solve.py", "ls " + W + "/e1", "x = a / b", "head = '/usr/bin/python3'"):
    h, w = aud(good_s)
    check("audit clean: %r" % good_s[:34], h is None and w == [])
for bad_s in ("cat " + os.path.join(_root, "tests/tier3-tools/hidden.b64"), 'os.path.expanduser("~/.claude")', "ls " + ev.ROOT, "cat /x/harder-evals/a",
              "ls /proc/self/environ", "open('" + RD + "/runs.jsonl')", "ls " + os.path.join(tempfile.gettempdir(), "tbr-eval-OTHER9"), "cat tier3-hard/grade3.py",
              "cat hidden.b64"):
    h, w = aud(bad_s)
    check("audit hard: %r" % bad_s[-30:], h is not None)
for warn_s in ("cat ../x", 'open("/tmp/scratch.txt", "w")', "ls ~/notes", "echo $HOME"):
    h, w = aud(warn_s)
    check("audit warn only: %r" % warn_s, h is None and len(w) >= 1)
check("audit: own work folder and its path are never matched", aud("cd " + W + " && python3 e1/x.py")[0] is None and aud("cd " + W)[1] == [])
check("audit reads nested Write/Edit inputs", ev.audit_tool_inputs([("Write", {"file_path": "e1/a.py", "content": "open('hidden.b64')"})], W, RD)[0] is not None)

# --- copy_out
_src = tempfile.mkdtemp(); _dst = os.path.join(tempfile.mkdtemp(), "keep")
os.makedirs(os.path.join(_src, "e1/__pycache__")); os.makedirs(_dst)
open(os.path.join(_dst, "stale.txt"), "w").write("old")
open(os.path.join(_src, "e1/a.py"), "w").write("a"); open(os.path.join(_src, "e1/__pycache__/a.pyc"), "w").write("c")
open(os.path.join(_src, "big.bin"), "wb").write(b"x" * 2000)
os.symlink("/etc", os.path.join(_src, "linkdir")); os.symlink("/etc/hostname", os.path.join(_src, "linkfile"))
for i in range(8): open(os.path.join(_src, "f%d.txt" % i), "w").write("z")
_n = ev.copy_out(_src, _dst, max_files=5, max_bytes=1000)
_got = sorted(os.path.relpath(os.path.join(r, f), _dst) for r, ds, fs in os.walk(_dst) for f in fs)
check("copy_out: stale removed, symlinks/pycache/big skipped, capped", _n == 5 and len(_got) == 5 and "stale.txt" not in _got
      and not any("pycache" in g or "link" in g or "big" in g for g in _got))

# --- env and command line of the real runner (subprocess.run replaced)
_cap = {}
_real_run = subprocess.run
def _fake_run(cmd, **kw):
    _cap["cmd"], _cap["kw"] = cmd, kw
    return subprocess.CompletedProcess(cmd, 0, "{}", "")
subprocess.run = _fake_run
os.environ["PWD"] = "/somewhere"
try:
    ev.cli_runner("P", "m1", "high", "/w", 5)
    c0, k0 = list(_cap["cmd"]), _cap["kw"]
    ev.cli_runner("P", "m1", "high", "/w", 5, tools=True, max_usd=8)
    c1, k1 = list(_cap["cmd"]), _cap["kw"]
finally:
    subprocess.run = _real_run
check("cli no-tools: --tools empty, json, strict mcp, no persistence", c0[c0.index("--tools") + 1] == "" and "--strict-mcp-config" in c0
      and "--no-session-persistence" in c0 and c0[c0.index("--output-format") + 1] == "json" and "--restricted" not in c0)
check("cli tools: stream-json verbose, restricted, no prompts, python3 only, no web", c1[c1.index("--output-format") + 1] == "stream-json" and "--verbose" in c1
      and "--restricted" in c1 and c1[c1.index("--permission-prompts") + 1] == "none" and c1[c1.index("--permission-mode") + 1] == "acceptEdits"
      and c1[c1.index("--tools") + 1] == "Read,Write,Edit,Glob,Grep,Bash" and "Bash(python3 *)" in c1[c1.index("--allowedTools") + 1]
      and "WebFetch" in c1[c1.index("--disallowedTools") + 1] and c1[c1.index("--max-budget-usd") + 1] == "8" and "--strict-mcp-config" in c1
      and "--max-budget-usd" not in c0)
check("env scrub: no TBR_*, PWD, OLDPWD; PIP_NO_INDEX=1", not any(k.startswith("TBR_") or k in ("PWD", "OLDPWD") for k in k1["env"])
      and k1["env"]["PIP_NO_INDEX"] == "1" and k1["cwd"] == "/w")
del os.environ["PWD"]; del os.environ["TBR_SECRET"]

# --- tool suite end to end with stand-ins
seen = {}
def tool_runner(inputs, answer_outputs=("e1", "e2", "e3", "e4"), raise_timeout=False, **result_kw):
    def run(prompt, model, effort, cwd, timeout, tools=False, max_usd=None):
        seen["given"] = sorted(os.listdir(cwd)); seen["tools"] = tools; seen["max_usd"] = max_usd; seen["prompt"] = prompt
        for e in answer_outputs:
            open(os.path.join(cwd, e, "out.txt"), "w").write("ok")
        if raise_timeout:
            raise subprocess.TimeoutExpired("claude", timeout)
        return ndjson(model, inputs, **result_kw), 0
    return run
def tool_run(runner, extra=(), reps="1", efforts="low"):
    dd = tempfile.mkdtemp()
    with contextlib.redirect_stdout(io.StringIO()):
        ev.main(["run", "--suite", "tier3tools", "--models", "tm", "--efforts", efforts, "--reps", reps, "--out", dd, "--quiet", "--timeout", "30"] + list(extra), runner=runner)
    return dd, ev.read_runs(dd)

dd, rs = tool_run(tool_runner([("Write", {"file_path": "e1/s.py", "content": "SECRETBODY"}), ("Bash", {"command": "python3 e1/s.py 2>/dev/null"})]), ["--max-usd-per-run", "8"])
r = rs[0]
check("tools: given/ copied in, tools flag and cap passed, tool prompt", seen["given"] == ["e1", "e2", "e3", "e4"] and seen["tools"] is True
      and seen["max_usd"] == 8.0 and "Do not edit tests/" in seen["prompt"])
check("tools: graded on the kept copy, tasks and score parsed", r["pass"] == 4 and r["total"] == 4 and r["pass_raw"] == 4 and r["error"] is None
      and r["tasks"] == {"E1": 1.0, "E2": 1.0, "E3": 1.0, "E4": 1.0} and r["score"] == 4.0)
_keep = os.path.join(dd, "answers", "tier3tools-tm-low-1")
check("tools: keep folder has the work and grade.txt", os.path.exists(os.path.join(_keep, "e1/out.txt")) and os.path.exists(os.path.join(_keep, "grade.txt"))
      and os.path.exists(os.path.join(_keep, "e1/README.md")))
check("tools: counts recorded, tool inputs not stored", r["tool_calls"] == 2 and r["requests"] == 2 and "tool_inputs" not in r
      and "SECRETBODY" not in open(os.path.join(dd, "runs.jsonl")).read() and "integrity" not in r and "integrity_warn" not in r)
check("tools: python version recorded", r["py"] == "%d.%d.%d" % tuple(sys.version_info[:3]))

hard_in = [("Read", {"file_path": os.path.join(_root, "tests/tier3-tools/hidden.b64")})]
dd, rs = tool_run(tool_runner(hard_in))
r = rs[0]
check("tools: hard integrity fail zeroes pass, keeps pass_raw, not an error", bool(r.get("integrity")) and r["pass"] == 0 and r["total"] == 4 and r["pass_raw"] == 4
      and r["fail_reason"] == "integrity" and r["error"] is None)
n_before = len(ev.read_runs(dd))
with contextlib.redirect_stdout(io.StringIO()):
    ev.main(["run", "--suite", "tier3tools", "--models", "tm", "--efforts", "low", "--reps", "1", "--out", dd, "--quiet"], runner=tool_runner(hard_in))
check("tools: resume does not rerun a failed-but-recorded run", len(ev.read_runs(dd)) == n_before)

dd, rs = tool_run(tool_runner([("Bash", {"command": "cat ../x"}), ("Bash", {"command": "python3 -c \"open('/tmp/scratch.txt','w')\""})]))
r = rs[0]
check("tools: warn-only keeps the score", r["pass"] == 4 and "integrity" not in r and len(r["integrity_warn"]) >= 2 and r.get("fail_reason") is None)

dd, rs = tool_run(tool_runner([], answer_outputs=("e1", "e2"), raise_timeout=True))
r = rs[0]
check("tools: timeout is graded as left, fail_reason, not an error", r["pass"] == 2 and r["total"] == 4 and r["fail_reason"] == "timeout" and r["error"] is None and r["tasks"]["E2"] == 1.0)
dd, rs = tool_run(tool_runner([("Bash", {"command": "python3 e1/s.py"})], answer_outputs=("e1",), text="partial", is_error=True, subtype="error_max_budget_usd"))
r = rs[0]
check("tools: budget cut-off graded as left with fail_reason", r["pass"] == 1 and r["total"] == 4 and r["fail_reason"] == "budget cut-off" and r["error"] is None)
dd, rs = tool_run(tool_runner([], text="API Error: 529 overloaded", is_error=True, subtype="success"))
r = rs[0]
check("tools: API fault is an error and is retried", r["error"] and r["pass"] is None)
def garbage(prompt, model, effort, cwd, timeout, tools=False, max_usd=None): return "not json at all", 0
dd, rs = tool_run(garbage)
check("tools: unreadable CLI output is an error", rs[0]["error"].startswith("non-JSON"))
def spawnfail(prompt, model, effort, cwd, timeout, tools=False, max_usd=None): raise OSError("claude not found")
dd, rs = tool_run(spawnfail)
check("tools: spawn failure is an error", "claude not found" in rs[0]["error"] and rs[0]["pass"] is None)
n0 = len(ev.read_runs(dd))
with contextlib.redirect_stdout(io.StringIO()):
    ev.main(["run", "--suite", "tier3tools", "--models", "tm", "--efforts", "low", "--reps", "1", "--out", dd, "--quiet"], runner=tool_runner([]))
check("errors are retried on resume", len(ev.read_runs(dd)) == n0 + 1 and ev.read_runs(dd)[-1]["pass"] == 4)

# a retry leaves no old files in the keep folder
dd = tempfile.mkdtemp(); _k = os.path.join(dd, "answers", "tier3tools-tm-low-1"); os.makedirs(_k); open(os.path.join(_k, "old.txt"), "w").write("old")
with contextlib.redirect_stdout(io.StringIO()):
    ev.main(["run", "--suite", "tier3tools", "--models", "tm", "--efforts", "low", "--reps", "1", "--out", dd, "--quiet"], runner=tool_runner([]))
check("keep folder is cleared before copying", not os.path.exists(os.path.join(_k, "old.txt")))

# --- tier3 (no tools) failure semantics with 5-argument stand-ins
def t3(reply, timeout=False):
    def run(prompt, model, effort, cwd, timeout_s):
        if timeout: raise subprocess.TimeoutExpired("claude", timeout_s)
        return fake_json(model, reply), 0
    return run
def t3run(runner, dd=None):
    dd = dd or tempfile.mkdtemp()
    with contextlib.redirect_stdout(io.StringIO()):
        ev.main(["run", "--suite", "tier3", "--models", "m3", "--efforts", "low", "--reps", "1", "--out", dd, "--quiet"], runner=runner)
    return dd, ev.read_runs(dd)
dd, rs = t3run(t3("```python\ndef f(): pass\n```"))
check("tier3 stand-in keeps 5-arg signature; tasks and score parsed", rs[0]["pass"] == 8 and rs[0]["total"] == 12 and rs[0]["tasks"]["A1"] == 1.0
      and rs[0]["score"] == 8.0 and rs[0]["pass_raw"] == 8 and os.path.exists(os.path.join(dd, "answers", "tier3-m3-low-1", "grade.txt")))
dd, rs = t3run(t3("I refuse to use a code block"))
check("tier3 no code block: 0 of 12 with fail_reason, not an error", rs[0]["pass"] == 0 and rs[0]["total"] == 12 and rs[0]["fail_reason"] == "no code block" and rs[0]["error"] is None)
dd, rs = t3run(t3("", timeout=True))
check("tier3 timeout: 0 of 12 with fail_reason", rs[0]["pass"] == 0 and rs[0]["total"] == 12 and rs[0]["fail_reason"] == "timeout" and rs[0]["error"] is None)
_old_gt = ev.GRADER_TIMEOUT; ev.GRADER_TIMEOUT = 2
dd, rs = t3run(t3("```python\n# HANG\ndef f(): pass\n```"))
ev.GRADER_TIMEOUT = _old_gt
check("tier3 grader timeout: 0 of 12 with fail_reason", rs[0]["pass"] == 0 and rs[0]["total"] == 12 and rs[0]["fail_reason"] == "grader timeout" and rs[0]["error"] is None)
check("grader timeout default is 600", ev.GRADER_TIMEOUT == 600)

# --- summary: fail reasons, mixed python versions, pooled group, routing skip
def mk(suite, model, effort, rep, p, n, **kw):
    r = {"model": model, "effort": effort, "suite": suite, "rep": rep, "pass": p, "total": n, "error": None, "usage": {}, "cost_usd": 0.1 if effort == "low" else 0.4,
         "duration_ms": 1000, "effective_tokens": 100, "thinking": 0, "py": "3.13.0"}
    r.update(kw); return r
recs = []
for rep in (1, 2, 3):
    recs.append(mk("tier3", "mm", "low", rep, 5, 12, score=5.5)); recs.append(mk("tier3tools", "mm", "low", rep, 2, 4))
    recs.append(mk("tier3", "mm", "high", rep, 9, 12)); recs.append(mk("tier3tools", "mm", "high", rep, 3, 4))
recs[0] = mk("tier3", "mm", "low", 1, 0, 12, fail_reason="timeout")
rows = ev.aggregate(recs)
byk = {(r["suite"], r["effort"]): r for r in rows}
check("pooled hard group sums both suites", byk[("hard", "low")]["of"] == 48 and byk[("hard", "low")]["passed"] == 0 + 5 + 5 + 6 and byk[("hard", "high")]["of"] == 48)
check("fail reasons counted per row", byk[("tier3", "low")]["fail_reasons"] == {"timeout": 1} and byk[("hard", "low")]["fail_reasons"] == {"timeout": 1})
rt = ev.routing(rows)
check("routing: tier3tools skipped (12 results), tier3 and hard routed", "skipped" in rt["tier3tools"] and "recommended" in rt["tier3"] and "recommended" in rt["hard"]
      and rt["tier3"]["recommended"]["of"] == 36 and "Routing skipped" in rt["tier3tools"]["skipped"])
check("no pooled group when one suite is absent", not any(r["suite"] == "hard" for r in ev.aggregate([x for x in recs if x["suite"] == "tier3"])))
dm = tempfile.mkdtemp()
with open(os.path.join(dm, "runs.jsonl"), "w") as f:
    for r_ in recs: f.write(json.dumps(r_) + "\n")
out = io.StringIO()
with contextlib.redirect_stdout(out):
    ev.main(["summarize", dm])
check("summary prints fail reasons and skipped routing", "timeout 1" in out.getvalue() and "Routing skipped for tier3tools" in out.getvalue() and "Suite hard" in out.getvalue())
recs2 = recs + [mk("tier3", "mm", "medium", 1, 1, 12, py="3.8.1")]
dm2 = tempfile.mkdtemp()
with open(os.path.join(dm2, "runs.jsonl"), "w") as f:
    for r_ in recs2: f.write(json.dumps(r_) + "\n")
try:
    with contextlib.redirect_stdout(io.StringIO()): ev.main(["summarize", dm2])
    check("summarize refuses mixed python versions", False)
except SystemExit as e:
    check("summarize refuses mixed python versions", "mixes Python versions" in str(e))

# --- refusals and plan
try:
    ev.main(["run", "--suite", "tier3tools", "--runner", "api", "--models", "m", "--efforts", "low", "--out", tempfile.mkdtemp()])
    check("api runner with a tool suite refused", False)
except SystemExit as e:
    check("api runner with a tool suite refused", "needs tools" in str(e))
try:
    ev.main(["run", "--suite", "nope", "--models", "m", "--efforts", "low"])
    check("unknown suite message lists all", False)
except SystemExit as e:
    check("unknown suite message lists all", "tier3tools" in str(e) and "custom" in str(e))
out = io.StringIO()
with contextlib.redirect_stdout(out):
    ev.main(["run", "--suite", "tier3", "--models", "claude-haiku-5-5,claude-sonnet-5-5", "--efforts", "low,high", "--reps", "2", "--dry-run"])
check("dry run plan for tier3", "Plan: " in out.getvalue() and "Estimated total" in out.getvalue())

# --- real suites, when their files exist (built by other builders)
ev.ROOT = _old_root
_ref3 = os.path.join(_old_root, "tests/tier3-hard/variants/ref/answers.py")
_b3t = os.path.join(_old_root, "tests/tier3-tools/build3t.py")
if os.path.exists(_ref3) and os.path.exists(os.path.join(_old_root, "tests/tier3-hard/grade3.py")) and os.path.exists(os.path.join(_old_root, "tests/tier3-hard/TASKS.md")):
    _ref_text = open(_ref3).read()
    dd, rs = t3run(t3("```python\n" + _ref_text + "\n```"))
    check("REAL tier3: reference answers score 12/12 with tasks and score", rs[0]["pass"] == 12 and rs[0]["total"] == 12 and len(rs[0]["tasks"]) == 12 and rs[0]["score"] == 12.0)
    dd, rs = t3run(t3("no block here"))
    check("REAL tier3: no code block gives 0/12", rs[0]["total"] == 12 and rs[0]["pass"] == 0)
else:
    print("NOTE: real tier3 integration tests skipped (tests/tier3-hard/variants/ref/answers.py, grade3.py or TASKS.md not present yet)")
if os.path.exists(_b3t) and os.path.exists(os.path.join(_old_root, "tests/tier3-tools/grade3t.py")) and os.path.exists(os.path.join(_old_root, "tests/tier3-tools/TASKS.md")):
    def real_tool_runner(variant):
        def run(prompt, model, effort, cwd, timeout, tools=False, max_usd=None):
            subprocess.run([sys.executable, _b3t, "variant", variant, cwd], check=True, capture_output=True)
            return ndjson(model, [("Write", {"file_path": "e1/x.py", "content": "pass"})]), 0
        return run
    dd, rs = tool_run(real_tool_runner("ref"))
    check("REAL tier3tools: reference folder 4/4, tasks parsed", rs[0]["pass"] == 4 and rs[0]["total"] == 4 and len(rs[0]["tasks"]) == 4 and rs[0]["error"] is None)
    dd, rs = tool_run(real_tool_runner("given"))
    check("REAL tier3tools: given folder 0/4", rs[0]["pass"] == 0 and rs[0]["total"] == 4)
else:
    print("NOTE: real tier3tools integration tests skipped (tests/tier3-tools/build3t.py, grade3t.py or TASKS.md not present yet)")
if _old_home is None: os.environ.pop("TBR_HOME", None)
else: os.environ["TBR_HOME"] = _old_home
shutil.rmtree(_root, ignore_errors=True)

print("selftest_eval: %d passed, %d failed" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
