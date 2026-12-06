#!/usr/bin/env python3
"""How well do models predict the number of requests a task will take?

For each of eight tasks (build.py): three models each predict the request count from the task text and
a file listing, without tools. Then Haiku (low effort) and Sonnet (medium effort) each do the task twice in
a fresh copy of the folder, and the requests actually made are counted from the session log.

  python3 run.py [--workers 4]        writes results.json; then run analyze.py
"""
import csv
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "live"))
import harness as h  # noqa: E402
import build  # noqa: E402

PREDICTORS = [("haiku", "low"), ("sonnet", "medium"), ("opus", "high")]
EXECUTORS = [("haiku", "low"), ("sonnet", "medium")]
RUNS = 2
ALLOW = ["--permission-mode", "acceptEdits", "--allowedTools", "Bash Read Edit Write Glob Grep",
         "--disallowedTools", "Agent"]
ASK = ("You are about to be given a task to do in Claude Code, working in the folder listed below. Do not do it "
       "now. Predict how many API requests it will take you to complete it correctly: one request for every turn "
       "that makes tool calls (several tool calls made in parallel in one turn count as one request), plus one "
       "for the final reply. Reply with one integer and nothing else.\n\nTASK: %s\n\nFILES (bytes, path):\n%s")


def listing(root):
    rows = []
    for d, _dirs, names in os.walk(root):
        for n in sorted(names):
            p = os.path.join(d, n)
            rows.append("%7d  %s" % (os.path.getsize(p), os.path.relpath(p, root)))
    return "\n".join(sorted(rows, key=lambda r: r.split("  ", 1)[1]))


def unittest_ok(root, extra_test=None):
    if extra_test:
        build.w(root, "tests/test_hidden_check.py", extra_test)
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=root,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return r.returncode == 0, r.stdout.decode("utf-8", "replace")[-400:]


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [[c.strip() for c in row] for row in csv.reader(f) if row]


def money(text):
    return float(re.sub(r"[^0-9.\-]", "", text) or "nan")


def check(task, root, exp, final_text, fixture):
    """(passed, detail). Each check is mechanical and uses answers the session never saw."""
    try:
        if task == "t1-count":
            return str(exp["errors"]) in re.findall(r"\d+", final_text.replace(",", "")), final_text[:80]
        if task == "t2-top-ips":
            rows = read_csv(os.path.join(root, "out", "top_ips.csv"))
            return rows[0] == ["ip", "requests"] and rows[1:] == [[ip, str(c)] for ip, c in exp["top"]], str(rows[:3])
        if task == "t3-sales":
            merged = read_csv(os.path.join(root, "out", "merged.csv"))
            top = read_csv(os.path.join(root, "out", "top_skus.csv"))[1:]
            monthly = dict((r[0][:7], money(r[1])) for r in read_csv(os.path.join(root, "out", "monthly.csv"))[1:])
            ok = len(merged) - 1 == exp["rows"]
            skus = [next((c for c in r if re.match(r"^SKU\d+$", c)), None) for r in top]  # a rank column is fine
            ok = ok and skus == [s for s, _v in exp["top10"]]
            ok = ok and all(abs(monthly.get(m, -1) - v) <= 0.005 * v for m, v in exp["months"].items())
            summary = open(os.path.join(root, "out", "summary.md"), encoding="utf-8").read().replace(",", "")
            nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", summary)]
            ok = ok and all(any(abs(n - v) <= 0.005 * v for n in nums) for v in exp["regions"].values())
            return ok, "rows %d top %s" % (len(merged) - 1, skus[:3])
        if task == "t4-bugfix":
            shutil.copy(os.path.join(fixture, "tests", "test_inv.py"), os.path.join(root, "tests", "test_inv.py"))
            return unittest_ok(root)
        if task == "t5-rename":
            left = []
            for d, _dirs, names in os.walk(root):
                for n in names:
                    if n.endswith((".py", ".md")) and "__pycache__" not in d:
                        text = open(os.path.join(d, n), encoding="utf-8").read()
                        if re.search(r"calc_total(?!_tax)", text):
                            left.append(os.path.relpath(os.path.join(d, n), root))
            ok, out = unittest_ok(root, "import unittest\nfrom shop import compute_total, calc_total_tax\n"
                                        "import shop.totals\n\n\nclass H(unittest.TestCase):\n"
                                        "    def test_names(self):\n"
                                        "        self.assertEqual(compute_total([{'price': 2, 'units': 3}]), 6)\n"
                                        "        self.assertEqual(calc_total_tax([{'price': 10, 'units': 1}], 0.5), 5)\n"
                                        "        self.assertFalse(hasattr(shop.totals, 'calc_total'))\n")
            return ok and not left, "left in %s; %s" % (left, out[-120:])
        if task == "t6-json-csv":
            rows = read_csv(os.path.join(root, "out", "users.csv"))
            return (rows[0] == ["id", "name", "email", "signup_date", "plan", "tag_count"]
                    and rows[1:] == exp["rows"]), "%d rows" % (len(rows) - 1)
        if task == "t7-readme":
            where = [p for p in (os.path.join(root, "README.md"), os.path.join(root, "tools", "README.md"))
                     if os.path.isfile(p)]  # the request does not say which folder
            text = open(where[0], encoding="utf-8").read()
            missing = [o for o in exp["options"] + exp["defaults"] if o not in text]
            return not missing and text.count("dedupe.py") >= 2, "missing %s" % missing
        if task == "t8-feature":
            r = subprocess.run([sys.executable, "-m", "wc_tool.cli", "--json", "sample.txt"], cwd=root,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            got = json.loads(r.stdout.decode("utf-8"))
            shutil.copy(os.path.join(fixture, "tests", "test_cli.py"), os.path.join(root, "tests", "test_original.py"))
            ok, out = unittest_ok(root)
            plain = subprocess.run([sys.executable, "-m", "wc_tool.cli", "sample.txt"], cwd=root,
                                   stdout=subprocess.PIPE).stdout.decode("utf-8")
            return got == exp["sample"] and ok and plain == "4 6 37 sample.txt\n", "%s %s" % (got, out[-80:])
    except Exception as e:  # a missing or malformed output is a failed task, not a harness error
        return False, "%s: %s" % (type(e).__name__, e)
    return False, "no check"


def predict(model, effort, task, fixture):
    r = h.run(ASK % (build.PROMPTS[task], listing(fixture)), tempfile.gettempdir(), model, effort,
              args=["--tools", ""], note="turns predict")
    text = ((r["result"] or {}).get("result") or "").strip()
    m = re.search(r"\d+", text)
    return {"kind": "predict", "model": model, "effort": effort, "task": task, "predicted": int(m.group()) if m else None,
            "reply": text[:60]}


def execute(model, effort, task, fixture, exp, n):
    work = tempfile.mkdtemp(prefix="tbr-turns-%s-" % task)
    try:
        root = os.path.join(work, "task")
        shutil.copytree(fixture, root)
        r = h.run(build.PROMPTS[task], root, model, effort, args=ALLOW, note="turns execute", timeout=1200)
        res = r["result"] or {}
        c = h.counter(r["session_id"]) if r["session_id"] else {"requests": None}
        passed, detail = check(task, root, exp, res.get("result") or "", fixture)
        return {"kind": "execute", "model": model, "effort": effort, "task": task, "run": n, "session": r["session_id"],
                "requests": c["requests"], "num_turns": res.get("num_turns"), "passed": passed, "detail": detail[:200],
                "tokens": c.get("total"), "effective": c.get("effective"), "cost_usd": res.get("total_cost_usd"),
                "denials": len(res.get("permission_denials") or []), "tool_calls": len(r["tools"])}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def rerun(spec):
    """--rerun task:model,task:model ...: two more runs of each pair, appended to results.json as runs 3 and 4."""
    fix = tempfile.mkdtemp(prefix="tbr-turns-fixtures-")
    expected = build.build(fix)
    path = os.path.join(HERE, "results.json")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    efforts = dict(EXECUTORS)
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = [pool.submit(execute, m, efforts[m], t, os.path.join(fix, t), expected[t], n)
                for t, m in (x.split(":") for x in spec.split(",")) for n in (3, 4)]
        data["rows"] += [j.result() for j in jobs]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    shutil.rmtree(fix, ignore_errors=True)
    print("added %d rows" % len(jobs))


def main():
    if "--rerun" in sys.argv:
        return rerun(sys.argv[sys.argv.index("--rerun") + 1])
    workers = int(sys.argv[sys.argv.index("--workers") + 1]) if "--workers" in sys.argv else 4
    fix = tempfile.mkdtemp(prefix="tbr-turns-fixtures-")
    expected = build.build(fix)
    jobs = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for task in build.PROMPTS:
            f = os.path.join(fix, task)
            for model, effort in PREDICTORS:
                jobs.append(pool.submit(predict, model, effort, task, f))
            for model, effort in EXECUTORS:
                for n in range(1, RUNS + 1):
                    jobs.append(pool.submit(execute, model, effort, task, f, expected[task], n))
        rows = []
        for j in jobs:
            try:
                rows.append(j.result())
            except Exception as e:
                rows.append({"kind": "error", "error": "%s: %s" % (type(e).__name__, e)})
            with open(os.path.join(HERE, "results.json"), "w", encoding="utf-8") as out:
                json.dump({"ran_at": h.now(), "claude_code": subprocess.run(["claude", "--version"], stdout=subprocess.PIPE)
                           .stdout.decode().strip(), "rows": rows}, out, indent=1)
    shutil.rmtree(fix, ignore_errors=True)
    print("done: %d rows" % len(rows))


if __name__ == "__main__":
    main()
