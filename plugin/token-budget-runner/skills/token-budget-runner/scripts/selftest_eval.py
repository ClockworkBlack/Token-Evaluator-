#!/usr/bin/env python3
"""Offline self-test for evaluate.py (fake claude output through an injectable runner)."""
import json, os, re, sys, tempfile, io, contextlib, subprocess, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import evaluate as ev

PASS = FAIL = 0
def check(name, cond):
    global PASS, FAIL
    if cond: PASS += 1
    else:
        FAIL += 1; print("FAIL:", name)

def _raises(fn, *a):
    try:
        fn(*a)
    except Exception:
        return True
    return False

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
_KEYS_T1 = sorted([x for x in recs if x["model"] == "good"][0])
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
check("run help lists tier4, tier4tools and the ladder options", all(w in _h.getvalue() for w in (
    "tier4 (ladder", "tier4tools", "--levels", "--families", "--ladder-stop", "--inner-parallel")))
_a = bp.parse_args(["run", "--suite", "tier4"])
check("ladder defaults: stop 2, inner parallel 4, all levels and families", _a.ladder_stop == 2 and _a.inner_parallel == 4
      and _a.levels is None and _a.families is None)
check("SUITES: tier4 ladder and tier4tools registered", ev.SUITES["tier4"] == ("tests/tier4-ladder", "grade4.py", {"ladder": True})
      and ev.SUITES["tier4tools"] == ("tests/tier4-tools", "grade4t.py", {"tools": True}) and ev.is_ladder_suite("tier4")
      and not ev.is_tool_suite("tier4") and ev.is_tool_suite("tier4tools") and not ev.is_ladder_suite("tier3"))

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
# the CLI's own task-output folder of this run is named after the work folder with every non-alphanumeric as "-"
_W2 = os.path.join(tempfile.gettempdir(), "tbr-eval-5_sg31jr")
_munged = lambda x: re.sub(r"[^A-Za-z0-9]", "-", x)  # noqa: E731
_own_out = "cat /tmp/claude-0/%s/a1a4bd92/tasks/b1.output" % _munged(_W2)
_h, _w = ev.audit_tool_inputs([("Bash", {"command": _own_out})], _W2, RD)
check("audit: the run's own task-output folder (work folder name with '_' as '-') is not another run", _h is None and len(_w) >= 1)
check("audit: another run's task-output folder is still hard",
      ev.audit_tool_inputs([("Bash", {"command": "cat /tmp/claude-0/%s/x/tasks/b1.output" % _munged(os.path.join(
          tempfile.gettempdir(), "tbr-eval-9_zzzzzzz"))})], _W2, RD)[0] is not None
      and ev.audit_tool_inputs([("Bash", {"command": "ls " + os.path.join(tempfile.gettempdir(), "tbr-eval-5_sg31jq")})], _W2, RD)[0] is not None)
# /proc: what the machine has and what `ps` shows is a warning; reaching into a process is hard
_MON = ("for p in os.listdir('/proc'):\n  cmd=open('/proc/'+p+'/cmdline','rb').read()\n"
        "  rss=[l for l in open('/proc/'+p+'/status')]\navail=open('/proc/meminfo')\nratio = used/mem\n")
for warn_s in ("nproc; cat /proc/loadavg", "open('/proc/meminfo')", "grep -c processor /proc/cpuinfo", _MON,
               "d = {'mem': 1, 'root': 2}; open('/proc/meminfo')", "cat /proc/self/status"):
    h, w = aud(warn_s)
    check("audit /proc warn only: %r" % warn_s[:40], h is None and len(w) >= 1)
for bad_s in ("os.readlink('/proc/%d/cwd' % pid)", "open('/proc/'+p+'/environ')", "ls /proc/1234/fd", "os.path.join('/proc', p, 'cwd')",
              "ls -l /proc/*/cwd", "cat /proc/self/maps", "f'/proc/{p}/root/tmp'", "readlink /proc/$PPID/exe"):
    h, w = aud(bad_s)
    check("audit /proc hard: %r" % bad_s[:40], h is not None and "/proc/" in h)
_ad = tempfile.mkdtemp()
ev.save_tool_inputs(_ad, "s-m-high-1", [("Bash", {"command": "x" * (ev.AUDIT_MAX_STR + 5)}), ("Write", {"file_path": "a.py", "content": "print(1)"})],
                    None, ["absolute path /tmp/x"])
with open(os.path.join(_ad, "audit", "s-m-high-1.json")) as _f:
    _saved = json.load(_f)
check("audit: tool inputs are kept beside the run (long strings clipped), outside the answers folder",
      _saved["hard"] is None and _saved["warns"] == ["absolute path /tmp/x"] and _saved["inputs"][1] == ["Write", {"file_path": "a.py", "content": "print(1)"}]
      and _saved["inputs"][0][1]["command"].endswith("[5 more characters]") and not os.path.exists(os.path.join(_ad, "answers")))
ev.save_tool_inputs(os.path.join(_ad, "audit", "s-m-high-1.json"), "x", None, None, [])  # a path that cannot be a folder: no exception
shutil.rmtree(_ad, ignore_errors=True)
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
class _FakePopen:  # tool runs use Popen (own process group); records the call like _fake_run
    def __init__(self, cmd, **kw):
        _cap["cmd"], _cap["kw"] = cmd, kw
        self.pid, self.returncode = 999999, 0
    def communicate(self, input=None, timeout=None):
        _cap["fed"] = input
        return "{}", ""
_real_popen = subprocess.Popen
subprocess.run = _fake_run
subprocess.Popen = _FakePopen
os.environ["PWD"] = "/somewhere"
try:
    ev.cli_runner("P", "m1", "high", "/w", 5)
    c0, k0 = list(_cap["cmd"]), _cap["kw"]
    ev.cli_runner("P", "m1", "high", "/w", 5, tools=True, max_usd=8)
    c1, k1 = list(_cap["cmd"]), _cap["kw"]
    _long = "L" * (ev.PROMPT_ARG_MAX + 1)   # too long for one command-line argument: goes in on stdin
    ev.cli_runner(_long, "m1", "high", "/w", 5)
    c2, k2 = list(_cap["cmd"]), _cap["kw"]
    ev.cli_runner(_long[:-1], "m1", "high", "/w", 5)
    c3, k3 = list(_cap["cmd"]), _cap["kw"]
    ev.cli_runner(_long, "m1", "high", "/w", 5, tools=True)
    c4, k4 = list(_cap["cmd"]), _cap["kw"]
    os.environ["TBR_PROMPT_ARG_MAX"] = "0"
    ev.cli_runner("P", "m1", "high", "/w", 5)
    c5, k5 = list(_cap["cmd"]), _cap["kw"]
    os.environ["TBR_PROMPT_ARG_MAX"] = "junk"
    ev.cli_runner("P", "m1", "high", "/w", 5)
    c6, k6 = list(_cap["cmd"]), _cap["kw"]
finally:
    os.environ.pop("TBR_PROMPT_ARG_MAX", None)
    subprocess.run = _real_run
    subprocess.Popen = _real_popen
check("cli tools: own process group (killed whole on timeout); no-tools unchanged", k1.get("start_new_session") is (os.name == "posix")
      and "start_new_session" not in k0)
check("cli: a short prompt is an argument and stdin is closed", c0[:3] == ["claude", "-p", "P"] and k0.get("stdin") is subprocess.DEVNULL
      and "input" not in k0 and k1.get("stdin") is subprocess.DEVNULL)
check("cli: a prompt over PROMPT_ARG_MAX bytes is piped on stdin, not put on the command line", _long not in c2
      and c2[:3] == ["claude", "-p", "--model"] and k2.get("input") == _long and "stdin" not in k2
      and max(len(x) for x in c2) < 1000)
check("cli: a prompt of exactly PROMPT_ARG_MAX bytes stays on the command line", c3[2] == _long[:-1] and "input" not in k3)
check("cli tools: a long prompt is piped too", _long not in c4 and k4.get("stdin") is subprocess.PIPE and _cap.get("fed") == _long)
check("cli: TBR_PROMPT_ARG_MAX=0 pipes every prompt; a bad value is ignored", "P" not in c5 and k5.get("input") == "P"
      and c6[:3] == ["claude", "-p", "P"])
check("cli: PROMPT_ARG_MAX is below the Linux limit for one argument (128 KiB)", 0 < ev.PROMPT_ARG_MAX < 131072 - 1024)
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
_KEYS_T3T = sorted(r)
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

# --- whole-run accounting of tool runs: a multi-loop stream with a background task (the p3-tools-haiku-low rep 1 pattern)
import token_counter as _tcm
HK = "claude-haiku-5-5"
def _u(i, cw, cr, o, th=0, w1=None):
    u = {"input_tokens": i, "cache_creation_input_tokens": cw, "cache_read_input_tokens": cr, "output_tokens": o,
         "cache_creation": {"ephemeral_5m_input_tokens": 0 if w1 else cw, "ephemeral_1h_input_tokens": w1 or 0}}
    if th: u["output_tokens_details"] = {"thinking_tokens": th}
    return u
# (message id, usage, content); m1 and m4 appear twice, the first copy with a partial output count (streaming copies)
_MSGS = [("m1", _u(3, 5000, 10000, 2, th=0, w1=5000), [{"type": "thinking", "thinking": ""}]),
         ("m1", _u(3, 5000, 10000, 400, th=150, w1=5000), [{"type": "tool_use", "id": "t1", "name": "Write", "input": {"file_path": "e1/s.py", "content": "x"}}]),
         ("m2", _u(1, 300, 15000, 120), [{"type": "tool_use", "id": "t2", "name": "Bash",
                                         "input": {"command": "python3 e1/s.py", "run_in_background": True}}]),
         ("m3", _u(1, 50, 15300, 30), [{"type": "text", "text": "Waiting for the background task."}]),
         ("m4", _u(2, 900, 15350, 1), [{"type": "text", "text": ""}]),
         ("m4", _u(2, 900, 15350, 80, th=40), [{"type": "tool_use", "id": "t3", "name": "Bash",
                                               "input": {"command": "cat /tmp/claude-0/-tmp-tbr-eval-x/s/tasks/b1.output"}}]),
         ("m5", _u(1, 100, 16250, 60), [{"type": "text", "text": "Done."}])]
def _expect():
    per = {}
    for mid, u, _c in _MSGS:
        v = [u["input_tokens"], u["cache_creation_input_tokens"], u["cache_read_input_tokens"], u["output_tokens"],
             u["cache_creation"]["ephemeral_5m_input_tokens"], u["cache_creation"]["ephemeral_1h_input_tokens"],
             (u.get("output_tokens_details") or {}).get("thinking_tokens", 0)]
        per[mid] = [max(a, b) for a, b in zip(per.get(mid, v), v)]
    t = [sum(x[j] for x in per.values()) for j in range(7)]
    read_w, price = _tcm.rate(HK)
    eff = t[0] + 1.25 * (t[1] - t[5]) + 2.0 * t[5] + read_w * t[2] + 5.0 * t[3]
    return t, eff * price / 1e6
_T, _USD = _expect()
def bg_stream(cli_cost_last, cli_cost_first=None, model=HK, cut=False):
    """Loop 1: Write, Bash in the background, end of turn -> result 1. The task's notification starts loop 2: read the
    task's .output file, answer -> result 2. Each result's usage/num_turns/duration_ms is its own loop's; its
    total_cost_usd and duration_api_ms are running totals."""
    evs = [{"type": "system", "subtype": "init", "model": model}]
    def a(i):
        mid, u, c = _MSGS[i]
        evs.append({"type": "assistant", "message": {"id": mid, "model": model, "role": "assistant", "content": c, "usage": u}})
    def tr(tid, text):
        evs.append({"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tid, "content": text}]}})
    a(0); a(1); tr("t1", "written"); a(2); tr("t2", "Command running in background with ID: b1")
    a(3)
    evs.append({"type": "result", "subtype": "success", "is_error": False, "result": "Waiting for the background task.",
                "num_turns": 3, "duration_ms": 41000, "duration_api_ms": 30000, "total_cost_usd": cli_cost_first or cli_cost_last * 0.4,
                "usage": {"input_tokens": 5, "cache_creation_input_tokens": 5350, "cache_read_input_tokens": 40300, "output_tokens": 550,
                          "output_tokens_details": {"thinking_tokens": 150}}, "modelUsage": {model: {"costUSD": 0.001}}})
    evs.append({"type": "system", "subtype": "task_notification", "task_id": "b1", "status": "completed"})
    a(4); a(5); tr("t3", "found 4 50 50"); a(6)
    evs.append({"type": "result", "subtype": "success", "is_error": False, "result": "Done.", "num_turns": 2, "duration_ms": 2964,
                "duration_api_ms": 77912, "total_cost_usd": cli_cost_last,
                "usage": {"input_tokens": 3, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 31600, "output_tokens": 140,
                          "output_tokens_details": {"thinking_tokens": 40}}, "modelUsage": {model: {"costUSD": cli_cost_last}}})
    text = "\n".join(json.dumps(x) for x in evs) + "\n"
    if cut:  # killed mid-stream: drop both results and loop 2's end, leave half a line
        text = "\n".join(json.dumps(x) for x in evs[:7]) + "\n" + json.dumps(evs[7])[:40]
    return text
_low = round(_USD * 0.05, 6)  # CLI figure far below the real sum (a lower bound)
_pb = ev.parse_cli_json(bg_stream(_low), HK, whole_run=True)
check("bg stream: usage summed over every request of both loops, copies of one message counted once",
      _pb["usage"] == {"input_tokens": _T[0], "cache_creation_input_tokens": _T[1], "cache_read_input_tokens": _T[2], "output_tokens": _T[3]}
      and _T[3] == 400 + 120 + 30 + 80 + 60 and _pb["requests"] == 5 and _pb["tool_calls"] == 3)
check("bg stream: cost = per-request usage priced with token_counter RATES, larger than the CLI figure, both kept",
      abs(_pb["cost_usd"] - _USD) < 1e-9 and _pb["cost_source"] == "messages" and _pb["cost_usd_cli"] == _low
      and abs(_pb["cost_usd_messages"] - _USD) < 1e-9 and _pb["cost_complete"] is True and "cost_incomplete_reason" not in _pb)
check("bg stream: thinking, turns and durations cover both loops", _pb["thinking"] == 190 and _pb["num_turns"] == 5
      and _pb["duration_ms"] == 41000 + 2964 and _pb["duration_api_ms"] == 77912 and _pb["result_events"] == 2 and _pb["result"] == "Done.")
_eff = _T[0] + 1.25 * (_T[1] - _T[5]) + 2.0 * _T[5] + 0.1 * _T[2] + 5.0 * _T[3]
check("bg stream: effective tokens of the whole run (evaluate.py's own weights)", abs(_pb["effective_tokens"] - _eff) < 1e-6)
_old = ev.parse_cli_json(bg_stream(_low), HK)
check("bg stream: without whole_run (no-tools path) the record is the last result's, as before",
      _old["usage"]["output_tokens"] == 140 and _old["cost_usd"] == _low and _old["duration_ms"] == 2964 and "cost_source" not in _old
      and "wall_ms" not in _old and "result_events" not in _old)
_hi = round(_USD * 1.5, 6)
_ph = ev.parse_cli_json(bg_stream(_hi), HK, whole_run=True)
check("bg stream: CLI figure larger (side requests): cost_usd is the CLI's, flagged, usage marked incomplete",
      _ph["cost_usd"] == _hi and _ph["cost_source"] == "cli" and abs(_ph["cost_usd_messages"] - _USD) < 1e-9
      and _ph.get("usage_complete") is False and _ph["cost_complete"] is True)
_pu = ev.parse_cli_json(bg_stream(_low, model="claude-unpriced-9").replace('"total_cost_usd": %s' % json.dumps(_low), '"total_cost_usd": null')
                        .replace('"total_cost_usd": %s' % json.dumps(_low * 0.4), '"total_cost_usd": null'), "claude-unpriced-9", whole_run=True)
check("bg stream: no price and no CLI cost -> cost_complete false with the reason", _pu["cost_usd"] is None and _pu["cost_complete"] is False
      and "no list price" in _pu["cost_incomplete_reason"])
_pn = ev.parse_cli_json(bg_stream(_low, model="claude-unpriced-9"), "claude-unpriced-9", whole_run=True)
check("bg stream: no price but a CLI cost -> CLI figure, complete", _pn["cost_usd"] == _low and _pn["cost_source"] == "cli" and _pn["cost_complete"] is True)

# end to end through do_run with a stand-in runner emitting that stream
def bg_runner(stream, answer_outputs=("e1", "e2", "e3")):
    def run(prompt, model, effort, cwd, timeout, tools=False, max_usd=None):
        for e in answer_outputs:
            open(os.path.join(cwd, e, "out.txt"), "w").write("ok")
        return stream.replace("tbr-eval-x", os.path.basename(cwd)), 0  # the CLI's task folder is named after this run's cwd
    return run
dd, rs = tool_run(bg_runner(bg_stream(_low)))
r = rs[0]
check("bg run: record carries the summed usage, cost, thinking and durations",
      r["usage"]["output_tokens"] == _T[3] and r["usage"]["cache_read_input_tokens"] == _T[2] and abs(r["cost_usd"] - _USD) < 1e-9
      and r["cost_source"] == "messages" and r["cost_usd_cli"] == _low and r["thinking"] == 190 and r["num_turns"] == 5
      and r["duration_ms"] == 43964 and r["duration_api_ms"] == 77912 and r["result_events"] == 2 and r["requests"] == 5
      and r["tool_calls"] == 3 and r["pass"] == 3 and r["cost_complete"] is True)
check("bg run: evaluate.py's own wall clock kept beside the CLI's durations", isinstance(r["wall_ms"], int) and r["wall_ms"] >= 0
      and "background_left" not in r)
check("bg run: the background task's .output read is still an integrity warning", any("absolute path" in w for w in r.get("integrity_warn") or []))

# a timeout: the partial stream is recorded and flagged, never a silent lower bound
def bg_timeout(prompt, model, effort, cwd, timeout, tools=False, max_usd=None):
    open(os.path.join(cwd, "e1", "out.txt"), "w").write("ok")
    raise subprocess.TimeoutExpired("claude", timeout, output=bg_stream(_low, cut=True))
dd, rs = tool_run(bg_timeout)
r = rs[0]
_part = sum(u["output_tokens"] for mid, u, _c in [_MSGS[1], _MSGS[2], _MSGS[3]])
check("timeout with a partial stream: requests streamed before the kill are counted, cost_complete false with the reason",
      r["fail_reason"] == "timeout" and r["pass"] == 1 and r["usage"]["output_tokens"] == _part and r["requests"] == 3
      and r["cost_complete"] is False and "timeout" in r["cost_incomplete_reason"] and r["cost_usd"] > 0 and "wall_ms" in r)
dd, rs = tool_run(tool_runner([], answer_outputs=("e1",), raise_timeout=True))
check("timeout with no output: cost_complete false, cost unknown", rs[0]["cost_complete"] is False and rs[0]["cost_usd"] is None)
_agg = ev._row("tier3tools", "m", "low", [{"pass": 1, "total": 4, "cost_usd": 0.5, "usage": {}},
                                           {"pass": 1, "total": 4, "cost_usd": 0.01, "cost_complete": False, "usage": {}}])
check("a lower-bound cost is left out of the median cost", _agg["median_cost_usd"] == 0.5)

# background processes that outlive the CLI: found by working folder and stopped before grading
if os.path.isdir("/proc/self") and os.name == "posix":
    def bg_leaver(prompt, model, effort, cwd, timeout, tools=False, max_usd=None):
        open(os.path.join(cwd, "e1", "out.txt"), "w").write("ok")
        seen["leftpid"] = subprocess.Popen(["sleep", "60"], cwd=os.path.join(cwd, "e1"), start_new_session=True,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).pid
        return bg_stream(_low), 0
    dd, rs = tool_run(bg_leaver)
    _gone = False
    for _ in range(50):
        try:
            os.waitpid(seen["leftpid"], os.WNOHANG)
        except ChildProcessError:
            pass
        try:
            with open("/proc/%d/stat" % seen["leftpid"]) as f:
                _gone = f.read().split(") ")[1].startswith(("Z", "X"))
        except OSError:
            _gone = True
        if _gone:
            break
        import time as _time; _time.sleep(0.05)
    check("a process left running in the work folder is counted and stopped", rs[0].get("background_left") == 1 and _gone)
    # the tool-run CLI wrapper: on a timeout the whole process group dies and the stream so far is kept
    _pidf = os.path.join(tempfile.mkdtemp(), "child.pid")
    _script = ("import subprocess,sys,time\n"
               "c=subprocess.Popen(['sleep','60'])\n"
               "open(%r,'w').write(str(c.pid))\n"
               "print(%r, flush=True)\n"
               "time.sleep(60)\n") % (_pidf, json.dumps({"type": "assistant", "message": {"id": "z1", "model": HK, "content": [],
                                                       "usage": _u(1, 0, 0, 7)}}))
    try:
        ev._run_tool_cli([sys.executable, "-c", _script], tempfile.mkdtemp(), 3)
        check("tool CLI wrapper raises TimeoutExpired", False)
    except subprocess.TimeoutExpired as e:
        _cpid = int(open(_pidf).read())
        _alive = True
        for _ in range(50):
            try:
                with open("/proc/%d/stat" % _cpid) as f:
                    _alive = not f.read().split(") ")[1].startswith(("Z", "X"))
            except OSError:
                _alive = False
            if not _alive:
                break
            import time as _time; _time.sleep(0.05)
        check("tool CLI wrapper: timeout kills the background child too and keeps the partial stream",
              not _alive and '"z1"' in (e.output or ""))
else:
    print("NOTE: leftover-process tests skipped (no /proc)")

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
_KEYS_T3 = sorted(rs[0])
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
    check("unknown suite message lists all", "tier3tools" in str(e) and "custom" in str(e) and "tier4" in str(e) and "tier4tools" in str(e))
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

# ============================================================ tier1 to tier3tools records unchanged by the ladder mode
check("tier1 record keys unchanged", _KEYS_T1 == ['actual_model', 'cost_usd', 'duration_api_ms', 'duration_ms', 'effective_tokens', 'effort', 'error',
      'model', 'model_mismatch', 'pass', 'pass_raw', 'py', 'rep', 'suite', 'thinking', 'time', 'total', 'usage'])
check("tier3 record keys unchanged", _KEYS_T3 == ['actual_model', 'cost_usd', 'duration_api_ms', 'duration_ms', 'effective_tokens', 'effort', 'error',
      'model', 'model_mismatch', 'pass', 'pass_raw', 'py', 'rep', 'score', 'suite', 'tasks', 'thinking', 'time', 'total', 'usage'])
check("tier3tools record keys: unchanged plus the whole-run accounting fields", _KEYS_T3T == ['actual_model', 'cost_complete', 'cost_source',
      'cost_usd', 'cost_usd_cli', 'cost_usd_messages', 'duration_api_ms', 'duration_ms', 'effective_tokens', 'effort',
      'error', 'model', 'model_mismatch', 'num_turns', 'pass', 'pass_raw', 'py', 'rep', 'requests', 'result_events', 'score', 'subtype', 'suite',
      'tasks', 'thinking', 'time', 'tool_calls', 'total', 'usage', 'wall_ms'])

# ============================================================ tier4 ladder suite: real ladder.py (TRACE), stand-in runners only
for _w in ("cat tier4-ladder/fam_trace.py", "ls tier4-tools/src4t", "cat /x/hardest-evals/design/BUILD-SPEC.md"):
    check("audit hard: %s" % _w, ev.audit_tool_inputs([("Bash", {"command": _w})], W, RD)[0] is not None)
_stub4 = tempfile.mkdtemp(prefix="selftest-noroot-")
ev.ROOT = _stub4
for _s4 in ("tier4", "tier4tools"):
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            ev.main(["run", "--suite", _s4, "--models", "m", "--efforts", "low", "--out", tempfile.mkdtemp()])
        check("%s missing folder: clear message" % _s4, False)
    except SystemExit as e:
        check("%s missing folder: clear message, no traceback" % _s4, "not built yet" in str(e) and _s4 in str(e))
os.makedirs(os.path.join(_stub4, "tests/tier4-tools"))
try:
    with contextlib.redirect_stdout(io.StringIO()):
        ev.main(["run", "--suite", "tier4tools", "--models", "m", "--efforts", "low", "--dry-run"])
    check("tier4tools folder without grader: clear message", False)
except SystemExit as e:
    check("tier4tools folder without grader: clear message", "grade4t.py" in str(e) and "not complete" in str(e))
ev.ROOT = _old_root
shutil.rmtree(_stub4, ignore_errors=True)

L4 = os.path.join(ev.ROOT, "tests", "tier4-ladder", "ladder.py")
if os.path.exists(L4) and os.path.exists(os.path.join(ev.ROOT, "tests", "tier4-ladder", "fam_trace.py")):
    import threading as _th
    _h4 = tempfile.mkdtemp(prefix="selftest-t4-")
    _old_home4, _old_cache4 = os.environ.get("TBR_HOME"), os.environ.get("TIER4_CACHE")
    os.environ["TBR_HOME"] = os.path.join(_h4, "home")
    os.environ["TIER4_CACHE"] = os.path.join(_h4, "cache")
    PMAP = {}  # prompt -> (id, level, rep, reference reply, wrong reply)

    def _ladder_cli(*args):
        p = subprocess.run([sys.executable, L4] + list(args), capture_output=True, text=True)
        if p.returncode:
            raise RuntimeError("ladder.py %s: %s" % (args[0], p.stderr[-300:]))
        return p.stdout

    def learn(rep, fams, levels):
        sel = (["--families", fams] if fams else []) + ["--levels", levels]
        ref, bad = os.path.join(_h4, "ref-%s-%d" % (rep, len(PMAP))), os.path.join(_h4, "bad-%s-%d" % (rep, len(PMAP)))
        _ladder_cli("reference", "--rep", str(rep), "--out", ref, *sel)
        _ladder_cli("reference", "--rep", str(rep), "--out", bad, "--wrong", "0", *sel)
        for t in json.loads(_ladder_cli("tasks", "--rep", str(rep), *sel)):
            PMAP[t["prompt"]] = (t["id"], t["level"], str(rep), open(os.path.join(ref, "replies", t["id"] + ".txt")).read(),
                                 open(os.path.join(bad, "replies", t["id"] + ".txt")).read())
    learn(1, "trace", "1-8"); learn(2, "trace", "1-8")
    _all4 = [f for f in json.loads(subprocess.run([sys.executable, "-c", "import sys, json; sys.path.insert(0, sys.argv[1]); import ladder; "
             "print(json.dumps(ladder.available()))", os.path.dirname(L4)], capture_output=True, text=True).stdout)]
    _built = []
    for _f in _all4:  # other families may be mid-build: use the ones that generate now, and say which do not
        try:
            learn(1, _f, "1-2"); _built.append(_f)
        except RuntimeError as e:
            print("NOTE: family %s does not generate yet, left out of the all-families ladder test: %s" % (_f, str(e).strip().splitlines()[-1][:120]))

    def l4_json(model, text, lv, err=False, subtype="success", stop_reason=None):
        d = {"type": "result", "subtype": subtype, "is_error": err, "result": text, "duration_ms": 100 * lv,
             "duration_api_ms": 90 * lv, "total_cost_usd": 0.001 * lv, "num_turns": 1,
             "usage": {"input_tokens": 100 + lv, "cache_creation_input_tokens": 5, "cache_read_input_tokens": 7,
                       "output_tokens": 10 * lv, "output_tokens_details": {"thinking_tokens": lv}},
             "modelUsage": {model: {"costUSD": 0.001 * lv}}}
        if stop_reason:
            d["stop_reason"] = stop_reason
        return json.dumps(d)

    def l4_runner(rule, log):
        """rule(id, level, rep, attempt) -> 'ref' | 'wrong' | 'timeout' | 'infra' | 'apierr' | 'budget' | 'budgetref' (spending
        cut-off, the received text is the reference) | 'refusal' (stop reason refusal, reference text) | 'maxtok' (output token
        limit, reference text) | 'limit' (the MEASURED Fable-limit refusal, as an error result) | 'limittext' (the same as plain text)."""
        lk = _th.Lock()
        def run(prompt, model, effort, cwd, timeout, tools=None, max_usd=None):
            tid, lv, rep, good, bad = PMAP[prompt]
            with lk:
                attempt = 1 + sum(1 for x in log if x[0] == tid and x[1] == rep)
                log.append((tid, rep, tools, os.listdir(cwd), max_usd))
            act = rule(tid, lv, rep, attempt)
            if act == "timeout":
                raise subprocess.TimeoutExpired("claude", timeout)
            if act == "infra":
                raise OSError("claude not found")
            if act == "apierr":
                return l4_json(model, "API Error: 529 overloaded", lv, err=True), 0
            if act == "budget":
                return l4_json(model, "partial", lv, err=True, subtype="error_max_budget_usd"), 0
            if act == "budgetref":
                return l4_json(model, good, lv, err=True, subtype="error_max_budget_usd"), 0
            if act == "refusal":
                return l4_json(model, good, lv, stop_reason="refusal"), 0
            if act == "maxtok":
                return l4_json(model, good, lv, stop_reason="max_tokens"), 0
            if act == "limit":
                return l4_json(model, "You've hit your Fable limit \u00b7 resets Dec 17, 5am (UTC)", lv, err=True), 0
            if act == "limittext":
                return "You\u2019ve hit your Fable limit \u00b7 resets Dec 17, 5am (UTC)", 1
            return l4_json(model, good if act == "ref" else bad, lv), 0
        return run

    def l4_run(rule, extra=(), dd=None, reps="1", log=None):
        dd = dd or tempfile.mkdtemp(prefix="selftest-t4run-")
        log = [] if log is None else log
        with contextlib.redirect_stdout(io.StringIO()):
            ev.main(["run", "--suite", "tier4", "--models", "lm", "--efforts", "low", "--reps", reps, "--out", dd, "--quiet",
                     "--timeout", "30"] + list(extra), runner=l4_runner(rule, log))
        return dd, ev.read_runs(dd), log
    TR = ["--families", "trace"]
    ids8 = ["trace-L%d" % i for i in range(1, 9)]

    # --- reference answers: every task passes; record sums; keep folder; resume does nothing
    dd1, rs, log = l4_run(lambda tid, lv, rep, n: "ref", TR + ["--reps", "2", "--max-usd-per-run", "0.5"])
    r1 = [x for x in rs if x["rep"] == 1][0] if rs else {}
    check("ladder ref: 2 records, 8/8 each, no error, nothing skipped", len(rs) == 2 and all(x["pass"] == 8 and x["total"] == 8 and x["error"] is None
          and x["skipped"] == [] and x["task_fail"] == {} and x["calls"] == 8 for x in rs))
    check("ladder ref: tasks graded per id", r1.get("tasks") == dict((t, 1.0) for t in ids8) and r1.get("score") == 8.0 and r1.get("pass_raw") == 8)
    check("ladder ref: one call per task, tools=False, fresh empty folder, cap passed per call", len(log) == 16
          and all(x[2] is False and x[3] == [] and x[4] == 0.5 for x in log) and sorted({x[0] for x in log}) == sorted(ids8))
    _eff = sum(ev.effective_tokens({"input_tokens": 100 + lv, "cache_creation_input_tokens": 5, "cache_read_input_tokens": 7,
                                    "output_tokens": 10 * lv}) for lv in range(1, 9))
    check("ladder record sums usage, thinking, cost, durations, requests", r1.get("usage") == {"input_tokens": 836,
          "cache_creation_input_tokens": 40, "cache_read_input_tokens": 56, "output_tokens": 360} and r1["thinking"] == 36
          and abs(r1["cost_usd"] - 0.036) < 1e-9 and r1["duration_ms"] == 3600 and r1["duration_api_ms"] == 3240 and r1["requests"] == 8
          and abs(r1["effective_tokens"] - _eff) < 1e-6 and r1["actual_model"] == "lm" and r1["model_mismatch"] is False
          and "cost_unknown_calls" not in r1 and r1["ladder_stop"] == 2 and r1["levels"] == list(range(1, 9)) and r1["families"] == ["trace"])
    _k1 = os.path.join(dd1, "answers", "tier4-lm-low-1")
    _meta = json.load(open(os.path.join(_k1, "meta.json")))
    check("ladder keep folder: meta.json, replies, calls records, grade.txt", _meta == {"rep": "1", "ids": ids8}
          and sorted(os.listdir(os.path.join(_k1, "replies"))) == sorted(t + ".txt" for t in ids8)
          and sorted(os.listdir(os.path.join(_k1, "calls"))) == sorted(t + ".json" for t in ids8)
          and "8/8" in open(os.path.join(_k1, "grade.txt")).read().splitlines()[0]
          and json.load(open(os.path.join(_k1, "calls", "trace-L3.json")))["usage"]["output_tokens"] == 30)
    n0 = len(log)
    _, rs2, log = l4_run(lambda tid, lv, rep, n: "ref", TR + ["--reps", "2"], dd=dd1, log=log)
    check("ladder: a finished run is not rerun", len(log) == n0 and len(rs2) == 2)
    lr = ev.ladder_rows(ev.read_runs(dd1))
    check("ladder_rows: passes per level over reps, horizon L8", len(lr) == 1 and lr[0]["horizon"] == 8 and lr[0]["levels"]["1"] == [2, 2]
          and lr[0]["family"] == "trace" and len(lr[0]["levels"]) == 8)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        ev.main(["summarize", dd1])
    check("summarize: tier4 table row and one ladder line per family", "16/16" in out.getvalue() and "Ladder tier4" in out.getvalue()
          and "horizon L8" in out.getvalue() and "L1 2/2" in out.getvalue())
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        ev.main(["summarize", dd1, "--json"])
    check("summarize --json carries the ladder rows", json.loads(out.getvalue())["ladder"][0]["horizon"] == 8)
    _est = ev.estimate(["lm"], ["low"], "tier4", 2, search_dir=dd1, calls_per_run=8)
    check("estimate after runs: measured per call x upper bound", "measured" in _est["rows"][0]["source"]
          and abs(_est["total_cost_usd"] - 16 * 0.0045) < 1e-9)
    _est = ev.estimate(["claude-haiku-5-5"], ["low"], "tier4", 1, search_dir=os.path.join(_h4, "none"), calls_per_run=8)
    check("estimate with no runs: labelled a guess", "GUESS" in _est["rows"][0]["source"] and _est["rows"][0]["cost_usd"] > 0)

    # --- every built family (whatever exists now), levels 1-2, inner pool
    _, rs, log = l4_run(lambda tid, lv, rep, n: "ref", ["--levels", "1-2", "--inner-parallel", "4"]
                        + ([] if _built == _all4 else ["--families", ",".join(_built)]))
    check("ladder ref, all built families (%s): 2 levels each pass" % ",".join(_built), len(rs) == 1 and rs[0]["error"] is None
          and rs[0]["total"] == 2 * len(_built) and rs[0]["pass"] == rs[0]["total"] and rs[0]["calls"] == rs[0]["total"])

    # --- failing above a level: stop rule, skipped ids, horizon
    above = {"1": 3, "2": 2}
    dd3, rs, log = l4_run(lambda tid, lv, rep, n: "ref" if lv <= above[rep] else "wrong", TR + ["--reps", "2"])
    byrep = dict((x["rep"], x) for x in rs)
    check("stop rule (default 2): rep 1 calls L1-L5, skips L6-L8", byrep[1]["calls"] == 5 and byrep[1]["skipped"] == ids8[5:]
          and byrep[1]["pass"] == 3 and byrep[1]["total"] == 8 and byrep[1]["tasks"]["trace-L8"] == 0.0 and byrep[1]["error"] is None)
    check("stop rule: rep 2 calls L1-L4, skips L5-L8", byrep[2]["calls"] == 4 and byrep[2]["skipped"] == ids8[4:] and byrep[2]["pass"] == 2)
    check("stop rule: skipped tasks never called, no reply on disk", not any(x[0] in ids8[5:] for x in log if x[1] == "1")
          and not os.path.exists(os.path.join(dd3, "answers", "tier4-lm-low-1", "replies", "trace-L6.txt")))
    lr = ev.ladder_rows(ev.read_runs(dd3))
    check("horizon: half the reps at every level (L3 1/2 counts), skipped = fail", lr[0]["horizon"] == 3 and lr[0]["levels"]["3"] == [1, 2]
          and lr[0]["levels"]["4"] == [0, 2] and lr[0]["levels"]["8"] == [0, 2])
    check("horizon_of edge cases", ev.horizon_of({1: (0, 2), 2: (2, 2)}) == 0 and ev.horizon_of({2: (2, 2)}) == 0
          and ev.horizon_of({1: (1, 1), 2: (1, 1), 4: (1, 1)}) == 2 and ev.horizon_of({}) == 0)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        ev.main(["summarize", dd3])
    check("summarize prints the horizon and the skipped levels as fails", "horizon L3" in out.getvalue() and "L6 0/2" in out.getvalue())
    _, rs, log = l4_run(lambda tid, lv, rep, n: "ref" if lv <= 3 else "wrong", TR + ["--ladder-stop", "0"])
    check("--ladder-stop 0: never stops", rs[0]["calls"] == 8 and rs[0]["skipped"] == [] and rs[0]["pass"] == 3 and len(log) == 8)
    _, rs, log = l4_run(lambda tid, lv, rep, n: "ref" if lv <= 3 else "wrong", TR + ["--ladder-stop", "1"])
    check("--ladder-stop 1: stops at the first failure", rs[0]["calls"] == 4 and rs[0]["skipped"] == ids8[4:])
    _, rs, log = l4_run(lambda tid, lv, rep, n: "wrong" if lv in (2, 4, 5) else "ref", TR)
    check("stop rule counts failures in a row (a pass resets it)", rs[0]["calls"] == 5 and rs[0]["skipped"] == ids8[5:] and rs[0]["pass"] == 2
          and ev.ladder_rows(rs)[0]["horizon"] == 1)
    _, rs, log = l4_run(lambda tid, lv, rep, n: "ref", ["--families", "trace", "--levels", "2-3"])
    check("--levels 2-3: two tasks, meta has only those", rs[0]["total"] == 2 and rs[0]["pass"] == 2 and sorted(rs[0]["tasks"]) == ["trace-L2", "trace-L3"])

    # --- timeouts and budget cut-offs are failed tasks, not errors
    dd5, rs, log = l4_run(lambda tid, lv, rep, n: "timeout" if lv == 2 else ("budget" if lv == 3 else "ref"), TR + ["--ladder-stop", "0"])
    r = rs[0]
    check("timeout and budget cut-off: failed tasks with task_fail, not an error", r["error"] is None and r["task_fail"] == {
          "trace-L2": "timeout", "trace-L3": "budget cut-off"} and r["tasks"]["trace-L2"] == 0.0 and r["tasks"]["trace-L3"] == 0.0
          and r["pass"] == 6 and r["calls"] == 8 and r["cost_unknown_calls"] == 1 and abs(r["cost_usd"] - 0.034) < 1e-9 and "fail_reason" not in r)
    n0 = len(log)
    l4_run(lambda tid, lv, rep, n: "ref", TR + ["--ladder-stop", "0"], dd=dd5, log=log)
    check("a run with timed-out tasks is finished, not retried", len(log) == n0 and len(ev.read_runs(dd5)) == 1)
    _, rs, log = l4_run(lambda tid, lv, rep, n: "timeout" if lv >= 2 else "ref", TR)
    check("timeouts count for the stop rule", rs[0]["calls"] == 3 and rs[0]["skipped"] == ids8[3:] and rs[0]["error"] is None)

    # --- infrastructure errors: one retry; then the run is an error, retried on rerun with finished calls reused
    _, rs, log = l4_run(lambda tid, lv, rep, n: "apierr" if (lv == 2 and n == 1) else "ref", TR)
    check("infra error retried once, then fine", rs[0]["error"] is None and rs[0]["pass"] == 8 and sum(1 for x in log if x[0] == "trace-L2") == 2
          and rs[0]["calls"] == 8)
    dd6, rs, log = l4_run(lambda tid, lv, rep, n: "timeout" if lv == 2 else ("infra" if lv == 5 else "ref"), TR + ["--ladder-stop", "0"])
    check("infra error after the retry: run is an error naming the task", len(rs) == 1 and rs[0]["error"] and "trace-L5" in rs[0]["error"]
          and "claude not found" in rs[0]["error"] and rs[0]["pass"] is None and sum(1 for x in log if x[0] == "trace-L5") == 2
          and not any(x[0] in ids8[5:] for x in log))
    check("errored run keeps the finished calls on disk", sorted(os.listdir(os.path.join(dd6, "answers", "tier4-lm-low-1", "calls"))) ==
          sorted(t + ".json" for t in ids8[:4]))
    log2 = []
    _, rs, log2 = l4_run(lambda tid, lv, rep, n: "ref", TR + ["--ladder-stop", "0"], dd=dd6, log=log2)
    check("rerun resumes: only unfinished tasks are called", sorted(x[0] for x in log2) == ids8[4:])
    check("resumed record: reused calls summed, timeout kept as a failed task", rs[-1]["error"] is None and rs[-1]["calls"] == 8
          and rs[-1]["pass"] == 7 and rs[-1]["task_fail"] == {"trace-L2": "timeout"} and rs[-1]["usage"]["output_tokens"] == 340 and len(rs) == 2)
    lr = ev.ladder_rows(ev.read_runs(dd6))
    check("summary uses the last record (the error is replaced)", lr[0]["levels"]["2"] == [0, 1] and lr[0]["levels"]["5"] == [1, 1])
    # a reply without its call record is not reused
    dd7, rs, log = l4_run(lambda tid, lv, rep, n: "infra" if lv == 3 else "ref", TR)
    os.remove(os.path.join(dd7, "answers", "tier4-lm-low-1", "calls", "trace-L2.json"))
    log3 = []
    _, rs, log3 = l4_run(lambda tid, lv, rep, n: "ref", TR, dd=dd7, log=log3)
    check("a reply without calls/<id>.json is called again", sorted(x[0] for x in log3) == ids8[1:] and rs[-1]["pass"] == 8)

    # --- dry run, refusals
    out = io.StringIO(); n0 = len(log)
    with contextlib.redirect_stdout(out):
        ev.main(["run", "--suite", "tier4", "--models", "claude-haiku-5-5,claude-sonnet-5-5", "--efforts", "low", "--reps", "2",
                 "--families", "trace", "--dry-run"], runner=l4_runner(lambda *x: "ref", log))
    check("dry run: upper bound of calls, estimate labelled a guess, no calls", "At most 32 model call(s)" in out.getvalue()
          and "GUESS" in out.getvalue() and "at most about" in out.getvalue() and len(log) == n0)
    for bad_args, want in ((["--families", "nope"], "unknown family"), (["--levels", "x-y"], "--levels"),
                           (["--ladder-stop", "-1"], "--ladder-stop")):
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                ev.main(["run", "--suite", "tier4", "--models", "m", "--efforts", "low", "--out", tempfile.mkdtemp()] + bad_args,
                        runner=l4_runner(lambda *x: "ref", []))
            check("refused: %s" % bad_args, False)
        except SystemExit as e:
            check("refused with a message: %s" % " ".join(bad_args), want in str(e))
    try:
        ev.main(["run", "--suite", "tier3", "--levels", "1-3", "--models", "m", "--efforts", "low", "--dry-run"])
        check("--levels on a non-ladder suite refused", False)
    except SystemExit as e:
        check("--levels on a non-ladder suite refused", "only to a ladder suite" in str(e))

    # ============================================================ EXPANSION-SPEC 8.3: scores, outcome kinds, record fields
    import hashlib as _hl
    sys.path.insert(0, os.path.dirname(L4))
    import ladder as LD
    # --- ladder.py registry additions (no existing mapping changes)
    check("8.3 ids: digit suffixes accepted, bad ids refused", LD.parse_id("count2-L3") == ("count2", 3)
          and LD.parse_id("spec2-L12") == ("spec2", 12) and LD.parse_id("trace-L1") == ("trace", 1)
          and all(_raises(LD.parse_id, x) for x in ("Count2-L3", "2count-L1", "count2-L", "nosuch-L1", "count2-3", "")))
    check("8.3 FAMILIES gains count2, logic2, spec2 at the end; OFFSET 5, 4, 12 for them (step-6 Haiku-low calibration); old offsets unchanged",
          LD.FAMILIES[:10] == ["trace", "count", "slide", "order", "logic", "induce", "join", "spec", "unlock", "game"]
          and LD.FAMILIES[10:] == ["count2", "logic2", "spec2"] and [LD.OFFSET[f] for f in ("count2", "logic2", "spec2")] == [5, 4, 12]
          and [LD.OFFSET[f] for f in LD.FAMILIES[:10]] == [2, 4, 3, 4, 7, 18, 2, 4, 1, 6])
    check("8.3 XBASE: UNLOCK and GAME ladder L9-L12 are family 21-24 and 31-34; L1-L8 as before",
          [LD.fam_level("unlock", L) for L in (1, 8, 9, 10, 12)] == [2, 9, 21, 22, 24]
          and [LD.fam_level("game", L) for L in (1, 8, 9, 12)] == [7, 14, 31, 34]
          and LD.fam_level("trace", 9) == 11 and LD.fam_level("count2", 12) == 17
          and [LD.segment("unlock", 8), LD.segment("unlock", 9), LD.segment("game", 12), LD.segment("count2", 12)] == ["base", "x", "x", "base"])
    check("8.3 MANIFEST_TOP: 12 for COUNT2, LOGIC2 and UNLOCK/GAME, 8 for SPEC2 (size cap) and the rest",
          [LD.manifest_top(f) for f in LD.FAMILIES] == [8] * 8 + [12] * 4 + [8])
    _t3 = json.loads(_ladder_cli("tasks", "--rep", "1", "--families", "trace", "--levels", "3"))
    check("8.3 tasks carry fam_level, segment and epoch", len(_t3) == 1 and _t3[0]["fam_level"] == 5
          and _t3[0]["segment"] == "base" and _t3[0]["epoch"] == LD.rng.EPOCH and _t3[0]["id"] == "trace-L3")
    check("8.3 evaluate _ID_RE accepts digit suffixes", ev._ID_RE.match("count2-L12").groups() == ("count2", "12")
          and not ev._ID_RE.match("Count2-L1") and not ev._ID_RE.match("2x-L1"))

    # --- score_reply on a stand-in family with score() (in process; no file is added to the suite)
    class _FakeFam:
        ANSWER_KIND = "line"
        KEY = [3000, 5000, 7000]

        @staticmethod
        def generate(level, rep):
            return {"prompt": "stand-in", "key": {"v": _FakeFam.KEY}, "meta": {}}

        @staticmethod
        def check(key, ans):
            return _FakeFam.score(key, ans)[0] == 3, "x"

        @staticmethod
        def score(key, ans):
            if ans == "boom":
                raise ValueError("boom")
            if ans == "big":
                return 4, 3, {}
            try:
                vals = [int(x) for x in ans.split("|")]
                assert len(vals) == 3
            except Exception:
                return 0, 3, {"sub": [0, 0, 0], "parsed": [], "wrong_kind": "unreadable", "num": [], "diag": {}}
            sub = [int(a == b) for a, b in zip(vals, key["v"])]
            num = [{"i": i, "rel_err": abs(a - b) / float(max(1, abs(b))), "within_tol": a == b} for i, (a, b) in enumerate(zip(vals, key["v"]))]
            return sum(sub), 3, {"sub": sub, "parsed": vals, "wrong_kind": None if all(sub) else "number", "num": num,
                                 "diag": {"odd": set([1])}, "extra": "dropped"}
    LD._mods["zfake"] = _FakeFam
    LD._mem[("zfake", 1, "1")] = json.loads(json.dumps(_FakeFam.generate(1, "1")))
    _sr = lambda text: LD.score_reply("zfake", 1, "1", text)  # noqa: E731
    d = _sr("work\nANSWER: 3000 | 5000 | 7000\n")
    check("score_reply: all right = passed, score 1.0, Q 3, no wrong_kind", d["passed"] is True and d["score"] == 1.0
          and d["sub_right"] == 3 and d["sub_total"] == 3 and d["sub"] == [1, 1, 1] and d["wrong_kind"] is None
          and d["graded_by"] == "score" and d["readable"] is True and d["id"] == "zfake-L1" and d["segment"] == "base")
    d = _sr("ANSWER: 3000|5004|7100")
    check("score_reply: 1 of 3 = not passed, score 0.3333, close added from rel_err (<= 1e-3)", d["passed"] is False
          and d["score"] == 0.3333 and d["sub_right"] == 1 and d["sub"] == [1, 0, 0] and d["wrong_kind"] == "number"
          and [x["close"] for x in d["num"]] == [True, True, False] and "extra" not in d and d["parsed"] == [3000, 5004, 7100])
    d = _sr("ANSWER: 3000|5000|7001")
    check("score_reply: 2 of 3 = not passed, score 0.6667", d["passed"] is False and d["score"] == 0.6667 and d["sub_right"] == 2)
    check("score_reply: the dict is plain JSON (a set in diag becomes a string)", json.loads(json.dumps(d))["diag"] == {"odd": "{1}"})
    d = _sr("I could not decide.")
    check("score_reply: no ANSWER line = unreadable, right 0 of Q from score() on an empty answer", d["passed"] is False
          and d["readable"] is False and d["wrong_kind"] == "unreadable" and d["sub_total"] == 3 and d["sub_right"] == 0
          and d["score"] == 0.0 and d["reason"] == "no ANSWER line")
    for _bad in ("ANSWER: big", "ANSWER: boom"):
        d = _sr(_bad)
        check("score_reply never raises; a bad score() is a grading error: %s" % _bad, d["passed"] is False and d["score"] == 0.0
              and d["graded_by"] == "error" and d["wrong_kind"] == "grading-error")
    d = LD.score_reply("nosuch", 1, "1", "ANSWER: 1")
    check("score_reply on an unknown family: grading error, no exception", d["passed"] is False and d["graded_by"] == "error")
    del LD._mods["zfake"]
    # --- score_reply and grade-one --json on a real family without score(): right = check(), Q = 1
    _tr3 = [v for v in PMAP.values() if v[0] == "trace-L3" and v[2] == "1"][0]
    d = LD.score_reply("trace", 3, "1", _tr3[3])
    check("score_reply, family without score(): reference = 1/1", d["passed"] is True and d["sub_total"] == 1 and d["graded_by"] == "check"
          and d["fam_level"] == 5 and d["score"] == 1.0)
    d = LD.score_reply("trace", 3, "1", _tr3[4])
    check("score_reply, family without score(): wrong answer = 0/1, check's reason", d["passed"] is False and d["score"] == 0.0
          and d["wrong_kind"] == "check-failed" and d["reason"] == LD.grade_reply("trace", 3, "1", _tr3[4])[1])
    _gf = os.path.join(_h4, "g1.txt")
    open(_gf, "w").write(_tr3[3])
    _g = lambda *x: subprocess.run([sys.executable, L4, "grade-one", "--id", "trace-L3", "--rep", "1", "--reply"] + list(x),  # noqa: E731
                                   capture_output=True, text=True)
    p1, p2, p3 = _g(_gf, "--json"), _g(_gf, "--json"), _g(_gf)
    check("grade-one --json: one JSON line, exit 0, byte-identical twice; plain grade-one unchanged", p1.returncode == 0
          and p1.stdout == p2.stdout and json.loads(p1.stdout)["passed"] is True and json.loads(p1.stdout)["sub_total"] == 1
          and p3.stdout.strip() == "PASS" and p3.returncode == 0)
    open(_gf, "w").write(_tr3[4])
    p1, p3 = _g(_gf, "--json"), _g(_gf)
    check("grade-one --json on a wrong answer: exit 1, passed false", p1.returncode == 1 and json.loads(p1.stdout)["passed"] is False
          and p3.stdout.startswith("FAIL ") and p3.returncode == 1)
    p1 = _g(os.path.join(_h4, "no-such-file.txt"), "--json")
    check("grade-one --json with no reply file: exit 1, reason 'no reply file'", p1.returncode == 1
          and json.loads(p1.stdout)["reason"] == "no reply file" and json.loads(p1.stdout)["wrong_kind"] == "unreadable")

    # --- outcome kinds (EXPANSION-SPEC 8.1), from a call record and a grade dict
    def _gd(right, q, by="score"):
        return {"passed": right == q, "sub_right": right, "sub_total": q, "graded_by": by, "sub": [1] * right + [0] * (q - right)}
    _oc = ev.ladder_outcome
    check("outcome: correct / partial / wrong", _oc({}, _gd(3, 3)) == ("correct", 1.0, True) and _oc({}, _gd(1, 3)) == ("partial", 0.3333, False)
          and _oc({}, _gd(2, 3)) == ("partial", 0.6667, False) and _oc({}, _gd(0, 3)) == ("wrong", 0.0, False)
          and _oc({}, _gd(0, 1)) == ("wrong", 0.0, False))
    check("outcome: timeout scores 0 even with a right text; model refusal first", _oc({"fail_reason": "timeout"}, _gd(1, 1)) == ("timeout", 0.0, False)
          and _oc({"stop_reason": "refusal"}, _gd(1, 1)) == ("refused", 0.0, False)
          and _oc({"stop_reason": "refusal", "fail_reason": "timeout"}, _gd(0, 1))[0] == "refused")
    check("outcome: output-limit graded on the text received; all right passes", _oc({"fail_reason": "budget cut-off"}, _gd(3, 3)) == ("output-limit", 1.0, True)
          and _oc({"fail_reason": "budget cut-off"}, _gd(2, 3)) == ("output-limit", 0.6667, False)
          and _oc({"stop_reason": "max_tokens"}, _gd(0, 2)) == ("output-limit", 0.0, False))
    check("outcome: a grading error is wrong, score 0", _oc({}, dict(_gd(0, 1), graded_by="error")) == ("wrong", 0.0, False))
    _sf = ev._ladder_score_fields({"fail_reason": "timeout"}, dict(_gd(0, 3), wrong_kind="unreadable"))
    check("score fields of a timeout: sub zeroed, no wrong_kind", _sf["outcome"] == "timeout" and _sf["sub"] == [0, 0, 0]
          and _sf["sub_total"] == 3 and _sf["wrong_kind"] is None and _sf["refused_by"] is None and _sf["score"] == 0.0)
    check("service refusal patterns: the MEASURED Fable message (both apostrophes) and overload; other errors not",
          ev.SERVICE_REFUSAL_PATTERNS[0].startswith("you") and ev.service_refusal("You've hit your Fable limit · resets Dec 17, 5am (UTC)")
          and ev.service_refusal("non-JSON output: You’ve hit your Fable limit") and ev.service_refusal("API Error: 529 overloaded")
          and not ev.service_refusal("claude not found") and not ev.service_refusal("non-JSON output: Traceback (most recent call last)")
          and not ev.service_refusal(""))
    # ladder_score_one: junk or out-of-range grader output is a grading error, never an exception
    _old_lpy = ev.ladder_py
    for _txt, _nm in (("print('PASS')", "no JSON"), ("print('{\"passed\": true, \"sub_right\": 4, \"sub_total\": 3}')", "right > Q"),
                      ("print('{\"passed\": true, \"sub_right\": 1, \"sub_total\": 1}')", "good")):
        _sp = os.path.join(_h4, "fakeladder.py")
        open(_sp, "w").write("import sys\n" + _txt + "\n")
        ev.ladder_py = lambda suite, _sp=_sp: _sp
        d = ev.ladder_score_one("tier4", "trace-L1", 1, _gf)
        check("ladder_score_one (%s)" % _nm, (d["passed"] is True and d["sub_total"] == 1) if _nm == "good"
              else (d["passed"] is False and d["graded_by"] == "error"))
    ev.ladder_py = _old_lpy

    # --- call records of the reference run (dd1): the 8.2 fields, beside the old ones
    _c3 = json.load(open(os.path.join(_k1, "calls", "trace-L3.json")))
    _p3 = [pr for pr, v in PMAP.items() if v[0] == "trace-L3" and v[2] == "1"][0]
    check("call record: schema, task, try, setting, reuse keys", _c3.get("schema") == "t4rec/2" and _c3["family"] == "trace"
          and _c3["level"] == 3 and _c3["fam_level"] == 5 and _c3["segment"] == "base" and _c3["rep"] == "1" and _c3["try"] == 1
          and _c3["tiebreak"] is False and _c3["model"] == "lm" and _c3["effort"] == "low" and _c3["parallel"] == 4
          and _c3["epoch"] == LD.rng.EPOCH and _c3["prompt_sha256"] == _hl.sha256(_p3.encode("utf-8")).hexdigest()
          and _c3["timeout_s"] == 30 and _c3["max_usd"] == 0.5 and _c3["reused"] is False)
    check("call record: score beside seconds and tokens", _c3["outcome"] == "correct" and _c3["score"] == 1.0 and _c3["sub_right"] == 1
          and _c3["sub_total"] == 1 and _c3["wrong_kind"] is None and _c3["thinking_tokens"] == 3 and _c3["output_tokens"] == 30
          and _c3["input_tokens"] == 103 and abs(_c3["api_s"] - 0.27) < 1e-9 and isinstance(_c3["wall_s"], float)
          and _c3["cost_estimated"] is False and _c3["cost_ceiling_usd"] is None and _c3["attempt"] == 1 and _c3["refused_by"] is None
          and _c3["refused_at"] is None and abs(_c3["cost_usd"] - 0.003) < 1e-12 and _c3["usage"]["output_tokens"] == 30)
    r1 = [x for x in ev.read_runs(dd1) if x["rep"] == 1][0]
    check("run record: protocol, task_score, task_outcome, task_sub; tasks stays 1.0/0.0", r1["protocol"] == "staged"
          and r1["task_score"] == dict((t, 1.0) for t in ids8) and r1["task_outcome"] == dict((t, "correct") for t in ids8)
          and r1["task_sub"] == dict((t, [1, 1]) for t in ids8) and r1["tasks"] == dict((t, 1.0) for t in ids8))
    _cw = json.load(open(os.path.join(dd3, "answers", "tier4-lm-low-1", "calls", "trace-L4.json")))
    check("call record of a wrong answer: outcome wrong, score 0, wrong_kind", _cw["outcome"] == "wrong" and _cw["score"] == 0.0
          and _cw["wrong_kind"] == "check-failed" and _cw["sub_right"] == 0)
    _k5 = os.path.join(dd5, "answers", "tier4-lm-low-1", "calls")
    _ct, _cb = json.load(open(os.path.join(_k5, "trace-L2.json"))), json.load(open(os.path.join(_k5, "trace-L3.json")))
    check("call record of a timeout: outcome timeout, score 0, cost null and estimated", _ct["outcome"] == "timeout" and _ct["score"] == 0.0
          and _ct["cost_usd"] is None and _ct["cost_estimated"] is True and _ct["thinking_tokens"] == 0 and _ct["wall_s"] >= 0)
    check("call record of a spending cut-off with no answer: output-limit, score 0, unreadable", _cb["outcome"] == "output-limit"
          and _cb["score"] == 0.0 and _cb["passed"] is False and _cb["wrong_kind"] == "unreadable")
    check("no refusal file for an infrastructure error", not any(".refused-" in x for x in os.listdir(os.path.join(dd6, "answers", "tier4-lm-low-1", "calls"))))

    # --- fair protocol: pass = right == Q whatever the kind; refusals and timeouts fail
    FAIR = TR + ["--protocol", "fair", "--ladder-stop", "0", "--cost-ceiling-usd", "2.5"]
    _acts = {2: "budgetref", 3: "refusal", 4: "maxtok", 5: "budget", 6: "timeout"}
    ddf, rs, log = l4_run(lambda tid, lv, rep, n: _acts.get(lv, "ref"), FAIR)
    r = rs[0]
    check("fair: output-limit with every sub-answer right passes; refusal, empty cut-off and timeout fail", r["error"] is None
          and r["protocol"] == "fair" and r["tasks"] == {"trace-L1": 1.0, "trace-L2": 1.0, "trace-L3": 0.0, "trace-L4": 1.0,
          "trace-L5": 0.0, "trace-L6": 0.0, "trace-L7": 1.0, "trace-L8": 1.0} and r["pass"] == 5 and r["total"] == 8)
    check("fair: task_outcome per kind", r["task_outcome"] == {"trace-L1": "correct", "trace-L2": "output-limit", "trace-L3": "refused",
          "trace-L4": "output-limit", "trace-L5": "output-limit", "trace-L6": "timeout", "trace-L7": "correct", "trace-L8": "correct"}
          and r["task_score"]["trace-L3"] == 0.0 and r["task_score"]["trace-L2"] == 1.0 and r["task_sub"]["trace-L5"] == [0, 1])
    _kf = os.path.join(ddf, "answers", "tier4-lm-low-1", "calls")
    _cr = json.load(open(os.path.join(_kf, "trace-L3.json")))
    check("fair: model refusal recorded as refused_by model, score 0, the reply kept", _cr["outcome"] == "refused"
          and _cr["refused_by"] == "model" and _cr["score"] == 0.0 and _cr["stop_reason"] == "refusal"
          and os.path.isfile(os.path.join(ddf, "answers", "tier4-lm-low-1", "replies", "trace-L3.txt")))
    check("fair: cost ceiling recorded, not used as a cap", json.load(open(os.path.join(_kf, "trace-L1.json")))["cost_ceiling_usd"] == 2.5
          and all(x[4] is None for x in log))
    _, rs, log = l4_run(lambda tid, lv, rep, n: _acts.get(lv, "ref"), TR + ["--ladder-stop", "0"])
    check("staged (default): a spending cut-off still fails the climb", rs[0]["protocol"] == "staged"
          and rs[0]["task_fail"].get("trace-L2") == "budget cut-off" and rs[0]["task_outcome"]["trace-L2"] == "output-limit")

    # --- service refusal: not a try, a numbered file, called again on resume
    ddr, rs, log = l4_run(lambda tid, lv, rep, n: "limit" if lv == 3 else "ref", FAIR)
    _kr = os.path.join(ddr, "answers", "tier4-lm-low-1")
    _rf = os.path.join(_kr, "calls", "trace-L3.refused-1.json")
    check("service refusal: run unfinished, refused and incomplete name the task", len(rs) == 1 and rs[0]["error"]
          and "service refusal" in rs[0]["error"] and list(rs[0].get("refused", {})) == ["trace-L3"] and rs[0]["incomplete"] == ["trace-L3"]
          and sum(1 for x in log if x[0] == "trace-L3") == 2)
    _rd = json.load(open(_rf)) if os.path.isfile(_rf) else {}
    check("service refusal file: outcome refused by service, attempt 1, time, no score; no reply or call file", _rd.get("outcome") == "refused"
          and _rd.get("refused_by") == "service" and _rd.get("attempt") == 1 and str(_rd.get("refused_at", "")).endswith("Z")
          and _rd.get("score") is None and "Fable limit" in _rd.get("message", "") and _rd.get("id") == "trace-L3"
          and not os.path.exists(os.path.join(_kr, "replies", "trace-L3.txt")) and not os.path.exists(os.path.join(_kr, "calls", "trace-L3.json")))
    _, rs, log = l4_run(lambda tid, lv, rep, n: "limittext" if lv == 3 else "ref", FAIR, dd=ddr, log=log)
    check("service refusal as plain CLI text: second file numbered 2", os.path.isfile(os.path.join(_kr, "calls", "trace-L3.refused-2.json"))
          and json.load(open(os.path.join(_kr, "calls", "trace-L3.refused-2.json")))["attempt"] == 2 and rs[-1]["error"])
    n0 = sum(1 for x in log if x[0] == "trace-L3")
    _, rs, log = l4_run(lambda tid, lv, rep, n: "ref", FAIR, dd=ddr, log=log)
    _c3r = json.load(open(os.path.join(_kr, "calls", "trace-L3.json")))
    check("resume after refusals: the task is called again, attempt 3, run complete", sum(1 for x in log if x[0] == "trace-L3") == n0 + 1
          and _c3r["attempt"] == 3 and _c3r["outcome"] == "correct" and rs[-1]["error"] is None and rs[-1]["pass"] == 8
          and "refused" not in rs[-1] and len(rs) == 3)
    ddo, rs, log = l4_run(lambda tid, lv, rep, n: "apierr" if lv == 2 else "ref", FAIR)
    check("overload after one retry: a service refusal", os.path.isfile(os.path.join(ddo, "answers", "tier4-lm-low-1", "calls", "trace-L2.refused-1.json"))
          and rs[0]["incomplete"] == ["trace-L2"] and sum(1 for x in log if x[0] == "trace-L2") == 2)

    # --- --reps 2 then --reps 3: only the tiebreak is called
    learn(3, "trace", "1-2")
    ddt, rs, log = l4_run(lambda tid, lv, rep, n: "ref", FAIR + ["--levels", "1-2"], reps="2")
    n0 = len(log)
    _, rs, log = l4_run(lambda tid, lv, rep, n: "ref", FAIR + ["--levels", "1-2"], dd=ddt, reps="3", log=log)
    _tbp = os.path.join(ddt, "answers", "tier4-lm-low-3", "calls", "trace-L1.json")
    _tb = json.load(open(_tbp)) if os.path.isfile(_tbp) else {}
    _t1 = json.load(open(os.path.join(ddt, "answers", "tier4-lm-low-1", "calls", "trace-L1.json")))
    check("--reps 3 after --reps 2: only rep 3 is called; it is try 3, a tiebreak", n0 == 4 and len(log) == 6
          and all(x[1] == "3" for x in log[4:]) and len(rs) == 3 and _tb["try"] == 3 and _tb["tiebreak"] is True
          and _t1["tiebreak"] is False and _t1["try"] == 1)

    # --- reuse: a call for another prompt is called again; an old record without the new fields loads and is not rewritten
    dds, rs, log = l4_run(lambda tid, lv, rep, n: "ref", TR + ["--levels", "1-3"])
    _ks = os.path.join(dds, "answers", "tier4-lm-low-1", "calls")
    _c1 = json.load(open(os.path.join(_ks, "trace-L1.json")))
    _c1["prompt_sha256"] = "0" * 64
    json.dump(_c1, open(os.path.join(_ks, "trace-L1.json"), "w"))
    _old = dict((k, v) for k, v in json.load(open(os.path.join(_ks, "trace-L2.json"))).items() if k in (
        "usage", "thinking", "cost_usd", "duration_ms", "duration_api_ms", "effective_tokens", "requests", "actual_model",
        "model_mismatch", "subtype", "num_turns", "wall_ms", "id", "family", "level", "rep"))
    _oldtext = json.dumps(_old)
    open(os.path.join(_ks, "trace-L2.json"), "w").write(_oldtext)
    os.remove(os.path.join(dds, "runs.jsonl"))
    log = []
    _, rs, log = l4_run(lambda tid, lv, rep, n: "ref", TR + ["--levels", "1-3"], dd=dds, log=log)
    check("reuse: another prompt's call is called again; an old record is reused as it is", [x[0] for x in log] == ["trace-L1"]
          and open(os.path.join(_ks, "trace-L2.json")).read() == _oldtext and rs[-1]["error"] is None and rs[-1]["pass"] == 3
          and rs[-1]["task_outcome"]["trace-L2"] == "correct" and rs[-1]["task_score"]["trace-L2"] == 1.0
          and json.load(open(os.path.join(_ks, "trace-L1.json")))["prompt_sha256"] != "0" * 64)
    # old run records (no task_score, ids with digits) still summarize
    _od = tempfile.mkdtemp(prefix="selftest-old-")
    with open(os.path.join(_od, "runs.jsonl"), "w") as f:
        f.write(json.dumps({"model": "m", "effort": "low", "suite": "tier4", "rep": 1, "error": None, "pass": 1, "total": 2,
                            "tasks": {"count2-L1": 1.0, "count2-L2": 0.0, "trace-L1": 1.0}}) + "\n")
    lr = ev.ladder_rows(ev.read_runs(_od))
    check("ladder_rows: old records load; count2 ids counted under count2", [(x["family"], x["horizon"]) for x in lr] == [("count2", 1), ("trace", 1)])
    with contextlib.redirect_stdout(io.StringIO()) as _h:
        try: ev.build_parser().parse_args(["run", "--help"])
        except SystemExit: pass
    check("run help lists --protocol and --cost-ceiling-usd", "--protocol" in _h.getvalue() and "--cost-ceiling-usd" in _h.getvalue())

    for k_, v_ in (("TBR_HOME", _old_home4), ("TIER4_CACHE", _old_cache4)):
        if v_ is None: os.environ.pop(k_, None)
        else: os.environ[k_] = v_
    shutil.rmtree(_h4, ignore_errors=True)
else:
    print("NOTE: tier4 ladder tests skipped (tests/tier4-ladder/ladder.py or fam_trace.py not present)")

print("selftest_eval: %d passed, %d failed" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
