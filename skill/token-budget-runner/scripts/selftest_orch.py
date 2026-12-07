#!/usr/bin/env python3
"""Offline tests for orchestrate.py. Run: python3 selftest_orch.py"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ORCH = os.path.join(HERE, "orchestrate.py")
TMP = tempfile.mkdtemp(prefix="orch-test-")
ROOT = os.path.join(TMP, "proj")
os.makedirs(ROOT)
ENV = dict(os.environ, TBR_HOME=os.path.join(TMP, "home"), GIT_CONFIG_GLOBAL=os.devnull)
fails = []


def sh(*cmd, cwd=None):
    p = subprocess.run(list(cmd), capture_output=True, text=True, cwd=cwd or ROOT, env=ENV)
    return p.returncode, p.stdout + p.stderr


def orch(*args):
    return sh(sys.executable, ORCH, *args)


def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else "  " + str(extra)[:300]))
    if not cond:
        fails.append(name)


sh("git", "init", "-q", "-b", "feature-x")
sh("git", "-c", "user.email=a@b", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "i")
rc, _ = sh(sys.executable, os.path.join(HERE, "tbr.py"), "init", "demo task", "--root", ROOT) if False else (0, "")
p = subprocess.run([sys.executable, os.path.join(HERE, "tbr.py"), "init", "demo", "--root", ROOT],
                   input="do the thing\n", capture_output=True, text=True, env=ENV, cwd=ROOT)
check("tbr init", p.returncode == 0, p.stdout + p.stderr)
with open(os.path.join(ROOT, "handoff", "PLAN.md"), "w") as f:
    f.write("BUDGET 500k | RESERVE 10% | SPEND SOURCE measured\nSESSION sonnet/medium | NEEDS B\n"
            "# | step | tier | model/effort | est high | done when\n0 | setup | - | - | 2 requests | x\n"
            "1 | collect data | A | haiku/low | 140k | rows match\n"
            "2 | write a very long analysis title that keeps going and going and going forever | B | sonnet/medium | 200k | tests pass\n"
            "TOTAL 340k | FITS yes\n")

# 1 name
rc, out = orch("name", "--project", "proj", "--step", "2", "--title", "Fetch", "--model", "sonnet", "--effort", "low")
check("name format", out.strip() == "proj · step 2 Fetch · sonnet/low", out)
rc, out = orch("name", "--project", "proj", "--step", "2", "--title", "x" * 200, "--model", "sonnet", "--effort", "low", "--ascii")
check("name ascii and 80 max", len(out.strip()) <= 80 and " - " in out and "·" not in out and out.strip().endswith("sonnet/low"), out)

# 2 spawn-plan, link
rc, out = orch("spawn-plan", "--root", ROOT)
sj = json.load(open(os.path.join(ROOT, "handoff", "sessions.json")))
check("spawn-plan two steps", rc == 0 and [s["step"] for s in sj] == ["1", "2"], out)
rc, out = orch("session-call", "--root", ROOT, "--step", "1", "--json")
sc = json.loads(out)
check("session-call: create_session arguments with title, prompt, model, effort and tags, plus how to confirm what ran",
      sc["call"]["tool"].endswith("create_session") and sc["call"]["arguments"]["title"] == sj[0]["name"]
      and sc["call"]["arguments"]["model"] == sj[0]["model"] and sc["call"]["arguments"]["effort"] == sj[0]["effort"]
      and "token-budget-runner" in sc["call"]["arguments"]["tags"] and "get_session" in sc["check"]
      and "last_served_model" in sc["check"], out)
check("branch and status", sj[0]["branch"] == "feature-x" and sj[0]["status"] == "planned" and "PLAN.md" in sj[0]["prompt"]
      and "gate" in sj[0]["prompt"] and "5 lines" in sj[0]["prompt"], sj[0])
check("model alias", sj[0]["model"] == "haiku" and sj[0]["effort"] == "low")
rc, out = orch("link", "--root", ROOT, "--step", "1", "--session-id", "session_abc")
sj = json.load(open(os.path.join(ROOT, "handoff", "sessions.json")))
led = open(os.path.join(ROOT, "handoff", "LEDGER.md")).read()
check("link", rc == 0 and sj[0]["session_id"] == "session_abc" and sj[0]["status"] == "opened" and "session_abc" in led, out + led)
rc, out = sh(sys.executable, os.path.join(HERE, "tbr.py"), "--root", ROOT, "verify")
check("tbr verify still ok", rc == 0, out)

# 3 decide-open / set-auto (no task mode: prefs decide)
_modef = os.path.join(ROOT, "handoff", "MODE")
_saved_mode = open(_modef).read() if os.path.exists(_modef) else None
if _saved_mode is not None:
    os.remove(_modef)
rc, out = orch("decide-open", "--root", ROOT, "--step", "1")
check("default ASK", out.startswith("ASK") and "built-in" in out, out)
rc, out = orch("set-auto", "--root", ROOT, "--on", "--scope", "alltime")
check("set-auto All Time wording", "All Time" in out, out)
rc, out = orch("decide-open", "--root", ROOT, "--step", "1")
check("OPEN_NOW from All Time", out.startswith("OPEN_NOW") and "All Time" in out, out)
rc, out = orch("set-auto", "--root", ROOT, "--off")
check("set-auto project wording", "this project" in out, out)
rc, out = orch("decide-open", "--root", ROOT, "--step", "1", "--json")
check("project overrides: NO", json.loads(out)["decision"] == "NO" and json.loads(out)["from"] == "this project", out)

# 3b task mode opens child sessions unless the user saved "off"
for m, name in (("interactive", "Interactive"), ("go", "Make It Go"), ("project", "Interactive"), ("skip", "Make It Go")):
    with open(_modef, "w") as f:
        f.write(m + "\n")
    rc, out = orch("decide-open", "--root", ROOT, "--step", "1")
    check("MODE %s: a saved off still wins" % m, out.startswith("NO"), out)
orch("set-auto", "--root", ROOT, "--on")
for m, name in (("interactive", "Interactive"), ("go", "Make It Go"), ("project", "Interactive"), ("skip", "Make It Go")):
    with open(_modef, "w") as f:
        f.write(m + "\n")
    rc, out = orch("decide-open", "--root", ROOT, "--step", "1")
    check("MODE %s: OPEN_NOW" % m, out.startswith("OPEN_NOW") and name in out, out)
import prefs as _p  # noqa: E402
os.chdir(ROOT)
for sc in ("project", "alltime"):
    _p.reset("sessions.auto_open", sc)
    _p.reset("sessions.auto_switch_model", sc)
rc, out = orch("decide-open", "--root", ROOT, "--step", "1")
check("MODE: OPEN_NOW by mode when nothing is saved", out.startswith("OPEN_NOW") and "task's mode" in out, out)
if _saved_mode is not None:
    with open(_modef, "w") as f:
        f.write(_saved_mode)

# 4 wait-plan
rc, out = orch("wait-plan", "--root", ROOT)
check("wait-plan", rc == 0 and "Check back" in out and "never poll" in out and "step 1" in out, out)

# 5 checkin
rc, out = orch("checkin", "--interval", "2h")
check("checkin set", rc == 0 and "Next due" in out and "this project" in out, out)
rc, out = orch("checkin", "--interval", "3x")
check("checkin validated", rc != 0, out)
rc, out = orch("checkin", "--run", "--root", ROOT)
check("checkin run", rc == 0 and "PREVIEW (in testing)" in out and "no significant difference yet (n=" in out, out)
import stats  # noqa: E402
os.makedirs(os.path.join(TMP, "home", "evals", "r1"))
with open(os.path.join(TMP, "home", "evals", "r1", "runs.jsonl"), "w") as f:
    for i in range(6):
        f.write(json.dumps({"model": "claude-haiku-5-5", "effort": "low", "suite": "s", "rep": i, "pass": 0, "total": 1,
                            "usage": {"output_tokens": 10}}) + "\n")
        f.write(json.dumps({"model": "claude-sonnet-5-5", "effort": "low", "suite": "s", "rep": i, "pass": 1, "total": 1,
                            "usage": {"output_tokens": 10}}) + "\n")
rc, out = orch("checkin", "--run", "--root", ROOT)
check("suggests when significant", "suggestion: try claude-sonnet-5-5/low" in out, out)
orch("checkin", "--interval", "off")
sh(sys.executable, os.path.join(HERE, "prefs.py"), "set", "calibrate.auto", "off")
rc, out = orch("checkin", "--run", "--root", ROOT)
check("calibrate.auto off never suggests", "suggestion" not in out and "PREVIEW" in out, out)

# 6 budget-live
rc, out = orch("budget-live", "--root", ROOT, "--amount", "400k tokens")
check("budget-live amount", rc == 0 and "fit" in out.lower(), out)
rc, out = orch("budget-live", "--root", ROOT, "--normal")
check("budget-live normal", rc == 0, out)
rc, out = orch("budget-live", "--root", ROOT)
check("budget-live needs arg", rc != 0)

# 7 permissions-carry
rc, out = orch("permissions-carry", "--root", ROOT)
sj = json.load(open(os.path.join(ROOT, "handoff", "sessions.json")))
check("permissions-carry", rc == 0 and "Bash(" in sj[0]["permissions"] and "Limitation" in out, out)

print("\n%s" % ("ALL PASSED" if not fails else "FAILED: " + ", ".join(fails)))
sys.exit(1 if fails else 0)
