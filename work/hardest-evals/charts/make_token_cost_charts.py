#!/usr/bin/env python3
"""Average token cost: four single charts drawn with the token-budget-runner skill's charts.py.
Writes ultra-usage/token-cost.html.

Average token cost = total cost / total raw tokens (input + cache writes + cache reads + output), in $ per 1M tokens,
pooled over the runs in each group (so a run that reads more weighs more). Data: data/baseline-10x-2026-12-runs.jsonl
(single-task ladder: Haiku 5.5, Sonnet 5.5, Opus 5.5, Fable 5.2; ten tasks; five efforts; 3 runs each; 600 runs, MEASURED)."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "skill", "token-budget-runner", "scripts"))
import charts  # noqa: E402

OUT = os.path.join(HERE, "ultra-usage")
NAME = {"haiku": "Haiku 5.5", "sonnet": "Sonnet 5.5", "opus": "Opus 5.5", "fable": "Fable 5.2"}
MODELS = list(NAME)
EFFS = ["low", "medium", "high", "xhigh", "max"]
TASKS = {1: "sum", 2: "sort-words", 3: "explain", 4: "definition", 5: "bugfix", 6: "csv-merge", 7: "ledger", 8: "longest-regex", 9: "inventory", 10: "sql-engine"}
runs = [json.loads(l) for l in open(os.path.join(HERE, "data", "baseline-10x-2026-12-runs.jsonl")) if l.strip()]
LEGEND = "Tasks: " + ", ".join("L%d %s" % (k, v) for k, v in TASKS.items()) + "."


def pt(m=None, e=None, L=None):
    rs = [r for r in runs if (m is None or r["model_asked"] == m) and (e is None or r["effort_asked"] == e) and (L is None or r["level"] == L)]
    return (sum(r["usd"] for r in rs) / sum(r["tokens"] for r in rs) * 1e6, len(rs), sum(not r["passed"] for r in rs)) if rs else (None, 0, 0)


def ptxt(v):
    return ("%.2g" % v) if v < 1 else ("%.3g" % v)


def lines(cid, title, data, xs, take, note):
    data.sort(key=lambda d: xs.index(d["x"]))
    prim, _, _ = charts.build_custom({"kind": "multi_line", "unit": "$ per 1M tokens (read and written)", "log": True, "x": "x", "y": "y",
                                      "series": "series", "slot": "slot", "flag": "flag", "tip": "tip"}, {"rows": data})
    return charts.card(cid, title, prim, take, title, take, "MEASURED", note)


NOTE = ("MEASURED, 600 runs (2026-12-10/11). Average token cost = total cost / every token read and written, pooled over the runs. "
        "Red square = at least one failed run in that group (failed runs are included in the average).")

# 1. per model, per task
d1 = []
for i, m in enumerate(MODELS):
    for L in TASKS:
        v, n, f = pt(m, None, L)
        d1.append({"x": "L%d" % L, "y": round(v, 4), "series": NAME[m], "slot": i, "flag": f > 0,
                   "tip": "%s on L%d %s: $%s per 1M tokens (%d runs, %d failed)" % (NAME[m], L, TASKS[L], ptxt(v), n, f)})
c1 = lines("custom:tc-model-task", "Average token cost per model, per task", d1, ["L%d" % L for L in TASKS],
           "One line per model across the ten tasks (all five efforts together). The task moves the cost per token as much as the model does: "
           "it is highest where the model writes a long answer in one request (L3 explain, L7 ledger, L9 inventory), since written tokens cost far more than "
           "re-read ones, and lowest where tools re-read a long context (L4 definition, L6 csv-merge, L10 sql-engine).",
           NOTE + " " + LEGEND)

# 2. per model, per effort
d2 = []
for i, m in enumerate(MODELS):
    for e in EFFS:
        v, n, f = pt(m, e)
        d2.append({"x": e, "y": round(v, 4), "series": NAME[m], "slot": i, "flag": f > 0,
                   "tip": "%s at %s: $%s per 1M tokens over all ten tasks (%d runs, %d failed)" % (NAME[m], e, ptxt(v), n, f)})
c2 = lines("custom:tc-model-effort", "Average token cost per model, per effort", d2, EFFS,
           "One line per model across the five efforts (all ten tasks together, 30 runs per point).", NOTE)

# 3. per model overall
rows = []
for i, m in enumerate(MODELS):
    v, n, f = pt(m)
    rows.append({"label": NAME[m], "value": v, "slot": i, "flag": f > 0, "value2": None, "text2": "",
                 "text": "$%s per 1M tokens (%d runs, %d failed)" % (ptxt(v), n, f)})
prim, _, _ = charts.build_custom({"kind": "line_dot", "log": True, "label": "label", "value": "value", "value2": "value2", "text": "text",
                                  "text2": "text2", "flag": "flag", "slot": "slot", "unit": "$ per 1M tokens (read and written)", "unit2": ""}, {"rows": rows})
lo, hi = min(r["value"] for r in rows), max(r["value"] for r in rows)
tk = "Each model's average over all 150 of its runs (ten tasks, five efforts): from $%s (Haiku 5.5) to $%s (Fable 5.2) per 1M tokens, about %dx apart." % (ptxt(lo), ptxt(hi), round(hi / lo))
c3 = charts.card("custom:tc-model", "Average token cost per model, overall", prim, tk, "overall", tk, "MEASURED", NOTE)

# 4. per effort, per task (the four models pooled)
d4 = []
for i, e in enumerate(EFFS):
    for L in TASKS:
        v, n, f = pt(None, e, L)
        d4.append({"x": "L%d" % L, "y": round(v, 4), "series": e, "slot": i, "flag": f > 0,
                   "tip": "%s effort on L%d %s: $%s per 1M tokens, four models pooled (%d runs, %d failed)" % (e, L, TASKS[L], ptxt(v), n, f)})
c4 = lines("custom:tc-effort-task", "Average token cost per effort, per task", d4, ["L%d" % L for L in TASKS],
           "One line per effort across the ten tasks, the four models pooled (12 runs per point). Pooled dollars are dominated by the dearer models, "
           "so read the lines against each other, not as any one model's price.", NOTE + " " + LEGEND)

# 5. per effort, per task, for each model
c5 = []
for m in MODELS:
    d5 = []
    for i, e in enumerate(EFFS):
        for L in TASKS:
            v, n, f = pt(m, e, L)
            d5.append({"x": "L%d" % L, "y": round(v, 4), "series": e, "slot": i, "flag": f > 0,
                       "tip": "%s at %s effort on L%d %s: $%s per 1M tokens (%d runs, %d failed)" % (NAME[m], e, L, TASKS[L], ptxt(v), n, f)})
    vals = [d["y"] for d in d5]
    by_e = {e: pt(m, e)[0] for e in EFFS}
    c5.append(lines("custom:tc-effort-task-%s" % m, "%s: average token cost per effort, per task" % NAME[m], d5, ["L%d" % L for L in TASKS],
                    "%s only: one line per effort across the ten tasks (3 runs per point), from $%s to $%s per 1M tokens. Over all ten tasks the efforts range from $%s (%s) to $%s (%s)." % (
                        NAME[m], ptxt(min(vals)), ptxt(max(vals)), ptxt(min(by_e.values())), min(by_e, key=by_e.get), ptxt(max(by_e.values())), max(by_e, key=by_e.get)),
                    NOTE + " " + LEGEND))

grid = lambda cs: '<div class="grid3" style="grid-template-columns:repeat(auto-fit,minmax(min(100%%,640px),1fr))">%s</div>' % "".join(cs)
body = (grid([c1, c2, c3, c4])
        + '<h2 style="margin:28px 0 4px;font-size:21px">Average token cost per effort, per task, for each model</h2>'
          '<p class="sub">One chart per model: a line per effort across the ten tasks, nothing pooled across models.</p>' + grid(c5))
os.makedirs(OUT, exist_ok=True)
charts.write_out(os.path.join(OUT, "token-cost.html"), charts.page("Average token cost", body,
                 "Average cost per token (every token read and written), per model and task, per model and effort, per model overall, and per effort and task. MEASURED."))
print("ok")
