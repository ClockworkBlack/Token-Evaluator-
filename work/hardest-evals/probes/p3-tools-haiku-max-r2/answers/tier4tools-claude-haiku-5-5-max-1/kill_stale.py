#!/usr/bin/env python3
"""Stop the superseded first-version solvers (p4/solve_p4.py and p2/solve_p2.py) started earlier in this run."""
import os
import signal

STALE = ("/p4/solve_p4.py", "/p2/solve_p2.py", "/p1/solve_p1_lll.py")
for pid in os.listdir("/proc"):
    if not pid.isdigit():
        continue
    try:
        with open("/proc/%s/cmdline" % pid, "rb") as f:
            args = f.read().decode(errors="replace").split("\x00")
    except OSError:
        continue
    if any(a.endswith(s) for a in args for s in STALE):
        os.kill(int(pid), signal.SIGTERM)
        print("stopped pid", pid, " ".join(args).strip())
