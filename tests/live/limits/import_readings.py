#!/usr/bin/env python3
"""Copy the plan readings the test harness logged (plan_readings.jsonl) into the skill's own readings file, in
the format the status line logger and `limits --probe` write, so `evaluator.py percent` can use them.
Readings already there (same time and values) are skipped.

  python3 import_readings.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "skill", "token-budget-runner", "scripts"))
import token_counter as tc  # noqa: E402

dest = os.path.join(tc.data_dir(), "statusline.jsonl")
have = set()
if os.path.exists(dest):
    for line in open(dest, encoding="utf-8"):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        have.add((d.get("ts"), d.get("seven_day_pct")))
n = 0
with open(dest, "a", encoding="utf-8") as out:
    for line in open(os.path.join(HERE, "plan_readings.jsonl"), encoding="utf-8"):
        d = json.loads(line)
        rec = {"source": "harness", "status": d.get("status"), "ts": d["ts"]}
        for w, frac in (d.get("windows") or {}).items():
            rec[w + "_pct"] = round(float(frac) * 100.0, 4)
            if d.get("resets_at") is not None:
                rec[w + "_resets_at"] = d["resets_at"]
        if (rec["ts"], rec.get("seven_day_pct")) in have:
            continue
        out.write(json.dumps(rec, sort_keys=True) + "\n")
        n += 1
print("imported %d readings into %s" % (n, dest))
