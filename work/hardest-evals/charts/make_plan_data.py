#!/usr/bin/env python3
"""Cost per task completed and plan-usage % per task, per model and effort. Writes JSON inputs for charts.py.

Tasks: the nine shared hard tasks (probes/shared/tokens.csv, one call per task and setting) and the 11 easy tasks
(tests/eval-mass tier1 + tier2, one call per suite). Failed attempts are included: a wrong answer with its MEASURED cost,
a timeout (no cost recorded) at the per-call ceiling of chain4.py (ESTIMATED: Haiku $0.18, Sonnet $2.58, Opus $3.60,
Fable $6.48 for 1,200 s) with ESTIMATED output tokens = measured tokens per second x 1,200 s.

Plan usage % = cost / (dollars of list-price usage per plan point), per model. Rates come from the repo's own
"updates in repo/Update 1" (branches claude/brave-albattani-ej8h5e and claude/eager-brahmagupta-eafxl0, 2026-12-11),
which hold the owner's account measured as Pro, Max and Ultra on 7-8 Dec, and from the published plan rules (web,
2026-12-11: Max = 5 x Pro per 5 hours and per week; Ultra = 10 x Pro weekly, no 5-hour limit once verified; Fable on
Max and Ultra up to 50% of the weekly limit, on Pro billed as credits, not on Free).
  Ultra weekly: Sonnet $20.8, Opus $25.6 a point (DERIVED from MEASURED spans, 7-8 Dec, quiet account).
  Ultra 5-hour (only before the account is verified; seen 7-8 Dec, gone by 10 Dec): Sonnet $5.31, Opus $7.50.
  Max 5-hour: Sonnet $1.34, Opus $1.82; Max weekly: Opus $12.1, Sonnet $8.8 (= 5-hour x 6.6, the MEASURED ratio).
  Pro = Max / 5 (published rule; Pro was measured only in points per agent, which agree): 5-hour Sonnet $0.27,
    Opus $0.36; weekly Sonnet $1.77, Opus $2.42.
  Haiku: never measured on any plan, so no Haiku % is shown (corrected 2026-12-11 at the owner's request: earlier
    versions used Sonnet's rate; log in "updates in repo/Update 3").
  Fable in the weekly all-model limit: Ultra at least $4.85 a point ($315 of Fable bench runs moved the week 65 points,
    with other work also on the account), Max half that. Fable allowance (50% of weekly): Ultra at least $3.5 a point
    ($315 / 89 points of the Fable window), Max half. These are lower bounds, so those cells are UPPER bounds.
  Caveat from Update 1 (corrections.md, item 6): the Sonnet and Opus dollars a point priced cache reads at 0.1 of input
    instead of 0.05, so they can be up to about twice too high; the true % can be up to about twice the cells shown.
  Free: not measured and not published (its 5-hour limit varies with demand): no chart."""
import csv, glob, json, os, re
from math import floor, log10
def sig2(x):
    """two significant figures, so a cell's label fits"""
    return 0.0 if x == 0 else round(x, -int(floor(log10(abs(x)))) + 1)
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
P = os.path.join(ROOT, "work", "hardest-evals", "probes")
CEIL = {"haiku": 0.18, "sonnet": 2.58, "opus": 3.60, "fable": 6.48}
RATE = {"haiku": 300, "sonnet": 215, "opus": 150, "fable": 135}
SHORT = {"haiku": "H", "sonnet": "S", "opus": "O", "fable": "F"}
EFF = {"low": "low", "medium": "med", "high": "high", "xhigh": "xhigh", "max": "max"}
PLANS = [  # key, title, {model: $ per point}, how to read the %
    ("ultra-week", "Ultra, weekly limit, all models", {"sonnet": 20.8, "opus": 25.6, "fable": 4.85}, "DERIVED from MEASURED spans (Fable: at most)"),
    ("ultra-session", "Ultra before verification, 5-hour limit", {"sonnet": 5.31, "opus": 7.50}, "DERIVED (verified Ultra has no 5-hour limit)"),
    ("max-session", "Max, 5-hour session limit", {"sonnet": 1.34, "opus": 1.82}, "DERIVED from MEASURED spans"),
    ("max-week", "Max, weekly limit, all models", {"sonnet": 8.8, "opus": 12.1, "fable": 2.42}, "DERIVED (Fable: at most)"),
    ("pro-session", "Pro, 5-hour session limit", {"sonnet": 0.27, "opus": 0.36}, "ESTIMATED (Max / 5)"),
    ("pro-week", "Pro, weekly limit, all models", {"sonnet": 1.77, "opus": 2.42}, "ESTIMATED (Max / 5)"),
]
FABLE_ONLY = [("ultra-fable", "Ultra, Fable allowance (50% of weekly)", 3.5, "at most (the rate is a lower bound: $315 of Fable used 89 points)"),
              ("max-fable", "Max, Fable allowance (50% of weekly)", 1.75, "at most (Ultra's rate / 2)")]
ORDER = ["haiku-low", "haiku-max", "sonnet-medium", "sonnet-max", "opus-high", "opus-max", "fable-high", "fable-max"]

def label(s):
    m, e = s.split("-"); return "%s %s" % (SHORT[m], EFF[e])

# ---- the nine shared hard tasks
rows = list(csv.DictReader(open(os.path.join(P, "shared", "tokens.csv"), encoding="utf-8")))
hard = []
for r in rows:
    if r["outcome"] == "not run":
        continue
    m = r["setting"].split("-")[0]
    timeout = r["passed"] != "1" and r["output_tokens"] in ("", "0")
    cost = CEIL[m] if timeout else float(r["cost_usd"])
    tok = RATE[m] * 1200 if timeout else int(r["output_tokens"])
    hard.append({"setting": r["setting"], "task": "%s L%s" % (r["family"], r["level"]), "passed": r["passed"] == "1",
                 "cost": cost, "tokens": tok, "result": "timed out" if timeout else ("passed" if r["passed"] == "1" else "wrong")})
fails = ["%s %s (%s)" % (label(h["setting"]), h["task"], h["result"]) for h in hard if not h["passed"]]

def per_pass(items):
    out = []
    for s in ORDER:
        mine = [h for h in items if h["setting"] == s]
        passes = sum(h["passed"] for h in mine)
        if len(mine) < 9 or not passes:
            continue
        m, e = s.split("-")
        out.append({"model": "claude-%s-5-%s" % (m, "2" if m == "fable" else "5"), "effort": e,
                    "cost": sum(h["cost"] for h in mine) / passes, "tokens": sum(h["tokens"] for h in mine) / passes,
                    "passes": passes, "tries": len(mine)})
    return out
pp = per_pass(hard)
json.dump({"unit": "$ per task passed", "title": "Cost per task passed, nine hard tasks (failed attempts included)",
           "items": [{"model": x["model"], "effort": x["effort"], "value": round(x["cost"], 3)} for x in pp],
           "takeaway": "All spend on the 9 tasks, failed attempts included, divided by tasks passed. MEASURED costs; timed-out calls at the per-call ceiling (ESTIMATED). Passes: " +
           ", ".join("%s %d/9" % (label(x["model"].split("-")[1] + "-" + x["effort"]), x["passes"]) for x in pp) +
           ". Fable 5.2 is left out: all 17 of its shared-run calls were refused by the account's Fable limit (its one result, UNLOCK, comes from a chain)."},
          open(os.path.join(HERE, "cost_per_pass_hard.json"), "w"), indent=1)
json.dump({"unit": "output tokens per task passed", "title": "Output tokens per task passed, nine hard tasks (failed attempts included)",
           "items": [{"model": x["model"], "effort": x["effort"], "value": round(x["tokens"])} for x in pp],
           "takeaway": "All output tokens on the 9 tasks, failed attempts included, divided by tasks passed. Timed-out calls count at the tokens the model could write in 1,200 s (ESTIMATED). Fable 5.2 left out (usage limit)."},
          open(os.path.join(HERE, "tokens_per_pass_hard.json"), "w"), indent=1)

# ---- the 11 easy tasks: one call per suite
easy = {}
for suite in ("tier1", "tier2"):
    for l in open(os.path.join(ROOT, "tests", "eval-mass", suite, "runs.jsonl")):
        if l.strip():
            r = json.loads(l)
            k = (r["model"], r["effort"])
            if r["model"] in ("claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-2") and r["effort"] in EFF:
                e = easy.setdefault(k, [0.0, 0, 0, 0]); e[0] += r["cost_usd"]; e[1] += r["usage"]["output_tokens"]; e[2] += r["pass"]; e[3] += r["total"]
items = []
for m in ("claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-2"):
    for e in ("low", "medium", "high", "xhigh", "max"):
        c, t, p, n = easy[(m, e)]
        items.append({"model": m, "effort": e, "value": round(c / p, 4)})
json.dump({"unit": "$ per task passed", "title": "Cost per task passed, 11 easy tasks (failed tasks included)", "items": items,
           "takeaway": "MEASURED, list prices, 1 run per setting: cost of both suites divided by tasks passed (10 or 11 of 11). Haiku 5.5 low, medium and xhigh and Opus 5.5 low and high passed 10."},
          open(os.path.join(HERE, "cost_per_pass_easy.json"), "w"), indent=1)

# ---- usage % per task: heatmaps (settings outer so charts.py keeps column order)
def grid(items, rates):
    out = []
    for s in ORDER:
        m = s.split("-")[0]
        if m not in rates:
            continue
        for h in items:
            if h["setting"] == s:
                out.append({"task": h["task"], "setting": label(s), "pct": sig2(h["cost"] / rates[m])})
    return out
for key, title, usd, how in PLANS:
    json.dump({"rows": grid(hard, usd)}, open(os.path.join(HERE, "usage_%s.json" % key), "w"), indent=1)
    json.dump({"name": "usage-" + key, "kind": "heatmap", "title": "%s: %% used per task" % title,
               "unit": "% of the limit", "rows": "rows", "row": "task", "col": "setting", "value": "pct",
               "takeaway": "Each cell: %% of the %s that one attempt at the task used, %s. List-price dollars a point: %s. Sonnet and Opus cells are lower bounds: their dollars a point may be up to about half too high (Update 1b corrections item 6), so the true %% may be up to 2x. Nine hard tasks, failed attempts included (%s); a blank = not run (Fable 5.2 blocked by its usage limit) or not part of this limit. Haiku 5.5 has no column: its plan rate was never measured. Columns: S = Sonnet 5.5, O = Opus 5.5, F = Fable 5.2, then the effort." % (
                   title, how, ", ".join("%s $%g" % (k.capitalize(), v) for k, v in usd.items()), "; ".join(fails))},
              open(os.path.join(HERE, "usage_%s_spec.json" % key), "w"), indent=1)

# ---- Fable-only limit: every Fable call of the two chains (the shared set has only one)
frows = {}
for chain in ("chain", "chain2"):
    for g in glob.glob(os.path.join(P, chain, "fable-*", "*", "answers", "*", "grade.txt")):
        setting = g.split(os.sep)[-5]
        tasks = json.loads(re.search(r"^TASKS (\{.*\})", open(g).read(), re.M).group(1))
        for tid, sc in tasks.items():
            cf = os.path.join(os.path.dirname(g), "calls", tid + ".json")
            if not os.path.exists(cf):
                continue
            c = json.load(open(cf)); cost = c.get("cost_usd")
            k = (tid.split("-")[0].upper() + " L" + tid.split("-L")[1], setting)
            frows.setdefault(k, 0.0)
            frows[k] += CEIL["fable"] if cost is None else float(cost)
for key, title, usd, how in FABLE_ONLY:
    tkey = lambda t: (t.split(" L")[0], int(t.split(" L")[1]))
    fl = [{"task": t, "setting": label(s), "pct": sig2(frows[(t, s)] / usd)}
          for t in sorted({t for t, _ in frows}, key=tkey) for s in ("fable-high", "fable-max") if (t, s) in frows]
    json.dump({"rows": fl}, open(os.path.join(HERE, "usage_%s.json" % key), "w"), indent=1)
    json.dump({"name": "usage-" + key, "kind": "heatmap", "title": "%s: %% used per task" % title, "unit": "% of the limit",
               "rows": "rows", "row": "task", "col": "setting", "value": "pct",
               "takeaway": "Each cell: %% of the %s that Fable" % title + " 5.2's attempts at a ladder task used (all tries summed), %s. Tasks from the two probe chains (the shared set has only one Fable call), failed and timed-out attempts included; a timed-out call counts at its $6.48 ceiling (ESTIMATED)." % how},
              open(os.path.join(HERE, "usage_%s_spec.json" % key), "w"), indent=1)
print("hard rows", len(hard), "| per-pass settings", [(x["model"][7:], x["effort"], round(x["cost"], 3), round(x["tokens"]), x["passes"]) for x in pp])
print("fable-only cells", len(fl), "| failures", fails)
