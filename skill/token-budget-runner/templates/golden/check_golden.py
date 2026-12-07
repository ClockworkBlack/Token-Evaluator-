#!/usr/bin/env python3
"""Run every golden case through the model(s) and score it with a script. Python 3.8+, stdlib only.

  check_golden.py [--cases cases.jsonl] [--models M] [--efforts E] [--reps N] [--out DIR] [--only ID]
                  [--runner cli|api] [--parallel K] [--timeout S] [--evaluate PATH] [--validate]

Each case goes through `evaluate.py run --suite custom --task ... --expect|--check ... --models M --efforts E --out ...`.
Then it prints the pass rate with a 95% Wilson range, and when every run passed, the rule-of-three bound
(0 misses in n runs: the true miss rate is below about 3/n at 95%). Exit 0 = all passed, 1 = at least one miss,
2 = nothing was scored or some runs could not be scored (a timeout is not a pass).

Passing does not prove 0% error. It shows the measured error on THIS set is 0 and bounds the true rate.
Keep cases.jsonl out of every prompt, memory file and context the model can read.
"""
import argparse
import concurrent.futures as cf
import datetime
import json
import math
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# Filled in by `report.py gaps --scaffold` from the evaluator location and your saved choices.
DEFAULT_EVALUATE = ""
DEFAULT_MODELS = "claude-sonnet-5-5"
DEFAULT_EFFORTS = "medium"
DEFAULT_REPS = 1


def wilson(k, n, z=1.959964):
    if n <= 0:
        return (0.0, 1.0)
    p = k / float(n)
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def pct(x):
    return "%.0f%%" % (100 * x) if x >= 0.1 else "%.1f%%" % (100 * x)


def find_evaluate(given):
    cands = [given, os.environ.get("TBR_EVALUATE"), DEFAULT_EVALUATE,
             os.path.join(os.path.expanduser("~"), ".claude", "skills", "token-budget-runner", "scripts", "evaluate.py"),
             os.path.join(os.getcwd(), ".claude", "skills", "token-budget-runner", "scripts", "evaluate.py"),
             os.path.join(os.getcwd(), "skill", "token-budget-runner", "scripts", "evaluate.py")]
    for c in cands:
        if c and os.path.isfile(c):
            return os.path.abspath(c)
    return None


def load_cases(path):
    cases, seen = [], set()
    with open(path, encoding="utf-8") as f:
        for no, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                c = json.loads(line)
            except ValueError as e:
                raise SystemExit("%s line %d: not JSON (%s)" % (path, no, e))
            cid = str(c.get("id", ""))
            if not re.match(r"^[A-Za-z0-9._-]+$", cid):
                raise SystemExit("%s line %d: id must be letters, digits, . _ - (got %r)" % (path, no, cid))
            if cid in seen:
                raise SystemExit("%s line %d: duplicate id %s" % (path, no, cid))
            seen.add(cid)
            if not (c.get("task") or c.get("task_file")):
                raise SystemExit("%s: case %s needs task or task_file" % (path, cid))
            if ("expect" in c) == ("check" in c):
                raise SystemExit("%s: case %s needs exactly one of expect or check" % (path, cid))
            cases.append(c)
    return cases


def run_case(a, evaluate, case, outdir):
    cmd = [sys.executable, evaluate, "run", "--suite", "custom", "--models", case.get("models") or a.models,
           "--efforts", case.get("efforts") or a.efforts, "--reps", str(case.get("reps") or a.reps),
           "--out", outdir, "--quiet", "--runner", a.runner, "--timeout", str(a.timeout), "--parallel", "1"]
    if case.get("task_file"):
        cmd += ["--task-file", os.path.join(HERE, case["task_file"])]
    else:
        cmd += ["--task", case["task"]]
    if "expect" in case:
        cmd += ["--expect", str(case["expect"])]
    else:
        cmd += ["--check", str(case["check"]).replace("{KIT}", HERE)]
    p = subprocess.run(cmd, capture_output=True, text=True)
    runs = []
    try:
        with open(os.path.join(outdir, "runs.jsonl"), encoding="utf-8") as f:
            for line in f:
                try:
                    runs.append(json.loads(line))
                except ValueError:
                    pass
    except OSError:
        pass
    return case["id"], runs, p


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cases", default=os.path.join(HERE, "cases.jsonl"))
    ap.add_argument("--models", default=DEFAULT_MODELS, help="id,id (default %s)" % DEFAULT_MODELS)
    ap.add_argument("--efforts", default=DEFAULT_EFFORTS, help="low,medium,... (default %s)" % DEFAULT_EFFORTS)
    ap.add_argument("--reps", type=int, default=DEFAULT_REPS, help="independent runs per case and setting")
    ap.add_argument("--out", help="results folder (default results/<timestamp> next to this file)")
    ap.add_argument("--only", help="run one case id")
    ap.add_argument("--runner", choices=["cli", "api"], default="cli")
    ap.add_argument("--parallel", type=int, default=2)
    ap.add_argument("--timeout", type=int, default=1500)
    ap.add_argument("--evaluate", help="path to evaluate.py (default: $TBR_EVALUATE, then usual skill folders)")
    ap.add_argument("--validate", action="store_true", help="only check cases.jsonl, run nothing")
    a = ap.parse_args(argv)
    cases = load_cases(a.cases)
    if a.only:
        cases = [c for c in cases if c["id"] == a.only]
    if not cases:
        print("No cases to run in %s." % a.cases, file=sys.stderr)
        return 2
    if a.validate:
        print("%d case(s) in %s look valid." % (len(cases), a.cases))
        return 0
    evaluate = find_evaluate(a.evaluate)
    if not evaluate:
        print("Cannot find evaluate.py. Pass --evaluate PATH or set TBR_EVALUATE.", file=sys.stderr)
        return 2
    out = a.out or os.path.join(HERE, "results", datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    os.makedirs(out, exist_ok=True)
    with cf.ThreadPoolExecutor(max_workers=max(1, a.parallel)) as ex:
        done = list(ex.map(lambda c: run_case(a, evaluate, c, os.path.join(out, c["id"])), cases))
    per, misses, unscored = {}, [], []
    for cid, runs, p in done:
        if not runs:
            unscored.append((cid, "no result recorded: " + (p.stderr or p.stdout or "").strip()[-160:]))
        for r in runs:
            if r.get("error") or not r.get("total"):
                unscored.append((cid, "%s/%s: %s" % (r.get("model"), r.get("effort"), r.get("error") or "not graded")))
                continue
            key = (r["model"], r["effort"])
            ok = r["pass"] == r["total"]
            k, n = per.get(key, (0, 0))
            per[key] = (k + (1 if ok else 0), n + 1)
            if not ok:
                misses.append((cid, r["model"], r["effort"], r.get("rep")))
    total_k, total_n = sum(v[0] for v in per.values()), sum(v[1] for v in per.values())
    print("Golden set: %d case(s), results in %s" % (len(cases), out))
    for (m, e), (k, n) in sorted(per.items()):
        lo, hi = wilson(k, n)
        print("  %s at %s: %d of %d passed (%s, 95%% range %s to %s)" % (m, e, k, n, pct(k / float(n)), pct(lo), pct(hi)))
    for cid, m, e, rep in misses:
        print("  MISS: case %s on %s at %s (rep %s). Fix the cause, then keep the case." % (cid, m, e, rep))
    for cid, why in unscored:
        print("  NOT SCORED: case %s: %s" % (cid, why))
    if total_n:
        lo, hi = wilson(total_k, total_n)
        print("Overall: %d of %d passed (%s, 95%% range %s to %s)." % (total_k, total_n, pct(total_k / float(total_n)), pct(lo), pct(hi)))
        if total_k == total_n and not unscored:
            print("All passed. Rule of three: with 0 misses in %d runs, the true miss rate is below about %s at 95%% confidence "
                  "(3/%d). That bounds the error; it does not prove 0%%." % (total_n, pct(min(1.0, 3.0 / total_n)), total_n))
    if misses:
        return 1
    if unscored or not total_n:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
