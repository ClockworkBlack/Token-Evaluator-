#!/usr/bin/env python3
"""Offline checks for the session-setup cards: asked at every session load unless saved or turned off."""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PASS = FAIL = 0


def check(name, ok):
    global PASS, FAIL
    PASS += ok
    FAIL += (not ok)
    print(("ok   " if ok else "FAIL ") + name)


def tbr(env, cwd, *args):
    p = subprocess.run([sys.executable, os.path.join(HERE, "tbr.py")] + list(args), cwd=cwd, env=env,
                       capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


home, proj = tempfile.mkdtemp(), tempfile.mkdtemp()
subprocess.run(["git", "init", "-q"], cwd=proj)
env = dict(os.environ, TBR_HOME=home, CLAUDE_CONFIG_DIR=home)
env.pop("TBR_DATA_DIR", None)

rc, o = tbr(env, proj, "setup")
check("fresh: asks all five cards plus keep", rc == 0 and o.startswith("ASK") and all(
    k in o for k in ("How should this session run?", "How much may this task use", "Show numbers as", "calibration", "How much detail", "Keep these answers")))
check("fresh: never picks for the user", "Never answer for the user" in o and "Interactive (Recommended)" in o)
rc, o = tbr(env, proj, "mode")
check("fresh: mode asks, does not decide", o.startswith("ASK") and "every session" in o and "never picks" in o.lower())

# keep mode for this project: that card is no longer asked, the others still are
tbr(env, proj, "setup", "--apply", "--scope", "project", "--mode", "go")
rc, o = tbr(env, proj, "setup")
check("saved mode: mode card skipped", "How should this session run?" not in o and "Show numbers as" in o)
rc, o = tbr(env, proj, "mode")
check("saved mode: used without asking", o.startswith("DEFAULT go") and "stop being asked" in o)

# another project is not affected (project scope)
other = tempfile.mkdtemp(); subprocess.run(["git", "init", "-q"], cwd=other)
rc, o = tbr(env, other, "mode")
check("saved for this project only", o.startswith("ASK"))

# saved answers are not asked again; All Time scope applies everywhere
tbr(env, proj, "setup", "--apply", "--scope", "alltime", "--unit", "tokens", "--budget", "normal", "--calibrate", "on", "--verbosity", "less")
rc, o = tbr(env, other, "setup")
check("All Time answers skipped everywhere", "Show numbers as" not in o and "How much detail" not in o and "How should this session run?" in o)

# back to being asked
tbr(env, proj, "mode", "ask", "--project")
rc, o = tbr(env, proj, "mode")
check("mode ask goes back to asking", o.startswith("ASK"))

# never ask: no cards, interactive, undone by --ask-again
tbr(env, proj, "setup", "--apply", "--never-ask")
rc, o = tbr(env, other, "setup")
check("never ask: no cards", o.startswith("NONE") and "never to be asked" in o)
rc, o = tbr(env, other, "mode")
check("never ask: interactive, said plainly", o.startswith("DEFAULT interactive") and "never to be asked" in o)
tbr(env, proj, "setup", "--ask-again")
rc, o = tbr(env, other, "setup")
check("ask again restores the cards", o.startswith("NONE") or o.startswith("ASK"))
rc, o = tbr(env, other, "mode")
check("ask again restores the mode question", o.startswith("ASK"))

rc, o = tbr(env, other, "setup", "--json")
d = json.loads(o)
check("json lists cards with recommended first", d["ask"] and d["ask"][0]["options"][0]["label"].endswith("(Recommended)"))

# four mode options in order, new-task card, saving project/skip, never-ask fallback
rc, o = tbr(env, other, "setup", "--json")
labels = [x["label"] for x in json.loads(o)["ask"][0]["options"]]
check("mode card: two options in order", labels == ["Interactive (Recommended)", "Make It Go"])
rc, o = tbr(env, other, "setup", "--new-task")
check("new-task: only the mode card and the keep card", o.startswith("ASK") and "How should this session run?" in o
      and "Make It Go" in o and "Interactive Project" not in o and "Keep these answers" in o and "Show numbers as" not in o and "How much detail" not in o)
rc, o = tbr(env, other, "setup", "--new-task", "--json")
d = json.loads(o)
check("new-task json: one card plus keep", len(d["ask"]) == 1 and d["ask"][0]["key"] == "mode" and bool(d["keep"]))
tbr(env, other, "setup", "--apply", "--scope", "project", "--mode", "project")
rc, o = tbr(env, other, "mode")
check("old name project saves as interactive", o.startswith("DEFAULT interactive"))
rc, o = tbr(env, other, "setup", "--new-task")
check("new-task: saved mode means NONE", o.startswith("NONE") and "interactive" in o)
tbr(env, other, "setup", "--apply", "--scope", "project", "--mode", "skip")
rc, o = tbr(env, other, "mode")
check("old name skip saves as Make It Go", o.startswith("DEFAULT go"))
tbr(env, other, "mode", "ask", "--project")
tbr(env, proj, "setup", "--apply", "--never-ask")
rc, o = tbr(env, other, "setup", "--new-task")
check("new-task: never ask prints NONE with the mode", o.startswith("NONE") and "Mode interactive" in o)
rc, o = tbr(env, other, "setup", "--new-task", "--json")
check("new-task json: never ask is valid json", json.loads(o)["mode"] == "interactive")
tbr(env, proj, "setup", "--ask-again")

print("selftest_setup: %d passed, %d failed" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
