#!/usr/bin/env python3
"""Tokens each model and effort needs to complete the SAME 11 tasks (MEASURED, tests/eval-mass: tier1 = 6 tasks in one
call, tier2 = 5 tasks in one call, every model x effort, 1 rep). Writes the two JSON inputs for charts.py.
"fully complete and pass" = every task of both suites passed (pass == total in tier1 and in tier2).
Tokens = output tokens of the call, thinking included (the prompt is the same for every setting)."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
MODELS = ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-2"]
EFFORTS = ["low", "medium", "high", "xhigh", "max"]
rows = {}
for suite in ("tier1", "tier2"):
    with open(os.path.join(ROOT, "tests", "eval-mass", suite, "runs.jsonl"), encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                rows[(suite, r["model"], r["effort"])] = r
cells, full = [], []
for m in MODELS:
    for e in EFFORTS:
        a, b = rows[("tier1", m, e)], rows[("tier2", m, e)]
        passed, total = a["pass"] + b["pass"], a["total"] + b["total"]
        out = a["usage"]["output_tokens"] + b["usage"]["output_tokens"]
        usd = a["cost_usd"] + b["cost_usd"]
        cells.append({"model": m, "effort": e, "pass_rate": passed / total, "cost": round(out / total), "n": total})
        if passed == total:
            full.append({"model": m, "effort": e, "value": out})
        print("%-18s %-7s passed %2d/%d  output tokens %6d  (%5d per task)  $%.3f" % (m, e, passed, total, out, out / total, usd))
n_full = len(full)
cheap = min(full, key=lambda x: x["value"]); dear = max(full, key=lambda x: x["value"])
name = lambda x: "%s %s" % (x["model"].replace("claude-", "").replace("-", " ", 1).replace("-", "."), x["effort"])
unit = "output tokens for all 11 tasks"
with open(os.path.join(HERE, "tokens_full_pass.json"), "w") as f:
    json.dump({"unit": unit, "items": full, "title": "Tokens to fully pass the same 11 tasks",
               "takeaway": "MEASURED, 1 run per setting: %d of 20 settings passed all 11 tasks. Fewest output tokens: %s at %s; most: %s at %s." % (
                   n_full, name(cheap), format(cheap["value"], ","), name(dear), format(dear["value"], ","))}, f, indent=1)
with open(os.path.join(HERE, "tokens_pass_grid.json"), "w") as f:
    json.dump({"unit": "output tokens per task", "cells": cells, "title": "Pass rate and tokens per task, same 11 tasks",
               "takeaway": "MEASURED, 1 run per setting. Darker = more of the 11 tasks passed; the number is output tokens per task, thinking included."}, f, indent=1)
