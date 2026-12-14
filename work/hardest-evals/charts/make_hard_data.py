#!/usr/bin/env python3
"""Inputs for charts.py from the shared-task run (probes/shared/tokens.csv, MEASURED, rep 1, one call per task).
 - hard_tokens_total.json: model_whatif chart: output tokens summed over the tasks that EVERY setting that ran passed.
 - hard_task_grid.json: custom heatmap: output tokens per task and setting; a blank cell = did not pass or not run."""
import csv, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
rows = list(csv.DictReader(open(os.path.join(HERE, "..", "probes", "shared", "tokens.csv"), encoding="utf-8")))
NAMES = {"haiku": "Haiku 5.5", "sonnet": "Sonnet 5.5", "opus": "Opus 5.5", "fable": "Fable 5.2"}
LABEL = {t: "%s L%s" % (t.split("-")[0].upper(), t.split("-L")[1]) for t in
         ["trace-L6", "count-L3", "slide-L4", "order-L4", "logic-L6", "join-L2", "spec-L5", "induce-L4", "unlock-L3"]}
SHORT = {"haiku": "H", "sonnet": "S", "opus": "O", "fable": "F"}
EFF = {"low": "low", "medium": "med", "high": "high", "max": "max"}
ran = [r for r in rows if r["outcome"] != "not run"]
settings_run = sorted({r["setting"] for r in ran if r["setting"] not in ("fable-high", "fable-max")}, key=lambda s: [x["setting"] for x in rows].index(s))
tasks = list(dict.fromkeys(r["task"] for r in rows))
cell = {(r["task"], r["setting"]): r for r in rows}
shared = [t for t in tasks if all(cell[(t, s)]["passed"] == "1" for s in settings_run)]
items = []
for s in settings_run:
    model, effort = s.split("-")
    items.append({"model": "claude-%s-5-%s" % (model, "2" if model == "fable" else "5"), "effort": effort,
                  "value": sum(int(cell[(t, s)]["output_tokens"]) for t in shared)})
json.dump({"unit": "output tokens for %d tasks" % len(shared), "items": items,
           "title": "Tokens to pass the same %d hard tasks" % len(shared),
           "takeaway": "MEASURED, 1 run per task. The %d tasks that all 6 runnable settings passed (%s). Fable 5.2 is not shown: its calls were refused by the account's usage limit until Dec 17." % (
               len(shared), ", ".join(t.split("-")[0].upper() for t in shared))},
          open(os.path.join(HERE, "hard_tokens_total.json"), "w"), indent=1)
grid = []
# settings outer, tasks inner: charts.py orders rows and columns by first appearance, so this keeps both in order
for s in ["haiku-low", "haiku-max", "sonnet-medium", "sonnet-max", "opus-high", "opus-max", "fable-high", "fable-max"]:
    for t in tasks:
        r = cell[(t, s)]
        if r["outcome"] != "not run" and r["passed"] == "1":
            grid.append({"task": LABEL[t], "setting": "%s %s" % (SHORT[s.split("-")[0]], EFF[s.split("-")[1]]), "tokens": int(r["output_tokens"])})
json.dump({"rows": grid}, open(os.path.join(HERE, "hard_task_grid.json"), "w"), indent=1)
print("shared tasks:", shared, "| settings run:", settings_run, "| grid cells passed:", len(grid))
