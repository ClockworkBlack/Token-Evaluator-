#!/usr/bin/env python3
"""Development probe for the tier4 ladder: a few direct model calls on chosen families and levels, graded at once.

  python3 probe4.py --model claude-haiku-5-5 --effort low [--families trace,count] [--levels 1-8] [--reps 1-2]
                    [--parallel 8] [--timeout 900] [--out DIR]

For measured difficulty while a family is being tuned. The full matrix runs through `evaluate.py run --suite tier4`.
Writes DIR/probe.jsonl (one line per call: pass, reason, cost, tokens, seconds) and DIR/replies/. Never run with Max effort
or with Fable unless the user asked for it.
"""
import argparse
import concurrent.futures as cf
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "skill", "token-budget-runner", "scripts"))
import evaluate as ev  # noqa: E402
import ladder  # noqa: E402


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True), p.add_argument("--effort", required=True)
    p.add_argument("--families"), p.add_argument("--levels", default="1-8"), p.add_argument("--reps", default="1")
    p.add_argument("--parallel", type=int, default=8), p.add_argument("--timeout", type=int, default=900)
    p.add_argument("--out")
    a = p.parse_args(argv)
    if a.effort == "max":
        raise SystemExit("Max effort is excluded by a standing user decision.")
    fams = [x.strip() for x in a.families.split(",")] if a.families else None
    levels = ladder.parse_range(a.levels, range(1, ladder.LEVELS + 1))
    out = a.out or os.path.join(ev.evals_dir(), "probe4-" + time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(os.path.join(out, "replies"), exist_ok=True)
    tasks = [t for rep in ladder.parse_range(a.reps, (1,)) for t in ladder.task_list(str(rep), fams, levels)]
    lock, rows = threading.Lock(), []

    def one(t):
        work = tempfile.mkdtemp(prefix="tbr-eval-")
        t0, reply, err, r = time.time(), "", None, {}
        try:
            text, _rc = ev.cli_runner(t["prompt"], a.model, a.effort, work, a.timeout)
            r = ev.parse_cli_json(text, a.model)
            reply, err = r.get("result") or "", r.get("error")
        except subprocess.TimeoutExpired:
            err = "timeout"
        except Exception as e:
            err = str(e)[:200]
        finally:
            shutil.rmtree(work, ignore_errors=True)
        ok, why = ladder.grade_reply(t["family"], t["level"], t["rep"], reply)
        row = {"id": t["id"], "family": t["family"], "level": t["level"], "rep": t["rep"], "model": a.model,
               "effort": a.effort, "pass": bool(ok), "why": why, "error": err, "cost_usd": r.get("cost_usd"),
               "output_tokens": (r.get("usage") or {}).get("output_tokens"), "thinking": r.get("thinking"),
               "seconds": round(time.time() - t0, 1), "actual_model": r.get("actual_model")}
        with lock:
            rows.append(row)
            with open(os.path.join(out, "probe.jsonl"), "a") as f:
                f.write(json.dumps(row) + "\n")
            with open(os.path.join(out, "replies", "%s-r%s.txt" % (t["id"], t["rep"])), "w") as f:
                f.write(reply)
            print("  %-10s rep %s  %-4s %6.0fs  $%.4f  out %s  %s" % (
                t["id"], t["rep"], "PASS" if ok else "FAIL", row["seconds"], row["cost_usd"] or 0,
                row["output_tokens"], "" if ok else (err or why)), flush=True)

    with cf.ThreadPoolExecutor(max_workers=max(1, a.parallel)) as ex:
        list(ex.map(one, tasks))
    print("\n%s %s: passes per level (reps %s)" % (a.model, a.effort, a.reps))
    for f in (fams or ladder.available()):
        per = {}
        for row in rows:
            if row["family"] == f:
                k, n = per.get(row["level"], (0, 0))
                per[row["level"]] = (k + (1 if row["pass"] else 0), n + 1)
        if per:
            print("  %-7s %s   horizon L%d" % (f, " ".join("L%d %d/%d" % (lv, per[lv][0], per[lv][1]) for lv in sorted(per)),
                                               ladder.horizon_of(per)))
    cost = sum(row["cost_usd"] or 0 for row in rows)
    print("calls %d, errors %d, list price $%.3f (MEASURED), records in %s" % (
        len(rows), sum(1 for row in rows if row["error"]), cost, out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
