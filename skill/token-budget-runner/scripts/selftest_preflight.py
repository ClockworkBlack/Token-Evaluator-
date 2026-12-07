#!/usr/bin/env python3
"""Offline tests for `handover.py preflight`. Run: python3 selftest_preflight.py"""
import datetime
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HO = os.path.join(HERE, "handover.py")
TMP = tempfile.mkdtemp(prefix="preflight-test-")
HOME = os.path.join(TMP, "home")
os.makedirs(HOME)
ENV = dict(os.environ, TBR_HOME=HOME, CLAUDE_CONFIG_DIR=os.path.join(TMP, "claude"), GIT_CONFIG_GLOBAL=os.devnull)
fails = []


def pre(*args):
    p = subprocess.run([sys.executable, HO, "preflight", "--json"] + list(args), capture_output=True, text=True, cwd=TMP, env=ENV)
    return json.loads(p.stdout) if p.stdout.strip().startswith("{") else {"decision": "ERR", "why": p.stdout + p.stderr}


def reading(five, seven, age_hours=0.1):
    ts = (datetime.datetime.now().astimezone() - datetime.timedelta(hours=age_hours)).isoformat(timespec="milliseconds")
    reset = int((datetime.datetime.now().timestamp()) + 3600)
    with open(os.path.join(HOME, "statusline.jsonl"), "w") as f:
        f.write(json.dumps({"ts": ts, "five_hour_pct": five, "five_hour_resets_at": reset,
                            "seven_day_pct": seven, "seven_day_resets_at": reset + 86400}) + "\n")


def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else "  " + str(extra)[:300]))
    if not cond:
        fails.append(name)


d = pre()
check("no reading: NO_READING, says how to get one", d["decision"] == "NO_READING" and "--probe" in d["why"], d)
reading(20, 30)
d = pre()
check("low usage: OK, shows measured windows", d["decision"] == "OK" and "five_hour 20%" in d["why"], d)
reading(80, 30)
d = pre()
check("75%+ in a window: PLAN_TIGHT", d["decision"] == "PLAN_TIGHT", d)
reading(95, 30)
d = pre()
check("at the stop line: WAIT_FOR_RESET with a reset time, and says a fresh session will not help",
      d["decision"] == "WAIT_FOR_RESET" and d.get("resets_at_local") and "will not help" in d["why"], d)
reading(20, 30, age_hours=9)
d = pre()
check("a reading older than 6 hours is not trusted", d["decision"] == "NO_READING", d)
reading(20, 30)
subprocess.run([sys.executable, os.path.join(HERE, "prefs.py"), "set", "handover.preflight", "off", "--scope", "alltime"], env=ENV, capture_output=True)
d = pre()
check("handover.preflight off: OFF", d["decision"] == "OFF", d)
print("\n%d failed" % len(fails) if fails else "\npreflight: all checks passed")
sys.exit(1 if fails else 0)
