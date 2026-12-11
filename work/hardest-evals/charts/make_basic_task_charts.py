#!/usr/bin/env python3
"""The most basic single task recorded: tokens, price per token, price per task and Ultra usage, each model at
each effort, drawn with the token-budget-runner skill's charts.py. Writes ultra-usage/most-basic-task.html.

Data: tests/live/evaluator/ultra-cloud-2026-12/bench.jsonl (evaluator.py bench, suite v1, 2026-12-06): four single
tasks, one task per call, Haiku 5.5, Sonnet 5.5, Opus 5.5 and Fable 5.2 at low and high effort, 2 runs each
(64 runs, MEASURED). The most basic is "explain": "In about 400 words of plain prose, explain how a hash map handles
collisions. No headings or lists." One request, no tools; every run passed. The other three (definition, bugfix,
csv-merge) use tools and several requests; they are shown after it for comparison.

Raw tokens = input + cache writes + cache reads + output. Price per token = the run's cost / its output tokens
(thinking included). Advertised = list output price (models.json). Ultra %: the same conversion as the other pages
(Sonnet 5.5 and Opus 5.5 a range up to 2x, Fable 5.2 an upper bound, Haiku not measured). These runs were made on
account A (labelled Ultra at the time; Update 1b corrections item 2), so the Ultra % is a conversion, not a reading."""
import collections, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "skill", "token-budget-runner", "scripts"))
import charts  # noqa: E402

OUT = os.path.join(HERE, "ultra-usage")
MODELS = ["haiku", "sonnet", "opus", "fable"]
NAME = {"haiku": "Haiku 5.5", "sonnet": "Sonnet 5.5", "opus": "Opus 5.5", "fable": "Fable 5.2"}
SLOT = {"haiku": 0, "sonnet": 1, "opus": 2, "fable": 3}
LIST_OUT = {"haiku": 0.5, "sonnet": 10, "opus": 20, "fable": 40}
ULTRA = {"sonnet": 20.8, "opus": 25.6, "fable": 4.85}
EFFS = ["low", "high"]
TASKS = [("explain", "Explain (the most basic: one request, no tools)"), ("definition", "Definition (tools, several requests)"),
         ("bugfix", "Bugfix (tools, several requests)"), ("csv-merge", "CSV merge (tools, several requests)")]
fmt = charts.fmt_num
runs = [json.loads(l) for l in open(os.path.join(ROOT, "tests", "live", "evaluator", "ultra-cloud-2026-12", "bench.jsonl")) if l.strip()]


def ptxt(v):
    return ("%.2g" % v) if v < 1 else ("%.3g" % v)


def ultra(m, v):
    if m not in ULTRA:
        return {"value2": None, "text2": "not measured"}
    x = v / ULTRA[m]
    if m == "fable":
        return {"value2": x, "text2": "up to %s%%" % ptxt(x)}
    return {"value2": x, "low2": x, "high2": 2 * x, "text2": "%s-%s%%" % (ptxt(x), ptxt(2 * x))}


def group(task, by_model=False):
    """[(model, label, [runs])] in model then effort order."""
    out = []
    for m in MODELS:
        if by_model:
            rs = [r for r in runs if r["task"] == task and r["model_asked"] == m]
            out.append((m, "%s · low + high" % NAME[m], rs))
        else:
            for e in EFFS:
                rs = [r for r in runs if r["task"] == task and r["model_asked"] == m and r["effort_asked"] == e]
                if rs:
                    out.append((m, "%s · %s" % (NAME[m], e), rs))
    return out


def fails(rs):
    f = sum(not r["passed"] for r in rs)
    return f, " (%d/%d failed)" % (f, len(rs)) if f else ""


def token_rows(task, by_model=False):
    rows = []
    for m, lab, rs in group(task, by_model):
        n = len(rs)
        raw, out = sum(r["tokens"] for r in rs) / n, sum(r["output"] for r in rs) / n
        f, ft = fails(rs)
        each = "" if by_model else " [%s]" % " / ".join(fmt(r["tokens"]) for r in rs)
        rows.append({"label": lab, "value": raw, "value2": out, "slot": SLOT[m], "flag": f > 0,
                     "text": "%s raw per run%s%s" % (fmt(raw), each, ft), "text2": "%s out" % fmt(out)})
    return rows


def price_rows(task, by_model=False):
    rows = []
    for m, lab, rs in group(task, by_model):
        v = sum(r["usd"] for r in rs) / sum(r["output"] for r in rs) * 1e6
        f, ft = fails(rs)
        rows.append(dict({"label": lab, "value": v, "slot": SLOT[m], "flag": f > 0, "ref": LIST_OUT[m],
                          "text": "$%s per 1M · list $%s%s" % (ptxt(v), ptxt(LIST_OUT[m]), ft)}, **ultra(m, v)))
    return rows


def task_rows(task, by_model=False):
    rows = []
    for m, lab, rs in group(task, by_model):
        v = sum(r["usd"] for r in rs) / len(rs)
        f, ft = fails(rs)
        u = ultra(m, v)
        rows.append(dict({"label": lab, "value": v, "slot": SLOT[m], "flag": f > 0,
                          "text": "$%s per run%s" % (ptxt(v), ft)}, **u))
    return rows


BASE = {"kind": "line_dot", "log": True, "label": "label", "value": "value", "value2": "value2", "text": "text", "text2": "text2",
        "flag": "flag", "slot": "slot", "low2": "low2", "high2": "high2", "ref": "ref"}
NOTE = ("MEASURED, 2 runs per setting (2026-12-06). Raw tokens = input + cache writes + cache reads + output; output = what the model wrote, thinking included. "
        "Price per token = cost / output tokens; $10 per 1M = $0.00001 a token. Hollow dot = advertised list price. Ultra %: Sonnet and Opus a range up to 2x, "
        "Fable an upper bound, Haiku not measured on any plan (a conversion at the measured Ultra rates; these runs were on account A). Red square = a failed run.")


def card(cid, title, rows, take, u1, u2):
    prim, _, _ = charts.build_custom(dict(BASE, unit=u1, unit2=u2), {"rows": rows})
    return charts.card(cid, title, prim, take, title, take, "MEASURED", NOTE)


def task_cards(task, nm, full):
    cs = [card("custom:b-%s-tok" % task, "%s: raw tokens per run, each model at each effort" % nm, token_rows(task),
               "Tokens one run of this single task used. Line = raw tokens read and written (each run in brackets); dot = output tokens written.",
               "raw tokens per run (line)", "output tokens (dot)"),
          card("custom:b-%s-ppt" % task, "%s: price per token at each effort, against the advertised price" % nm, price_rows(task),
               "Price per token = cost / output tokens. Hollow dot = advertised list price per 1M output tokens; coloured dot = Ultra usage per 1M tokens.",
               "price per token: $ per 1M output tokens (line)", "Ultra % per 1M tokens (dot)")]
    if full:
        cs += [card("custom:b-%s-task" % task, "%s: price of one run, and Ultra usage" % nm, task_rows(task),
                    "What one run of the task cost, and the share of an Ultra account's weekly limit it uses.",
                    "$ per run (line)", "% of Ultra week per run (dot)"),
               card("custom:b-%s-avg" % task, "%s: overall average per model (low and high together)" % nm, price_rows(task, True),
                    "Each model's average price per token over both efforts. Hollow dot = advertised list price; coloured dot = Ultra usage per 1M tokens.",
                    "price per token: $ per 1M output tokens (line)", "Ultra % per 1M tokens (dot)"),
               card("custom:b-%s-avgtok" % task, "%s: overall average raw tokens per model" % nm, token_rows(task, True),
                    "Each model's average tokens per run over both efforts. Line = raw tokens; dot = output tokens.",
                    "raw tokens per run (line)", "output tokens (dot)")]
    return cs


# summary: tokens and price per token by effort, every single task
summ = []
for task, nm in TASKS:
    for m in MODELS:
        for e in EFFS:
            rs = [r for r in runs if r["task"] == task and r["model_asked"] == m and r["effort_asked"] == e]
            if rs:
                summ.append({"x": "%s %s" % ({"explain": "expl.", "definition": "def.", "bugfix": "bug", "csv-merge": "csv"}[task], e), "y": round(sum(r["tokens"] for r in rs) / len(rs)), "series": NAME[m], "slot": SLOT[m],
                             "flag": any(not r["passed"] for r in rs), "tip": "%s, %s %s: %s raw tokens per run" % (NAME[m], task, e, fmt(sum(r["tokens"] for r in rs) / len(rs)))})
prim, _, _ = charts.build_custom({"kind": "multi_line", "unit": "raw tokens per run", "log": True, "x": "x", "y": "y", "series": "series", "slot": "slot", "flag": "flag", "tip": "tip"}, {"rows": summ})
ex = [r["tokens"] for r in runs if r["task"] == "explain"]
tl = [r["tokens"] for r in runs if r["task"] != "explain"]
tk = ("The four single tasks at low and high effort (expl. = explain, def. = definition, bug = bugfix, csv = CSV merge). Explain needs one request and %s-%s raw tokens a run; "
      "the tool tasks re-read their growing context on every request and need %s-%s, about %d-%d times more." % (fmt(min(ex)), fmt(max(ex)), fmt(min(tl)), fmt(max(tl)),
                                                                                                       round(min(tl) / max(ex)), round(max(tl) / min(ex))))
summary = charts.card("custom:b-summary", "Raw tokens per run on each single task, each model", prim, tk, "single tasks", tk, "MEASURED", "Red square = a failed run.")

g = lambda cards, w=640: '<div class="grid3" style="grid-template-columns:repeat(auto-fit,minmax(min(100%%,%dpx),1fr))">%s</div>' % (w, "".join(cards))
h2 = lambda t, s: '<h2 style="margin:28px 0 4px;font-size:21px">%s</h2><p class="sub">%s</p>' % (charts.esc(t), charts.esc(s))
body = (h2("1. The most basic single task: explain", 'Prompt: "In about 400 words of plain prose, explain how a hash map handles collisions. No headings or lists." '
           "One request, no tools. Every model at low and high effort, 2 runs each; all 16 runs passed.")
        + g(task_cards("explain", "Explain", True))
        + h2("2. The other single tasks of the same bench, for comparison", "Definition, bugfix and CSV merge use file tools and several requests, so they read far more tokens.")
        + g([summary], 760)
        + "".join('<h3 style="margin:18px 0 4px;font-size:18px">%s</h3>' % charts.esc(nm) + g(task_cards(t, nm.split(" (")[0], False)) for t, nm in TASKS[1:]))
os.makedirs(OUT, exist_ok=True)
charts.write_out(os.path.join(OUT, "most-basic-task.html"), charts.page("Most basic single task", body,
                 "Tokens, price per token, price per task and Ultra usage for the simplest single task recorded, each model at each effort. MEASURED (evaluator.py bench, 2026-12-06)."))
print("runs", len(runs))
