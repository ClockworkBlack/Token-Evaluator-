#!/usr/bin/env python3
"""Shared-task run for the tier4 ladder: the SAME tasks on every setting, to compare the tokens each one needs.
Python 3.8+, standard library only.

The staged chain (chain4.py) starts each setting where a weaker one broke, so two settings rarely see the same task.
This script fixes one small set of tasks (SHARED: one per family, rep 1, every one passed by Haiku 5.5 low, so every
setting is expected to pass) and runs it on all eight settings. A call that the chain already made on the same task
and rep is reused, not paid for again. Every call goes through evaluate.py, exactly as in the chain.

  shared4.py list    --out DIR               which (setting, task) pairs exist already and which are missing
  shared4.py run     --out DIR --budget-usd N [--parallel 6] [--timeout 1200] [--dry]
  shared4.py collect --out DIR               write DIR/tokens.csv: one row per (setting, task), MEASURED

GAME is left out on purpose: Haiku 5.5 low passed no GAME task on rep 1, and Sonnet 5.5 medium failed level 1 on both
reps, so no GAME task is passed by every setting. A task counts as "shared and passed" only if all eight settings
passed it; the others stay in the CSV and the report says how many were dropped.
"""
import argparse
import csv
import glob
import json
import os
import re
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import chain4  # noqa: E402

ROOT = chain4.ROOT
PROBES = os.path.join(ROOT, "work", "hardest-evals", "probes")
# (family, ladder level): the highest level Haiku 5.5 low passed on rep 1, except spec (capped at 5: level 9 has 839
# rules and costs the strong settings far more).
SHARED = [("trace", 6), ("count", 3), ("slide", 4), ("order", 4), ("logic", 6), ("join", 2), ("spec", 5),
          ("induce", 4), ("unlock", 3)]
ORDER = [s["name"] for s in chain4.STAGES]          # cheapest first, as the chain runs them
STAGE = {s["name"]: s for s in chain4.STAGES}
EXISTING = [os.path.join(PROBES, "chain"), os.path.join(PROBES, "chain2")]


def task_id(fam, lvl):
    return "%s-L%d" % (fam, lvl)


def read_call(answers_dir, tid):
    """(call json or None, passed) from one answers folder (calls/<task>.json and the TASKS line of grade.txt)."""
    try:
        with open(os.path.join(answers_dir, "calls", tid + ".json"), encoding="utf-8") as f:
            call = json.load(f)
    except (OSError, ValueError):
        return None, False
    passed = False
    try:
        with open(os.path.join(answers_dir, "grade.txt"), encoding="utf-8") as f:
            m = re.search(r"^TASKS (\{.*\})", f.read(), re.M)
        passed = bool(m) and float(json.loads(m.group(1)).get(tid, 0)) >= 1.0
    except (OSError, ValueError):
        pass
    return call, passed


def find(setting, fam, lvl, out):
    """(call, passed, where) for rep 1 of the task on this setting: the shared folder first, then the chains."""
    tid = task_id(fam, lvl)
    pats = [os.path.join(out, setting, "%s-L%d" % (fam, lvl), "answers", "*-1")]
    for base in EXISTING:
        pats.append(os.path.join(base, setting, fam + "*", "answers", "*-1"))
    for i, pat in enumerate(pats):
        for d in sorted(glob.glob(pat)):
            call, passed = read_call(d, tid)
            if call is not None:
                return call, passed, "shared run" if i == 0 else "chain"
    return None, False, None


def missing(out):
    return [(s, fam, lvl) for s in ORDER for fam, lvl in SHARED if find(s, fam, lvl, out)[0] is None]


def run_job(job, out, timeout, log):
    setting, fam, lvl = job
    st = STAGE[setting]
    folder = os.path.join(out, setting, "%s-L%d" % (fam, lvl))
    os.makedirs(folder, exist_ok=True)
    try:
        chars = len(chain4.ladder.full_prompt(fam, lvl, 1))
    except Exception:
        chars = 0
    limit = 1.5 * chain4.ceiling_usd(st["model"], timeout) + chain4.prompt_allowance_usd(st["model"], chars)
    cmd = [sys.executable, os.path.join(chain4.SCRIPTS, "evaluate.py"), "run", "--suite", "tier4",
           "--models", st["model"], "--efforts", st["effort"], "--reps", "1", "--families", fam,
           "--levels", "%d-%d" % (lvl, lvl), "--ladder-stop", "1", "--parallel", "1", "--inner-parallel", "1",
           "--timeout", str(timeout), "--max-usd-per-run", "%.2f" % limit, "--out", folder]
    with open(folder + ".log", "a", encoding="utf-8") as lf:
        lf.write("\n$ %s\n" % " ".join(cmd))
        lf.flush()
        try:
            subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT, cwd=ROOT, timeout=timeout + 900)
        except subprocess.TimeoutExpired:
            lf.write("\nshared4: evaluate.py did not return in time\n")
    log("done %s %s" % (setting, task_id(fam, lvl)))


def cost_of(out):
    """MEASURED usd of every call under the shared folder, and the number of calls without a cost."""
    usd, unknown = 0.0, 0
    for p in glob.glob(os.path.join(out, "*", "*", "answers", "*", "calls", "*.json")):
        try:
            with open(p, encoding="utf-8") as f:
                c = json.load(f)
        except (OSError, ValueError):
            continue
        if c.get("cost_usd") is None:
            unknown += 1
        else:
            usd += float(c["cost_usd"])
    return usd, unknown


def cmd_list(args):
    for s in ORDER:
        have = [task_id(f, l) for f, l in SHARED if find(s, f, l, args.out)[0] is not None]
        print("%-14s have %d of %d" % (s, len(have), len(SHARED)))
    m = missing(args.out)
    print("missing %d calls" % len(m))
    est = sum(chain4.ceiling_usd(STAGE[s]["model"], args.timeout) for s, _f, _l in m)
    print("worst case if every missing call ran to the time limit (ESTIMATED): $%.2f" % est)


def cmd_run(args):
    jobs = missing(args.out)
    print("%d calls to make, budget $%.2f, parallel %d" % (len(jobs), args.budget_usd, args.parallel), flush=True)
    if args.dry:
        for j in jobs:
            print("  ", j)
        return 0
    lock = threading.Lock()
    inflight = {"usd": 0.0}
    stop = {"flag": False}

    def log(msg):
        with lock:
            print(msg, flush=True)

    def guarded(job):
        st = STAGE[job[0]]
        reserve = chain4.ceiling_usd(st["model"], args.timeout)
        with lock:
            spent, unknown = cost_of(args.out)
            committed = spent + inflight["usd"] + reserve
            if stop["flag"] or committed > args.budget_usd:
                stop["flag"] = True
                print("skip %s %s: budget (spent $%.2f + in flight $%.2f + ceiling $%.2f > $%.2f)" % (
                    job[0], task_id(job[1], job[2]), spent, inflight["usd"], reserve, args.budget_usd), flush=True)
                return
            inflight["usd"] += reserve
        try:
            run_job(job, args.out, args.timeout, log)
        finally:
            with lock:
                inflight["usd"] -= reserve

    with ThreadPoolExecutor(max_workers=args.parallel) as pool:
        list(pool.map(guarded, jobs))
    usd, unknown = cost_of(args.out)
    print("shared run: MEASURED $%.2f, %d call(s) without a cost" % (usd, unknown), flush=True)
    print("still missing: %d" % len(missing(args.out)), flush=True)
    return 0


def cmd_collect(args):
    rows = []
    for s in ORDER:
        st = STAGE[s]
        for fam, lvl in SHARED:
            call, passed, where = find(s, fam, lvl, args.out)
            u = (call or {}).get("usage") or {}
            rows.append({
                "setting": s, "model": st["model"].split("-")[1].capitalize(), "effort": st["effort"],
                "family": fam.upper(), "level": lvl, "task": task_id(fam, lvl),
                "passed": int(bool(passed)) if call is not None else "",
                "output_tokens": u.get("output_tokens", ""), "thinking_tokens": (call or {}).get("thinking", ""),
                "input_tokens": (u.get("input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)
                + (u.get("cache_read_input_tokens") or 0) if call is not None and u else "",
                "cost_usd": round((call or {}).get("cost_usd") or 0, 4) if call is not None else "",
                "seconds": round(((call or {}).get("duration_ms") or 0) / 1000.0) if call is not None else "",
                "outcome": (call or {}).get("subtype", "") if call is not None else "not run",
                "source": where or "",
            })
    path = os.path.join(args.out, "tokens.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    by = {}
    for r in rows:
        by.setdefault(r["task"], []).append(r)
    ok = [t for t, rs in by.items() if all(r["passed"] == 1 for r in rs) and len(rs) == len(ORDER)]
    print("wrote %s: %d rows; passed by all %d settings: %d of %d tasks %s" % (
        path, len(rows), len(ORDER), len(ok), len(SHARED), sorted(ok)))
    for t in sorted(by):
        if t not in ok:
            print("  not passed by all: %s: failed or missing on %s" % (
                t, [r["setting"] for r in by[t] if r["passed"] != 1]))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("list", "run", "collect"):
        p = sub.add_parser(name)
        p.add_argument("--out", required=True)
        p.add_argument("--timeout", type=int, default=1200)
        if name == "run":
            p.add_argument("--budget-usd", type=float, required=True)
            p.add_argument("--parallel", type=int, default=6)
            p.add_argument("--dry", action="store_true")
    args = ap.parse_args(argv)
    args.out = os.path.abspath(args.out)
    return {"list": cmd_list, "run": cmd_run, "collect": cmd_collect}[args.cmd](args) or 0


if __name__ == "__main__":
    sys.exit(main())
