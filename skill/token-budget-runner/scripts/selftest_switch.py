#!/usr/bin/env python3
"""Offline tests for `tbr.py switch`. Run: python3 selftest_switch.py"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TBR = os.path.join(HERE, "tbr.py")
TMP = tempfile.mkdtemp(prefix="switch-test-")
ROOT = os.path.join(TMP, "proj")
os.makedirs(ROOT)
ENV = dict(os.environ, TBR_HOME=os.path.join(TMP, "home"), GIT_CONFIG_GLOBAL=os.devnull)
fails = []


def sh(*cmd, inp=None):
    p = subprocess.run(list(cmd), capture_output=True, text=True, cwd=ROOT, env=ENV, input=inp)
    return p.returncode, p.stdout + p.stderr


def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else "  " + str(extra)[:300]))
    if not cond:
        fails.append(name)


sh("git", "init", "-q", "-b", "main")
sh("git", "-c", "user.email=a@b", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "i")
mode = lambda: open(os.path.join(ROOT, "handoff", "MODE")).read().strip()

rc, out = sh(sys.executable, TBR, "switch", "go")
check("no task and session scope: refuses, says how to save for later", rc == 1 and "--scope" in out, out)
rc, out = sh(sys.executable, TBR, "init", "demo", "--mode", "interactive", "--root", ROOT, inp="do it\n")
check("init interactive", rc == 0 and mode() == "interactive", out)

rc, out = sh(sys.executable, TBR, "switch", "go")
check("switch go with no plan: mode written, no questions, says to write the plan", rc == 0 and mode() == "go" and "No plan yet" in out, out)
check("switch records the change in decisions.md",
      "switched from Interactive to Make It Go" in open(os.path.join(ROOT, "handoff", "context", "decisions.md")).read())
check("switch go adds permission rules for session tools",
      "mcp__claude-code-remote__create_session" in open(os.path.join(ROOT, ".claude", "settings.json")).read())
rc, out = sh(sys.executable, TBR, "mode")
check("session scope saves nothing", "ASK" in out or "DEFAULT" not in out, out)

with open(os.path.join(ROOT, "handoff", "PLAN.md"), "w") as f:
    f.write("BUDGET 500k | RESERVE 10% | SPEND SOURCE measured\nSESSION sonnet/medium | NEEDS B\n"
            "# | step | tier | model/effort | est high | done when\n0 | setup | - | - | 2 requests | x\n"
            "1 | collect data | A | haiku/low | 140k | rows match\n"
            "2 | write analysis | B | sonnet/medium | 200k | tests pass\nTOTAL 340k | FITS yes\n")
rc, out = sh(sys.executable, TBR, "switch", "interactive")
check("switch back to interactive keeps the plan", rc == 0 and mode() == "interactive" and "untouched" in out, out)
rc, out = sh(sys.executable, TBR, "switch", "go", "--scope", "project")
sj = json.load(open(os.path.join(ROOT, "handoff", "sessions.json")))
check("switch go with a plan: one brief per remaining step at its model and effort",
      rc == 0 and [(s["step"], s["model"], s["effort"]) for s in sj] == [("1", "haiku", "low"), ("2", "sonnet", "medium")], out)
check("each step reports OPEN_NOW", "Step 1: OPEN_NOW" in out and "Step 2: OPEN_NOW" in out, out)
rc, out = sh(sys.executable, TBR, "mode")
check("project scope saves Make It Go as the default", out.startswith("DEFAULT go"), out)

print("\n%d failed" % len(fails) if fails else "\nswitch: all checks passed")
sys.exit(1 if fails else 0)
