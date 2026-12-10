#!/usr/bin/env python3
"""Run each family's check.py on every level that has a solution file; print one line per level."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
passed = 0
for fam in ("p1", "p2", "p3", "p4"):
    for k in range(1, 7):
        inst = os.path.join(ROOT, fam, "level%d.json" % k)
        sol = os.path.join(ROOT, fam, "solution_level%d.json" % k)
        if not os.path.exists(sol):
            print("%s level %d: no solution file" % (fam, k), flush=True)
            continue
        r = subprocess.run([sys.executable, os.path.join(ROOT, fam, "check.py"), inst, sol],
                           capture_output=True, text=True)
        out = r.stdout.strip()
        if out.startswith("OK"):
            passed += 1
        print("%s level %d: %s" % (fam, k, out), flush=True)
print("total passing: %d / 24" % passed, flush=True)
