#!/usr/bin/env python3
"""Log a plan reading every N seconds (one small Haiku request each), so ticks can be timed to within N seconds.

  python3 probe_loop.py [seconds between probes, default 45] [minutes to run, default 90]
"""
import os
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import harness as h  # noqa: E402

every = float(sys.argv[1]) if len(sys.argv) > 1 else 45
until = time.time() + 60 * (float(sys.argv[2]) if len(sys.argv) > 2 else 90)
work = tempfile.mkdtemp(prefix="tbr-probe-")
try:
    while time.time() < until:
        t0 = time.time()
        r = h.run("Reply with exactly: OK", work, "haiku", args=["--tools", ""], note="probe loop", timeout=120)
        print(h.now(), [x.get("windows") for x in r["readings"]][-1:], flush=True)
        time.sleep(max(1.0, every - (time.time() - t0)))
finally:
    shutil.rmtree(work, ignore_errors=True)
