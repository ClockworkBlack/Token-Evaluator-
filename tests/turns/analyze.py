#!/usr/bin/env python3
"""Reads results.json (from run.py) and prints how predicted request counts compare with actual ones.

  python3 analyze.py            table per task, then the spread of actual / predicted
"""
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    with open(os.path.join(HERE, "results.json"), encoding="utf-8") as f:
        rows = json.load(f)["rows"]
    pred = dict(((r["task"], r["model"]), r["predicted"]) for r in rows if r["kind"] == "predict")
    runs = [r for r in rows if r["kind"] == "execute"]
    errors = [r for r in rows if r["kind"] == "error"]
    tasks = sorted(set(r["task"] for r in runs))
    predictors = sorted(set(m for _t, m in pred))
    executors = sorted(set(r["model"] for r in runs))
    print("task          predicted (%s)   actual requests per run [pass]" % ", ".join(predictors))
    for t in tasks:
        acts = ["%s %s" % (m, " ".join("%d[%s]" % (r["requests"], {True: "ok", False: "FAIL", None: "--"}[r["passed"]])
                                        for r in runs if r["task"] == t and r["model"] == m)) for m in executors]
        print("%-13s %-28s %s" % (t, "  ".join("%s" % pred.get((t, p)) for p in predictors), "   ".join(acts)))
    graded = [r for r in runs if r["passed"] is not None]
    print("\n[--] = not graded: the first version of that task's check rejected a valid layout; runs 3 and 4 repeat it.")
    print("passed: %d of %d graded runs (%d runs in all); failures: %s; errors: %d" % (
        sum(r["passed"] for r in graded), len(graded), len(runs),
        ", ".join("%s %s" % (r["task"], r["model"]) for r in graded if not r["passed"]) or "none", len(errors)))
    print("\nactual / predicted, over every run (all runs, pass or fail):")
    print("predictor -> executor    n   median   min    max   share within x1.5   share actual > 1.5 x predicted")
    out = {}
    for p in predictors:
        for e in executors:
            ratios = [r["requests"] / float(pred[(r["task"], p)]) for r in runs
                      if r["model"] == e and pred.get((r["task"], p)) and r["requests"]]
            if not ratios:
                continue
            within = sum(1 for x in ratios if 1 / 1.5 <= x <= 1.5) / float(len(ratios))
            over = sum(1 for x in ratios if x > 1.5) / float(len(ratios))
            out["%s->%s" % (p, e)] = {"n": len(ratios), "median": round(statistics.median(ratios), 2),
                                      "min": round(min(ratios), 2), "max": round(max(ratios), 2),
                                      "within_1.5": round(within, 2), "over_1.5": round(over, 2)}
            print("%-8s -> %-8s   %3d   %5.2f   %5.2f  %5.2f   %5.0f%%   %5.0f%%" % (
                p, e, len(ratios), statistics.median(ratios), min(ratios), max(ratios), 100 * within, 100 * over))
    same = [r["requests"] / float(pred[(r["task"], r["model"])]) for r in runs if pred.get((r["task"], r["model"]))]
    allr = [r["requests"] / float(pred[(r["task"], p)]) for r in runs for p in predictors if pred.get((r["task"], p))]
    spread = []
    for t in tasks:
        for e in executors:
            v = [r["requests"] for r in runs if r["task"] == t and r["model"] == e]
            if len(v) > 1:
                spread.append(max(v) / float(min(v)))
    print("\nself-prediction (model predicts its own run): n %d, median %.2f, range %.2f to %.2f" % (
        len(same), statistics.median(same), min(same), max(same)))
    print("all predictor/executor pairs: n %d, median %.2f, range %.2f to %.2f; actual above 1.5 x predicted in %d, "
          "above 2 x in %d, above 3 x in %d" % (len(allr), statistics.median(allr), min(allr), max(allr),
                                                sum(x > 1.5 for x in allr), sum(x > 2 for x in allr), sum(x > 3 for x in allr)))
    print("same task, same model, repeated runs (2 to 4): the larger count is %.2f x the smaller at the median, %.2f x at most"
          % (statistics.median(spread), max(spread)))
    if "--json" in sys.argv:
        print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
