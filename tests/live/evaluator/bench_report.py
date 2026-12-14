#!/usr/bin/env python3
"""Turn one named benchmark run (`evaluator.py bench --run NAME`) into files for the repository.

  python3 tests/live/evaluator/bench_report.py NAME OUT_DIR [--history FILE]

Writes into OUT_DIR:
  runs.jsonl   the history rows of the run, as saved (numbers only: no prompt, session id, path or e-mail)
  runs.csv     one line per run: what was asked, pass or fail, and the exact tokens
  summary.md   tables by task, model and effort (median, lowest and highest tokens; passes; list price), and, for tasks
               whose graders report checks (suite v3), how often each check passed and the mean score

Tokens are read from Claude Code's own session log for each run: fresh input, cache writes, cache reads and output,
and their total. `cc_tokens` is Claude Code's own total for the same run, for comparison."""
import csv
import json
import os
import sys
from collections import defaultdict

MODELS = ["haiku", "sonnet", "opus", "fable"]
EFFORTS = ["low", "medium", "high", "xhigh", "max"]


def med(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2.0


def num(x):
    return "" if x is None else format(int(round(x)), ",")


def usd(x):
    return "" if x is None else ("$%.4f" % x if x < 1 else "$%.2f" % x)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    name, out = argv[0], argv[1]
    hist = argv[argv.index("--history") + 1] if "--history" in argv else os.path.join(
        os.environ.get("TBR_DATA_DIR") or os.path.join(os.path.expanduser("~"), ".claude", "token-budget-runner"),
        "history", "bench.jsonl")
    rows = [json.loads(x) for x in open(hist, encoding="utf-8") if x.strip()]
    rows = [r for r in rows if r.get("run") == name]
    if not rows:
        print("No runs named %s in %s." % (name, hist))
        return 1
    mi = dict((m, i) for i, m in enumerate(MODELS))
    ei = dict((e, i) for i, e in enumerate(EFFORTS))
    rows.sort(key=lambda r: (r["level"], mi.get(r["model_asked"], 9), ei.get(r["effort_asked"], 9), r["repeat"]))
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "runs.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + "\n")
    cols = ["level", "task", "suite", "task_hash", "model_asked", "effort_asked", "repeat", "passed", "fail_reason",
            "requests", "turns", "input", "cache_write", "cache_read", "output", "tokens", "weighted", "usd",
            "claude_code_usd", "cc_tokens", "seconds", "model_ran", "effort_logged", "ts"]
    checked = any(r.get("checks") for r in rows)
    if checked:   # suite v3: the share of a task's checks that the run passed, how many, and the grader's note
        cols[cols.index("passed") + 1:cols.index("passed") + 1] = ["score", "checks_passed"]
        cols.append("grade_note")
    with open(os.path.join(out, "runs.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            d = dict(r)
            d["cc_tokens"] = (r.get("claude_code_tokens") or {}).get("tokens")
            d["model_ran"] = "+".join(r.get("models") or [])
            d["effort_logged"] = "+".join(r.get("efforts_in_log") or [])
            if r.get("checks"):
                d["checks_passed"] = "%d/%d" % (sum(1 for v in r["checks"].values() if v), len(r["checks"]))
            w.writerow(["" if d.get(c) is None else d.get(c) for c in cols])
    groups = defaultdict(list)
    for r in rows:
        groups[(r["level"], r["task"], r["model_asked"], r["effort_asked"])].append(r)
    tasks = sorted(set((r["level"], r["task"]) for r in rows))
    models = [m for m in MODELS if any(r["model_asked"] == m for r in rows)]
    efforts = [e for e in EFFORTS if any(r["effort_asked"] == e for r in rows)]
    L = ["# Benchmark run `%s`" % name, ""]
    tot = sum(r.get("tokens") or 0 for r in rows)
    cost = sum((r.get("usd") if r.get("usd") is not None else (r.get("claude_code_usd") or 0)) for r in rows)
    compared = [r for r in rows if r.get("claude_code_tokens")]
    mism = [r for r in compared if r["claude_code_tokens"]["tokens"] != r.get("tokens")]
    L += ["%d runs: %d tasks x %d models x %d efforts, %s. %d passed. Total %s tokens, list price %s (MEASURED, "
          "Claude Code session logs). Claude Code %s, plan label `%s`, %s to %s." % (
              len(rows), len(tasks), len(models), len(efforts),
              "%d to %d repeats per setting" % (min(len(g) for g in groups.values()), max(len(g) for g in groups.values())),
              sum(1 for r in rows if r["passed"]), num(tot), usd(cost), rows[0].get("claude_code"), rows[0].get("plan"),
              min(r["ts"] for r in rows)[:16], max(r["ts"] for r in rows)[:16]), ""]
    L += ["Tokens per run are the sum of four kinds, each counted exactly: fresh input, cache writes, cache reads and "
          "output (output includes thinking). In %d of %d runs that reported a total the session log's total equals "
          "Claude Code's own total for the run%s%s." % (
              len(compared) - len(mism), len(compared),
              "" if not mism else "; the other %d are listed at the end" % len(mism),
              "" if len(compared) == len(rows) else " (the other %d runs reported no total, for example a timed-out run "
              "stopped before Claude Code printed one; their tokens come from the log alone)" % (len(rows) - len(compared))), ""]
    L += ["## Median total tokens per run, by task and setting", ""]
    for m in models:
        L += ["### %s" % m, "", "| Level | Task | " + " | ".join(efforts) + " |", "|---|---|" + "---|" * len(efforts)]
        for lv, t in tasks:
            cells = []
            for e in efforts:
                g = groups.get((lv, t, m, e), [])
                cells.append("%s (%d/%d)" % (num(med([r.get("tokens") for r in g])), sum(1 for r in g if r["passed"]), len(g)) if g else "")
            L.append("| %d | %s | %s |" % (lv, t, " | ".join(cells)))
        L += ["", "Each cell: median tokens of the runs (passed/runs).", ""]
    L += ["## Passes by task and model (all efforts together)", "", "| Level | Task | " + " | ".join(models) + " |",
          "|---|---|" + "---|" * len(models)]
    for lv, t in tasks:
        cells = []
        for m in models:
            g = [r for r in rows if r["task"] == t and r["model_asked"] == m]
            cells.append("%d/%d" % (sum(1 for r in g if r["passed"]), len(g)) if g else "")
        L.append("| %d | %s | %s |" % (lv, t, " | ".join(cells)))
    L += ["", "## Every setting", "",
          "| Level | Task | Model | Effort | Runs | Passed | Requests (median) | Tokens: lowest | median | highest | Output tokens (median) | List price (median) | Seconds (median) |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for (lv, t, m, e), g in sorted(groups.items(), key=lambda kv: (kv[0][0], mi.get(kv[0][2], 9), ei.get(kv[0][3], 9))):
        toks = [r.get("tokens") for r in g if r.get("tokens") is not None]
        L.append("| %d | %s | %s | %s | %d | %d | %s | %s | %s | %s | %s | %s | %s |" % (
            lv, t, m, e, len(g), sum(1 for r in g if r["passed"]), num(med([r.get("requests") for r in g])),
            num(min(toks)) if toks else "", num(med(toks)), num(max(toks)) if toks else "",
            num(med([r.get("output") for r in g])),
            usd(med([r.get("usd") if r.get("usd") is not None else r.get("claude_code_usd") for r in g])),
            num(med([r.get("seconds") for r in g]))))
    L += ["", "## Totals by model", "", "| Model | Runs | Passed | Total tokens | Fresh input | Cache writes | Cache reads | Output | List price |",
          "|---|---|---|---|---|---|---|---|---|"]
    for m in models:
        g = [r for r in rows if r["model_asked"] == m]
        L.append("| %s | %d | %d | %s | %s | %s | %s | %s | %s |" % (
            m, len(g), sum(1 for r in g if r["passed"]), num(sum(r.get("tokens") or 0 for r in g)),
            num(sum(r.get("input") or 0 for r in g)), num(sum(r.get("cache_write") or 0 for r in g)),
            num(sum(r.get("cache_read") or 0 for r in g)), num(sum(r.get("output") or 0 for r in g)),
            usd(sum((r.get("usd") if r.get("usd") is not None else (r.get("claude_code_usd") or 0)) for r in g))))
    for lv, t in sorted(set((r["level"], r["task"]) for r in rows if r.get("checks"))):
        rs = [r for r in rows if r["task"] == t and r.get("checks")]
        names = []
        for r in rs:
            for k in r["checks"]:
                if k not in names:
                    names.append(k)
        L += ["", "## Checks of L%d %s (passed/runs, all efforts together)" % (lv, t), "",
              "A run passes when every check passes; the checks show how far a run got when it did not. Score is the share "
              "of checks passed.", "", "| Check | " + " | ".join(models) + " |", "|---|" + "---|" * len(models)]
        for k in names:
            cells = []
            for m in models:
                g = [r for r in rs if r["model_asked"] == m and k in r["checks"]]
                cells.append("%d/%d" % (sum(1 for r in g if r["checks"][k]), len(g)) if g else "")
            L.append("| %s | %s |" % (k, " | ".join(cells)))
        L += ["", "Mean score (share of checks passed) by model and effort:", "", "| Model | " + " | ".join(efforts) + " |",
              "|---|" + "---|" * len(efforts)]
        for m in models:
            cells = []
            for e in efforts:
                g = [r["score"] for r in rs if r["model_asked"] == m and r["effort_asked"] == e and r.get("score") is not None]
                cells.append("%d%%" % round(100 * sum(g) / len(g)) if g else "")
            L.append("| %s | %s |" % (m, " | ".join(cells)))
    odd = [r for r in rows if r.get("fail_reason") or (r.get("efforts_in_log") and r["efforts_in_log"] != [r["effort_asked"]])
           or len(r.get("models") or []) > 1]
    if odd or mism:
        L += ["", "## Runs to read with care", ""]
        for r in odd:
            why = []
            if r.get("fail_reason"):
                why.append("stopped: " + r["fail_reason"])
            if r.get("efforts_in_log") and r["efforts_in_log"] != [r["effort_asked"]]:
                why.append("effort in the log: %s" % ", ".join(r["efforts_in_log"]))
            if len(r.get("models") or []) > 1:
                why.append("models that ran: %s" % ", ".join(r["models"]))
            L.append("- L%d %s, %s %s, repeat %d: %s" % (r["level"], r["task"], r["model_asked"], r["effort_asked"], r["repeat"], "; ".join(why)))
        for r in mism:
            L.append("- L%d %s, %s %s, repeat %d: session log %s tokens, Claude Code's own total %s" % (
                r["level"], r["task"], r["model_asked"], r["effort_asked"], r["repeat"], num(r.get("tokens")),
                num(r["claude_code_tokens"]["tokens"])))
    with open(os.path.join(out, "summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("Wrote %d runs to %s (runs.jsonl, runs.csv, summary.md)." % (len(rows), out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
