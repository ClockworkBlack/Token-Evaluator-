#!/usr/bin/env python3
"""Round 3: the seven build3.py tasks at four model/effort settings, graded against answers the sessions never see.

  python3 run3.py [--workers 5]       writes results3.json and prints the table
  python3 run3.py --table             prints the table from results3.json
  python3 run3.py --regrade           applies the current grader to the replies stored in results3.json
  python3 run3.py --tasks a,b --runs 8 --out results3_confirm.json     fresh runs of some tasks, the same number per setting
  python3 run3.py --tasks a --arms fable/low,fable/xhigh --runs 4 --out x.json     any model/effort, e.g. Fable
  python3 run3.py --tasks a --arms haiku/low,sonnet/medium --prefix "<text> " --out x.json     some settings, with text
                                                                       put in front of every prompt
"""
import csv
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
import build3  # noqa: E402

ARMS = [("haiku", "low", 3), ("haiku", "high", 2), ("sonnet", "medium", 3), ("opus", "high", 2)]
ALLOW = ["--permission-mode", "acceptEdits", "--allowedTools", "Bash Read Edit Write Glob Grep", "--disallowedTools", "Agent"]


def bare_lines(reply, pattern):
    """Lines of the reply that are nothing but an answer (after dropping markdown marks, $ and thousands commas)."""
    out = []
    for line in reply.splitlines():
        t = line.strip().strip("*`").strip().lstrip("$").rstrip(".")
        if t and re.match(pattern, t):
            out.append(t)
    return out


def the_number(reply, decimals=False):
    """The prompts ask for the number only. The answer is the line that is only a number; a reply with a comment
    before or after it still has exactly one such line. No such line, or two that differ, is not an answer."""
    found = set(x.replace(",", "") for x in bare_lines(reply, r"^-?\d[\d,]*(\.\d+)?$" if decimals else r"^\d[\d,]*$"))
    return found.pop() if len(found) == 1 else None


def grade(task, root, exp, reply):
    """(passed, what was answered, note)."""
    if task in ("trap-levels", "trap-customers", "context-port", "context-replicas"):
        got = the_number(reply)
        short = exp.get("shortcuts") or {"the one-line shortcut": exp.get("shortcut")}
        note = next((k for k, v in short.items() if got is not None and str(v) == got), "")
        return got == str(exp["answer"]), got, note
    if task == "trap-revenue":
        got = the_number(reply, True)
        ok = got is not None and abs(float(got) - float(exp["answer"])) < 0.005
        note = next((k for k, v in exp["shortcuts"].items() if got is not None and abs(float(got) - float(v)) < 0.005), "")
        if got is not None and not ok and not note and abs(float(got) - float(exp["answer"])) < 1:
            note = "right rows, cents lost"
        return ok, got, note
    if task == "context-timeouts":
        names = "(?:%s)" % "|".join(build3.SERVICES)
        lists = set(tuple(sorted(set(re.findall(names, x.lower())))) for x in bare_lines(reply, r"(?i)^%s(\s*,\s*%s)*$" % (names, names)))
        got = list(lists.pop()) if len(lists) == 1 else []
        note = next((k for k, v in exp["shortcuts"].items() if v == got), "")
        return got == exp["answer"], ",".join(got), note
    if task == "pipeline":
        try:
            with open(os.path.join(root, "out", "monthly_segments.csv"), newline="", encoding="utf-8-sig") as f:
                rows = [[c.strip() for c in r] for r in csv.reader(f) if r]
        except OSError:
            return False, "no output file", ""
        want = dict(((r[0], r[1]), (float(r[2]), r[3])) for r in exp["rows"])
        try:
            have = dict(((r[0], r[1]), (float(r[2]), r[3])) for r in rows[1:])
        except (ValueError, IndexError):
            return False, "unreadable output", ""
        same = sum(1 for k, v in want.items() if k in have and abs(have[k][0] - v[0]) < 0.011 and have[k][1] == v[1])
        ok = rows[0] == ["month", "segment", "total_usd", "transactions"] and set(have) == set(want) and same == len(want)
        ordered = [r[:2] for r in rows[1:]] == sorted(r[:2] for r in rows[1:])
        return ok and ordered, "%d of %d groups right" % (same, len(want)), "" if ordered else "not sorted"
    return False, None, "no grader"


PREFIX = ""


def one(task, model, effort, n, fixture, exp):
    work = tempfile.mkdtemp(prefix="tbr-r3-")
    try:
        root = os.path.join(work, "task")
        shutil.copytree(fixture, root)
        r = h.run(PREFIX + build3.PROMPTS[task], root, model, effort, args=ALLOW, note="tier round 3", timeout=1500)
        res = r["result"] or {}
        reply = res.get("result") or ""
        passed, got, note = grade(task, root, exp, reply)
        c = h.counter(r["session_id"]) if r["session_id"] else {}
        return {"task": task, "model": model, "effort": effort, "run": n, "passed": passed, "answered": got, "note": note,
                "requests": c.get("requests"), "weighted": c.get("effective"), "cost_usd": res.get("total_cost_usd"),
                "efforts_in_log": c.get("efforts"), "session": r["session_id"], "reply": reply[:600]}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def table(rows, expected=None):
    tasks = [t for t in build3.PROMPTS if any(r["task"] == t for r in rows)]
    arms = [(m, e) for m, e, _n in ARMS if any((r["model"], r["effort"]) == (m, e) for r in rows)]
    arms += sorted(set((r["model"], r["effort"]) for r in rows) - set(arms))      # any other setting, e.g. fable/xhigh
    print("%-18s %s" % ("task", "  ".join("%-14s" % ("%s/%s" % a) for a in arms)))
    for t in tasks:
        cells = []
        for m, e in arms:
            mine = [r for r in rows if r["task"] == t and r["model"] == m and r["effort"] == e]
            cells.append("%-14s" % ("%d of %d" % (sum(r["passed"] for r in mine), len(mine))))
        print("%-18s %s" % (t, "  ".join(cells)))
    print("%-18s %s" % ("ALL", "  ".join("%-14s" % ("%d of %d" % (
        sum(r["passed"] for r in rows if (r["model"], r["effort"]) == a), sum(1 for r in rows if (r["model"], r["effort"]) == a)))
        for a in arms)))
    print("\nwrong answers:")
    for r in rows:
        if not r["passed"]:
            print("  %-17s %s/%s run %d: answered %s%s" % (r["task"], r["model"], r["effort"], r["run"], r["answered"],
                                                          " (= %s)" % r["note"] if r["note"] else ""))
    print("\ncost at list price: " + ", ".join("%s/%s $%.2f" % (a[0], a[1], sum(r["cost_usd"] or 0 for r in rows if (r["model"], r["effort"]) == a)) for a in arms))


def main():
    opt = lambda name, default: sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default
    path = os.path.join(HERE, opt("--out", "results3.json"))
    tasks = opt("--tasks", ",".join(build3.PROMPTS)).split(",")
    only = opt("--arms", "")
    known = dict(("%s/%s" % (m, e), k) for m, e, k in ARMS)
    # --arms may name any model/effort, e.g. fable/xhigh; one not in ARMS runs --runs times (default 3)
    arms = [(a.split("/")[0], a.split("/")[1], int(opt("--runs", known.get(a, 3)))) for a in only.split(",")] if only \
        else [(m, e, int(opt("--runs", k))) for m, e, k in ARMS]
    global PREFIX
    PREFIX = opt("--prefix", "")
    if "--table" in sys.argv:
        return table(json.load(open(path, encoding="utf-8"))["rows"])
    if "--regrade" in sys.argv:      # apply the current grader to the stored replies (the pipeline grade reads files, so it stays)
        data = json.load(open(path, encoding="utf-8"))
        fix = tempfile.mkdtemp(prefix="tbr-r3-fixtures-")
        expected = build3.build(fix)
        shutil.rmtree(fix, ignore_errors=True)
        for k, v in data["expected"].items():
            assert expected[k]["answer"] == v["answer"], k
        changed = []
        for r in data["rows"]:
            if r["task"] == "pipeline":
                continue
            r.setdefault("first_grade", r["passed"])       # what the grader of the original run said
            new = grade(r["task"], "", expected[r["task"]], r["reply"])
            if new[0] != r["first_grade"]:
                changed.append("%s %s/%s run %d: %s -> %s" % (r["task"], r["model"], r["effort"], r["run"], r["first_grade"], new[0]))
            r["passed"], r["answered"], r["note"] = new
        data["expected"] = dict((k, v) for k, v in expected.items() if k != "pipeline")
        data["regraded"] = {"at": h.now(), "why": "the first grader read the last number or line of a reply; replies that added "
                            "a comment were misgraded both ways (right answers marked wrong, wrong answers marked right; listed below). "
                            "The answer is now the one line of the reply that is only a number or only a list of names.",
                            "changed": changed}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        print("regraded; changed:\n  " + "\n  ".join(changed))
        return table(data["rows"])
    workers = int(opt("--workers", 5))
    fix = tempfile.mkdtemp(prefix="tbr-r3-fixtures-")
    expected = build3.build(fix)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = [pool.submit(one, t, m, e, n, os.path.join(fix, t), expected[t])
                for t in tasks for m, e, k in arms for n in range(1, k + 1)]
        rows = []
        for j in jobs:
            rows.append(j.result())
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"ran_at": h.now(), "claude_code": subprocess.run(["claude", "--version"], stdout=subprocess.PIPE)
                           .stdout.decode().strip(), "prompt_prefix": PREFIX,
                           "expected": dict((k, v) for k, v in expected.items() if k != "pipeline"),
                           "rows": rows}, f, indent=1)
    shutil.rmtree(fix, ignore_errors=True)
    table(rows)


if __name__ == "__main__":
    main()
