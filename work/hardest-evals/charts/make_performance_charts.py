#!/usr/bin/env python3
"""Performance (pass rate) of each model at each effort on each task, drawn with the token-budget-runner skill's
charts.py (multi_line, grouped_bar). Writes ultra-usage/performance.html.

Data: data/baseline-10x-2026-12-runs.jsonl (single-task ladder, one task per call; Haiku 5.5, Sonnet 5.5, Opus 5.5 and
Fable 5.2 at all five efforts, 3 runs per setting, 600 runs, MEASURED 2026-12-10/11). Pass rate = runs passed / runs.
Groups: easiest = L1 sum; medium suite = L3-L6 (explain, definition, bugfix, csv-merge: the bench's suite v1);
hardest = L10 sql-engine. Every failed run is listed under its chart."""
import collections, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "skill", "token-budget-runner", "scripts"))
import charts  # noqa: E402

OUT = os.path.join(HERE, "ultra-usage")
NAME = {"haiku": "Haiku 5.5", "sonnet": "Sonnet 5.5", "opus": "Opus 5.5", "fable": "Fable 5.2"}
MODELS = list(NAME)
EFFS = ["low", "medium", "high", "xhigh", "max"]
TASKS = {1: "sum", 2: "sort-words", 3: "explain", 4: "definition", 5: "bugfix", 6: "csv-merge", 7: "ledger", 8: "longest-regex", 9: "inventory", 10: "sql-engine"}
WHAT = {1: "one addition", 2: "sort ten words", 3: "explain hash-map collisions in prose", 4: "find a definition in files", 5: "fix a bug",
        6: "merge CSV files", 7: "total a 286-row ledger", 8: "write a regex engine", 9: "track 480 inventory events", 10: "write a SQL engine matching SQLite on 520 queries"}
runs = [json.loads(l) for l in open(os.path.join(HERE, "data", "baseline-10x-2026-12-runs.jsonl")) if l.strip()]


def sel(m=None, e=None, levels=None):
    return [r for r in runs if (m is None or r["model_asked"] == m) and (e is None or r["effort_asked"] == e) and (levels is None or r["level"] in levels)]


def rate(rs):
    return 100.0 * sum(r["passed"] for r in rs) / len(rs) if rs else None


def why(r):
    fr = r.get("fail_reason")
    return "timed out (2,400 s limit)" if fr == "timeout" else "output limit" if fr == "output limit" else "wrong answer"


def fail_list(rs):
    c = collections.defaultdict(collections.Counter)
    n = collections.Counter((r["level"], r["model_asked"], r["effort_asked"]) for r in rs)
    for r in rs:
        if not r["passed"]:
            c[(r["level"], r["model_asked"], r["effort_asked"])][why(r)] += 1
    if not c:
        return "No failed runs."
    return "Failed runs: " + "; ".join("L%d %s, %s %s: %d of %d (%s)" % (L, TASKS[L], NAME[m], e, sum(c[(L, m, e)].values()), n[(L, m, e)],
                                                                         ", ".join("%d %s" % (v, k) for k, v in c[(L, m, e)].items()))
                                       for (L, m, e) in sorted(c, key=lambda k: (k[0], MODELS.index(k[1]), EFFS.index(k[2])))) + "."


def why_card(cid, title, levels, take):
    data = []
    for m in MODELS:
        for e in EFFS:
            rs = sel(m, e, levels)
            cnt = collections.Counter(why(r) for r in rs if not r["passed"])
            for k in ("wrong answer", "timed out (2,400 s limit)", "output limit"):
                data.append({"x": "%s %s" % (NAME[m].split()[0][0], {"medium": "med"}.get(e, e)), "series": k, "y": cnt.get(k, 0)})
    prim, _, _ = charts.build_custom({"kind": "stacked_bar", "unit": "failed runs", "x": "x", "y": "y", "series": "series"}, {"rows": data})
    return charts.card(cid, title, prim, take, title, take, "MEASURED", "H/S/O/F = Haiku 5.5, Sonnet 5.5, Opus 5.5, Fable 5.2. " + fail_list(sel(levels=levels)))


def line_card(cid, title, levels, take):
    data = []
    for i, m in enumerate(MODELS):
        for e in EFFS:
            rs = sel(m, e, levels)
            f = sum(not r["passed"] for r in rs)
            data.append({"x": e, "y": round(rate(rs), 1), "series": NAME[m], "slot": i, "flag": f > 0,
                         "tip": "%s %s: %d of %d runs passed (%.0f%%)" % (NAME[m], e, len(rs) - f, len(rs), rate(rs))})
    prim, _, _ = charts.build_custom({"kind": "multi_line", "unit": "% of runs passed", "log": False, "x": "x", "y": "y", "series": "series",
                                      "slot": "slot", "flag": "flag", "tip": "tip"}, {"rows": data})
    return charts.card(cid, title, prim, take, title, take, "MEASURED", "Red square = at least one run failed at that effort. " + fail_list(sel(levels=levels)))


def bar_card(cid, title, levels, take, by="effort"):
    data = []
    xs = EFFS if by == "effort" else ["L%d" % L for L in levels]
    for i, m in enumerate(MODELS):
        for x in xs:
            rs = sel(m, x, levels) if by == "effort" else sel(m, None, [int(x[1:])])
            data.append({"x": x if by == "effort" else "%s %s" % (x, TASKS[int(x[1:])])[:11], "series": NAME[m], "y": round(rate(rs))})
    prim, _, _ = charts.build_custom({"kind": "grouped_bar", "unit": "% of runs passed", "x": "x", "y": "y", "series": "series"}, {"rows": data})
    return charts.card(cid, title, prim, take, title, take, "MEASURED", fail_list(sel(levels=levels)))


def group(levels):
    rs = sel(levels=levels)
    return len(rs), sum(r["passed"] for r in rs)


cards_task = []
for L in range(1, 11):
    n, p = group([L])
    cards_task.append(line_card("custom:pf-l%d" % L, "L%d %s: pass rate by effort, each model" % (L, TASKS[L]), [L],
                                "L%d %s (%s): %d of %d runs passed. A line per model across the five efforts (3 runs per point)." % (L, TASKS[L], WHAT[L], p, n)))

GROUPS = [("easiest", "Easiest task: L1 sum", [1]), ("medium", "Medium suite: L3-L6 (explain, definition, bugfix, csv-merge)", [3, 4, 5, 6]),
          ("hardest", "Hardest task: L10 sql-engine", [10])]
cards_group = []
for key, nm, lv in GROUPS:
    n, p = group(lv)
    best = max(((m, e) for m in MODELS for e in EFFS), key=lambda me: (rate(sel(me[0], me[1], lv)), -EFFS.index(me[1])))
    worst = min(((m, e) for m in MODELS for e in EFFS), key=lambda me: rate(sel(me[0], me[1], lv)))
    perfect = [(m, e) for m in MODELS for e in EFFS if rate(sel(m, e, lv)) == 100]
    take = "%s: %d of %d runs passed; %d of 20 model-effort settings passed every run. Lowest: %s %s (%.0f%%)." % (
        nm, p, n, len(perfect), NAME[worst[0]], worst[1], rate(sel(worst[0], worst[1], lv)))
    fails_g = [r for r in sel(levels=lv) if not r["passed"]]
    reasons = collections.Counter(why(r) for r in fails_g)
    take_why = ("%s: %d failed runs: %s." % (nm, len(fails_g), ", ".join("%d %s" % (v, k) for k, v in reasons.most_common()))) if fails_g else "%s: no failed runs." % nm
    cards_group.append((nm, [line_card("custom:pf-%s-line" % key, "%s: pass rate by effort (lines)" % nm, lv, take),
                             bar_card("custom:pf-%s-bar" % key, "%s: pass rate by effort (bars)" % nm, lv,
                                      "The same, as bars: each model side by side at each effort (%d runs per bar)." % (3 * len(lv))),
                             why_card("custom:pf-%s-why" % key, "%s: why runs failed, each model and effort" % nm, lv, take_why)]))

# overall bars: each model on each task (all efforts)
bars_all = bar_card("custom:pf-all-tasks", "Each model on each task: pass rate, all efforts together", list(range(1, 11)),
                    "Each bar = 15 runs (5 efforts x 3). L1-L2 very simple, L3-L6 the medium suite, L7-L8 harder, L9-L10 extreme.", by="task")
summary = []
for i, m in enumerate(MODELS):
    for L in range(1, 11):
        rs = sel(m, None, [L])
        f = sum(not r["passed"] for r in rs)
        summary.append({"x": "L%d" % L, "y": round(rate(rs), 1), "series": NAME[m], "slot": i, "flag": f > 0,
                        "tip": "%s, L%d %s: %d of %d runs passed" % (NAME[m], L, TASKS[L], len(rs) - f, len(rs))})
prim, _, _ = charts.build_custom({"kind": "multi_line", "unit": "% of runs passed (all efforts)", "log": False, "x": "x", "y": "y", "series": "series",
                                  "slot": "slot", "flag": "flag", "tip": "tip"}, {"rows": summary})
reasons_all = collections.Counter(why(r) for r in runs if not r["passed"])
why_all = why_card("custom:pf-all-why", "Why runs failed, each model and effort (all ten tasks)", list(range(1, 11)),
                   "%d of %d runs failed: %s. Most failures at xhigh and max effort are timeouts: the model was still working when the 2,400 s limit stopped it." % (
                       sum(reasons_all.values()), len(runs), ", ".join("%d %s" % (v, k) for k, v in reasons_all.most_common())))
tk = "Pass rate falls as the tasks get harder, from 100%% on L1 for every model to %.0f-%.0f%% on L10. Red square = failed runs at that level." % (
    min(rate(sel(m, None, [10])) for m in MODELS), max(rate(sel(m, None, [10])) for m in MODELS))
lines_all = charts.card("custom:pf-all-lines", "Each model across all ten levels: pass rate (lines)", prim, tk, "levels", tk, "MEASURED", fail_list(runs))

g = lambda cards, w=640: '<div class="grid3" style="grid-template-columns:repeat(auto-fit,minmax(min(100%%,%dpx),1fr))">%s</div>' % (w, "".join(cards))
h2 = lambda t, s: '<h2 style="margin:28px 0 4px;font-size:21px">%s</h2><p class="sub">%s</p>' % (charts.esc(t), charts.esc(s))
body = (h2("1. Overview: each model on each task", "Pass rate per task, all five efforts together (15 runs per model and task).") + g([bars_all, lines_all, why_all])
        + "".join(h2("%d. %s" % (k, nm), "Each model at each effort; red squares and the list under each chart show the runs that did not pass.") + g(cs)
                  for k, (nm, cs) in enumerate(cards_group, 2))
        + h2("5. Every task: pass rate by effort", "One chart per task, a line per model across the five efforts.") + g(cards_task))
os.makedirs(OUT, exist_ok=True)
charts.write_out(os.path.join(OUT, "performance.html"), charts.page("Model performance by effort", body,
                 "How often each model passed each task at each effort: Haiku 5.5, Sonnet 5.5, Opus 5.5 and Fable 5.2, five efforts, 3 runs each, ten single tasks from easiest to hardest. MEASURED (600 runs, 2026-12-10/11)."))
print("runs", len(runs), "passed", sum(r["passed"] for r in runs))
