#!/usr/bin/env python3
"""Offline self-test for evaluate.py (fake claude output through an injectable runner)."""
import json, os, sys, tempfile, io, contextlib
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
rt = ev.routing(rows)["tier1"]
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
print("selftest_eval: %d passed, %d failed" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
