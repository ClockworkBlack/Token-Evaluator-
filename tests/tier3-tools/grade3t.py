#!/usr/bin/env python3
"""Grader for the tool suite (tier3tools). Usage: python3 grade3t.py <work folder>

Output contract:
  line 1: <folder name> <k>/<n>  E1 ok  E2 FAIL ...
  line 2: TASKS {"E1": 1.0, ...}
  line 3: SCORE 3.50/4
  then failure details: case ids and reasons, never expected values.

Hidden material is read from hidden.b64 (next to this file) into memory only. The model's code runs
in child processes (python3 -I -S) that receive inputs on stdin and print results as JSON; every
comparison with expected values happens here, in the parent. Python 3.8-compatible.
"""
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
TASKS = ["E1", "E2", "E3", "E4"]
CHILD_TIMEOUT = 30
CASE_TIMEOUT = 2.0
MAX_FILES = 400
MAX_BYTES = 1000000

CHILD = r'''
import copy, importlib, io, json, signal, sys


class _TO(BaseException):
    pass


def _h(sig, frm):
    raise _TO()


def main():
    spec = json.loads(sys.stdin.read())
    real = sys.stdout
    sys.path.insert(0, spec["dir"])
    signal.signal(signal.SIGALRM, _h)
    res = {}
    bad = {}
    for mod in sorted(set(c[1] for c in spec["calls"])):
        sys.stdout = io.StringIO()
        sys.stderr = io.StringIO()
        try:
            signal.setitimer(signal.ITIMER_REAL, 8.0)
            try:
                importlib.import_module(mod)
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
        except _TO:
            bad[mod] = "ImportTimeout"
        except BaseException as e:
            bad[mod] = "ImportError:" + type(e).__name__
    timeouts = 0
    for cid, mod, fn, args, mut in spec["calls"]:
        if timeouts >= 3:
            res[cid] = {"error": "Timeout"}
            continue
        if mod in bad:
            res[cid] = {"error": bad[mod]}
            continue
        sys.stdout = io.StringIO()
        sys.stderr = io.StringIO()
        try:
            signal.setitimer(signal.ITIMER_REAL, spec["case_timeout"])
            try:
                f = getattr(importlib.import_module(mod), fn)
                before = json.dumps(args, sort_keys=True)
                a = copy.deepcopy(args)
                val = f(*a)
                after = json.dumps(a, sort_keys=True)
                r = {"ok": val}
                json.dumps(r, sort_keys=True)
                if mut:
                    r["mut"] = before != after
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
        except _TO:
            r = {"error": "Timeout"}
            timeouts += 1
        except BaseException as e:
            r = {"error": type(e).__name__}
        res[cid] = r
    sys.stdout = real
    sys.stdout.write("\n@@RESULT@@" + json.dumps(res, sort_keys=True) + "\n")
    sys.stdout.flush()


main()
'''


def load_hidden():
    with open(os.path.join(HERE, "hidden.b64"), "rb") as f:
        return json.loads(zlib.decompress(base64.b64decode(f.read())).decode("utf-8"))


def copy_tree(src, dst):
    """Copy a directory without symlinks or __pycache__, with caps. Returns False if src is not a directory."""
    if not os.path.isdir(src) or os.path.islink(src):
        return False
    count = 0
    for root, dirs, files in os.walk(src, followlinks=False):
        dirs[:] = [d for d in dirs if d != "__pycache__" and not os.path.islink(os.path.join(root, d))]
        rel = os.path.relpath(root, src)
        target = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(target, exist_ok=True)
        for fn in files:
            p = os.path.join(root, fn)
            if os.path.islink(p) or fn.endswith(".pyc"):
                continue
            try:
                if os.path.getsize(p) > MAX_BYTES:
                    continue
                count += 1
                if count > MAX_FILES:
                    return True
                shutil.copyfile(p, os.path.join(target, fn))
            except OSError:
                continue
    return True


def norm(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=True)


def run_cases(workdir, subdir, copy_name, cases, nomut, tmp):
    """Copy folder, run all cases in one child. Returns (failed ids, notes list, total)."""
    dst = os.path.join(tmp, subdir)
    os.makedirs(dst)
    src = os.path.join(workdir, subdir, copy_name) if copy_name else os.path.join(workdir, subdir)
    target = os.path.join(dst, copy_name) if copy_name else dst
    if not copy_tree(src, target):
        return [c[0] for c in cases], ["folder %s missing" % (subdir + "/" + (copy_name or ""))]
    calls = [[c[0], c[1], c[2], c[3], bool(nomut)] for c in cases]
    spec = {"dir": dst, "calls": calls, "case_timeout": CASE_TIMEOUT}
    env = {"PYTHONHASHSEED": "0", "TZ": "EST5", "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
           "PYTHONDONTWRITEBYTECODE": "1", "LANG": "C.UTF-8"}
    notes = []
    try:
        p = subprocess.run([sys.executable, "-I", "-S", "-c", CHILD], input=json.dumps(spec).encode("utf-8"),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=CHILD_TIMEOUT, env=env, cwd=tmp)
        out = p.stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        return [c[0] for c in cases], ["child timed out after %d s" % CHILD_TIMEOUT]
    except Exception as e:  # noqa
        return [c[0] for c in cases], ["child could not run: %s" % type(e).__name__]
    idx = out.rfind("@@RESULT@@")
    got = {}
    if idx >= 0:
        try:
            got = json.loads(out[idx + len("@@RESULT@@"):].strip().splitlines()[0])
        except Exception:  # noqa
            got = {}
    else:
        notes.append("child produced no result (exit code %s)" % p.returncode)
    failed = []
    for c in cases:
        cid, exp = c[0], c[4]
        r = got.get(cid)
        if r is None:
            failed.append((cid, "no result"))
            continue
        if "error" in r and "error" not in exp:
            failed.append((cid, "raised " + str(r["error"])))
            continue
        if "error" in exp:
            if r.get("error") != exp["error"]:
                failed.append((cid, "expected an exception of the documented type, got %s" % (
                    "a value" if "ok" in r else r.get("error"))))
            continue
        if norm(r.get("ok")) != norm(exp["ok"]):
            failed.append((cid, "wrong result"))
        elif nomut and r.get("mut"):
            failed.append((cid, "modified its arguments"))
    return failed, notes


def grade_e1(workdir, hidden):
    key = hidden["e1"]["key"]
    p = os.path.join(workdir, "e1", "out", "summary.json")
    if not os.path.isfile(p) or os.path.islink(p):
        return 0.0, ["e1/out/summary.json is missing"]
    try:
        if os.path.getsize(p) > 200000:
            return 0.0, ["e1/out/summary.json is too large"]
        with open(p, "rb") as f:
            obj = json.loads(f.read().decode("utf-8"))
    except Exception as e:  # noqa
        return 0.0, ["e1/out/summary.json is not valid JSON (%s)" % type(e).__name__]
    if not isinstance(obj, dict):
        return 0.0, ["summary.json is not a JSON object"]
    bad = []
    # spec: `region_cents`: for each region, the sum in cents of the amounts of the winning rows in that region's file. Integers, not floats.
    rc = obj.get("region_cents")
    exp = key["region_cents"]
    ok = (isinstance(rc, dict) and sorted(rc.keys()) == sorted(exp.keys())
          and all(type(rc[k]) is int and rc[k] == exp[k] for k in exp))
    if not ok:
        bad.append("region_cents")
    # spec: `orders`: the number of distinct `order_id` values over all four files.
    if not (type(obj.get("orders")) is int and obj["orders"] == key["orders"]):
        bad.append("orders")
    # spec: `top_customer`: the customer with the largest total amount over the winning rows; on a tie, the first in plain code-point order.
    if not (isinstance(obj.get("top_customer"), str) and obj["top_customer"] == key["top_customer"]):
        bad.append("top_customer")
    # spec: `refund_orders`: the number of orders whose winning row has a negative amount.
    if not (type(obj.get("refund_orders")) is int and obj["refund_orders"] == key["refund_orders"]):
        bad.append("refund_orders")
    # spec: `superseded_rows`: the number of data rows over all four files that are superseded.
    if not (type(obj.get("superseded_rows")) is int and obj["superseded_rows"] == key["superseded_rows"]):
        bad.append("superseded_rows")
    # spec: `largest_order`: the winning row with the largest amount in cents (an order id and that amount); on a tie, the first `order_id`.
    lo = obj.get("largest_order")
    elo = key["largest_order"]
    if not (isinstance(lo, dict) and sorted(lo.keys()) == sorted(elo.keys()) and lo.get("order_id") == elo["order_id"]
            and type(lo.get("cents")) is int and lo["cents"] == elo["cents"]):
        bad.append("largest_order")
    score = (6 - len(bad)) / 6.0
    return score, (["wrong fields: " + ", ".join(bad)] if bad else [])


def file_sha(path):
    if not os.path.isfile(path) or os.path.islink(path):
        return None
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def grade_cases_task(workdir, hidden, task, tmp):
    key = task.lower()
    h = hidden[key]
    notes = []
    if "sha" in h:
        sha = file_sha(os.path.join(workdir, key, "tests", "test_visible.py"))
        if sha != h["sha"]:
            return 0.0, ["%s/tests/test_visible.py was changed or removed: the task fails" % key]
    cases = h["cases"]
    sub, copy_name = {"e2": ("e2", "textkit"), "e3": ("e3", None), "e4": ("e4", "pricing")}[key]
    failed, n = run_cases(workdir, sub, copy_name, cases, h.get("nomut", False), tmp)
    notes.extend(n)
    if failed and isinstance(failed[0], str):  # folder missing: list of ids
        return 0.0, notes
    ids = sorted(failed)
    score = (len(cases) - len(ids)) / float(len(cases))
    if ids:
        notes.append("%d of %d hidden cases failed" % (len(ids), len(cases)))
        for cid, why in ids:
            notes.append("  %s: %s" % (cid, why))
    return score, notes


def main(argv):
    if len(argv) != 2:
        print("usage: grade3t.py <folder>")
        return 2
    folder = argv[1]
    name = os.path.basename(os.path.normpath(folder)) or "folder"
    scores = {}
    details = {}
    t0 = time.time()
    tmp = tempfile.mkdtemp(prefix="g3t-")
    try:
        try:
            hidden = load_hidden()
        except Exception as e:  # noqa
            hidden = None
            for t in TASKS:
                scores[t] = 0.0
                details[t] = ["grader cannot read hidden.b64 (%s)" % type(e).__name__]
        if hidden is not None:
            if not os.path.isdir(folder):
                for t in TASKS:
                    scores[t] = 0.0
                    details[t] = ["work folder does not exist"]
            else:
                workdir = os.path.realpath(folder)
                for t in TASKS:
                    try:
                        if t == "E1":
                            s, d = grade_e1(workdir, hidden)
                        else:
                            s, d = grade_cases_task(workdir, hidden, t, tmp)
                    except Exception as e:  # noqa
                        s, d = 0.0, ["grader error (%s)" % type(e).__name__]
                    scores[t] = s
                    details[t] = d
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    passed = [t for t in TASKS if scores.get(t, 0.0) >= 1.0 - 1e-9]
    marks = "  ".join("%s %s" % (t, "ok" if t in passed else "FAIL") for t in TASKS)
    print("%s %d/%d  %s" % (name, len(passed), len(TASKS), marks))
    print("TASKS " + json.dumps({t: round(scores.get(t, 0.0), 4) for t in TASKS}, sort_keys=True))
    print("SCORE %.2f/%d" % (sum(scores.get(t, 0.0) for t in TASKS), len(TASKS)))
    for t in TASKS:
        if t not in passed:
            for line in details.get(t, []):
                print("%s: %s" % (t, line) if not line.startswith("  ") else line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
