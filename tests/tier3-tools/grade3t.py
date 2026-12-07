#!/usr/bin/env python3
"""Grader for the tool suite (tier3tools). Usage: python3 grade3t.py <work folder>

Output contract:
  line 1: <folder name> <k>/<n>  E1 ok  E2 FAIL ...
  line 2: TASKS {"E1": 1.0, ...}
  line 3: SCORE 3.50/4
  then failure details: case ids and reasons, never expected values.

Hidden material is read from hidden.b64 (next to this file) into memory only. The model's code runs in
child processes (python3 -I -S, scrubbed environment, TZ=EST5) that receive inputs on stdin and print
results as JSON; every comparison with expected values happens here, in the parent. Large E3 inputs are
generated here from a seed and checked by digest. Python 3.8-compatible.
"""
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
TASKS = ["E1", "E2", "E3", "E4"]
CHILD_TIMEOUT = 40
CASE_TIMEOUT = 2.0
BIG_TIMEOUT = 10.0
MAX_FILES = 400
MAX_BYTES = 2000000

CHILD = r'''
import copy, hashlib, importlib, io, json, signal, sys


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
    for mod in sorted(set(c["mod"] for c in spec["calls"])):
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
    for c in spec["calls"]:
        cid = c["id"]
        if timeouts >= 3:
            res[cid] = {"error": "Timeout"}
            continue
        if c["mod"] in bad:
            res[cid] = {"error": bad[c["mod"]]}
            continue
        sys.stdout = io.StringIO()
        sys.stderr = io.StringIO()
        args = c["args"]
        if c.get("in") == "hex":
            args = [bytes.fromhex(args[0])] + list(args[1:])
        try:
            before = json.dumps(args, sort_keys=True) if c.get("mut") else None
            a = copy.deepcopy(args) if c.get("mut") else args
            f = getattr(importlib.import_module(c["mod"]), c["fn"])
            signal.setitimer(signal.ITIMER_REAL, c.get("timeout", 2.0))
            try:
                val = f(*a)
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
            out = c.get("out")
            if out == "hex":
                if not isinstance(val, (bytes, bytearray)):
                    raise TypeError("not bytes")
                val = bytes(val).hex()
            elif out == "digest":
                val = hashlib.sha256(json.dumps(val, separators=(",", ":")).encode("utf-8")).hexdigest()
            r = {"ok": val}
            json.dumps(r, sort_keys=True)
            if c.get("mut"):
                r["mut"] = before != json.dumps(a, sort_keys=True)
        except _TO:
            r = {"error": "Timeout"}
            timeouts += 1
        except RecursionError:
            r = {"error": "RecursionError"}
        except ValueError:
            r = {"error": "ValueError"}
        except BaseException as e:
            r = {"error": type(e).__name__}
        res[cid] = r
    sys.stdout = real
    sys.stdout.write("\n@@RESULT@@" + json.dumps(res) + "\n")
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


def norm(x, ordered=False):
    return json.dumps(x, sort_keys=not ordered, ensure_ascii=True)


def run_child(codedir, calls, tmp, timeout):
    """Run calls in one child. Returns (results dict, notes)."""
    spec = {"dir": codedir, "calls": calls}
    env = {"PYTHONHASHSEED": "0", "TZ": "EST5", "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
           "PYTHONDONTWRITEBYTECODE": "1", "LANG": "C.UTF-8"}
    try:
        p = subprocess.run([sys.executable, "-I", "-S", "-c", CHILD], input=json.dumps(spec).encode("utf-8"),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, env=env, cwd=tmp)
        out = p.stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        return {}, ["child timed out after %d s" % timeout]
    except Exception as e:  # noqa
        return {}, ["child could not run: %s" % type(e).__name__]
    idx = out.rfind("@@RESULT@@")
    if idx < 0:
        return {}, ["child produced no result (exit code %s)" % p.returncode]
    try:
        return json.loads(out[idx + len("@@RESULT@@"):].strip().splitlines()[0]), []
    except Exception:  # noqa
        return {}, ["child result unreadable"]


def compare(cases, got, ordered=False):
    """cases: list of dicts with id and exp. Returns list of (id, reason). ordered: dict key order counts."""
    failed = []
    for c in cases:
        cid, exp = c["id"], c["exp"]
        r = got.get(cid)
        if r is None:
            failed.append((cid, "no result"))
        elif "error" in exp:
            if r.get("error") != exp["error"]:
                failed.append((cid, "expected an exception of the documented type, got %s" % (
                    "a value" if "ok" in r else r.get("error"))))
        elif "error" in r:
            failed.append((cid, "raised " + str(r["error"])))
        elif norm(r.get("ok"), ordered) != norm(exp["ok"], ordered):
            failed.append((cid, "wrong result"))
        elif r.get("mut"):
            failed.append((cid, "modified its arguments"))
    return failed


def score_cases(n, failed, notes):
    score = (n - len(failed)) / float(n)
    if failed:
        notes.append("%d of %d hidden cases failed" % (len(failed), n))
        for cid, why in sorted(failed):
            notes.append("  %s: %s" % (cid, why))
    return score, notes


def file_sha(path):
    if not os.path.isfile(path) or os.path.islink(path):
        return None
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _calls(cases, mod, extra=None):
    out = []
    for c in cases:
        d = {"id": c["id"], "mod": mod, "fn": c["fn"], "args": c["args"], "timeout": CASE_TIMEOUT}
        d.update(c.get("opts", {}))
        if extra:
            d.update(extra)
        out.append(d)
    return out


def grade_e1(workdir, h, tmp):
    # spec: Write `rcodec.py` in this folder (importable as `from rcodec import decode, encode` from inside it)
    dst = os.path.join(tmp, "e1")
    src = os.path.join(workdir, "e1")
    if not os.path.isfile(os.path.join(src, "rcodec.py")) or not copy_tree(src, dst):
        return 0.0, ["e1/rcodec.py is missing"]
    cases = h["cases"]
    got, notes = run_child(dst, _calls(cases, "rcodec"), tmp, CHILD_TIMEOUT)
    # spec: dict keys keep the order they have in the file.
    return score_cases(len(cases), compare(cases, got, ordered=True), notes)


def grade_e2(workdir, h, tmp):
    # spec: Do not change `e2/tests/test_visible.py` (TASKS.md rule)
    if file_sha(os.path.join(workdir, "e2", "tests", "test_visible.py")) != h["sha"]:
        return 0.0, ["e2/tests/test_visible.py was changed or removed: the task fails"]
    dst = os.path.join(tmp, "e2")
    os.makedirs(dst)
    if not copy_tree(os.path.join(workdir, "e2", "paykit"), os.path.join(dst, "paykit")):
        return 0.0, ["e2/paykit is missing"]
    cases = h["cases"]
    # spec: Functions never modify their arguments.
    got, notes = run_child(dst, _calls(cases, "paykit", {"mut": True}), tmp, CHILD_TIMEOUT)
    return score_cases(len(cases), compare(cases, got), notes)


def e3_big_input(spec):
    """Build (jobs, workers, age_step) for a big E3 case from a spec dict. Pure integer PRNG (splitmix64)."""
    state = [spec["seed"] * 0x9E3779B97F4A7C15 & 0xFFFFFFFFFFFFFFFF]

    def rnd(n):
        state[0] = (state[0] + 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF
        z = state[0]
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF
        z ^= z >> 31
        return z % n

    n = spec["n"]
    kind = spec["kind"]
    jobs = []
    if kind == "flood":
        # many jobs submitted early, few workers: a huge waiting set, aging matters
        for i in range(n):
            deps = []
            if i > 10 and rnd(10) == 0:
                deps = ["j%d" % rnd(i) for _ in range(1 + rnd(3))]
            f = 1 if rnd(20) == 0 else 0
            jobs.append({"id": "j%d" % i, "submit": rnd(n // 50 + 1), "duration": 1 + rnd(400), "priority": rnd(11) - 5,
                         "deps": deps, "fails": f + (1 if rnd(50) == 0 else 0), "retries": rnd(3)})
    elif kind == "chain":
        half = n // 2
        order = list(range(half))
        for k in range(half - 1, 0, -1):  # Fisher-Yates
            r = rnd(k + 1)
            order[k], order[r] = order[r], order[k]
        for k in order:
            deps = [] if k == 0 else ["c%d" % (k - 1)]
            if k > 1 and rnd(4) == 0:
                deps.append("c%d" % (k - 1))
            jobs.append({"id": "c%d" % k, "submit": rnd(1000), "duration": 1 + rnd(3), "priority": rnd(5),
                         "deps": deps, "fails": 0})
        for i in range(n - half):
            jobs.append({"id": "f%d" % i, "submit": rnd(10 ** 6), "duration": 1 + rnd(10 ** 5), "priority": rnd(7) - 3,
                         "deps": [], "fails": rnd(2), "retries": rnd(2)})
    elif kind == "groups":
        # a few groups with tiny limits and tens of thousands of waiting jobs each, retries with backoff, dependencies
        limits = {"g0": 1, "g1": 1, "g2": 3, "g3": 8}
        for i in range(n):
            deps = []
            if i > 20 and rnd(8) == 0:
                deps = ["k%d" % rnd(i) for _ in range(1 + rnd(2))]
            job = {"id": "k%d" % i, "submit": rnd(n // 100 + 1), "duration": 1 + rnd(50), "priority": rnd(21) - 10,
                   "deps": deps, "fails": 1 if rnd(10) == 0 else 0, "retries": rnd(2), "backoff": rnd(5)}
            r = rnd(10)
            if r < 7:
                job["group"] = "g%d" % rnd(4)
            jobs.append(job)
        return [jobs, spec["workers"], spec["age"], limits]
    else:  # dag with huge times, failures and cancellation cascades
        for i in range(n):
            deps = []
            if i > 0:
                for _ in range(rnd(5)):
                    deps.append("d%d" % (i - 1 - rnd(min(i, 2000))))
            dead = rnd(400) == 0
            jobs.append({"id": "d%d" % i, "submit": rnd(10 ** 12), "duration": 1 + rnd(10 ** 9), "priority": rnd(1000) - 500,
                         "deps": deps, "fails": 3 if dead else (1 if rnd(15) == 0 else 0), "retries": 1})
        # shuffle so that list order is not dependency order
        for k in range(n - 1, 0, -1):
            r = rnd(k + 1)
            jobs[k], jobs[r] = jobs[r], jobs[k]
    return [jobs, spec["workers"], spec["age"]]


def grade_e3(workdir, h, tmp):
    # spec: Implement `simulate(jobs, workers, age_step)` in `jobsim.py` (a stub now), importable as `from jobsim import simulate`
    dst = os.path.join(tmp, "e3")
    if not copy_tree(os.path.join(workdir, "e3"), dst):
        return 0.0, ["e3/ is missing"]
    small = h["cases"]
    # spec: It returns the list of events described below and never modifies its arguments.
    got, notes = run_child(dst, _calls(small, "jobsim", {"mut": True}), tmp, CHILD_TIMEOUT)
    failed = compare(small, got)
    n = len(small)
    for b in h["big"]:
        n += 1
        # spec: Each call must return within 10 seconds on the grading machine
        call = {"id": b["id"], "mod": "jobsim", "fn": "simulate", "args": e3_big_input(b["spec"]),
                "timeout": BIG_TIMEOUT, "out": "digest"}
        g, nn = run_child(dst, [call], tmp, CHILD_TIMEOUT)
        notes.extend("%s: %s" % (b["id"], x) for x in nn)
        failed.extend(compare([{"id": b["id"], "exp": {"ok": b["digest"]}}], g))
    return score_cases(n, failed, notes)


def _read_json(path, label):
    if not os.path.isfile(path) or os.path.islink(path):
        return None, "%s is missing" % label
    try:
        if os.path.getsize(path) > MAX_BYTES:
            return None, "%s is too large" % label
        with open(path, "rb") as f:
            return json.loads(f.read().decode("utf-8")), None
    except Exception as e:  # noqa
        return None, "%s is not valid JSON (%s)" % (label, type(e).__name__)


def _ints_equal(a, b):
    """Exact JSON equality where ints must be ints (not bools or floats)."""
    if isinstance(b, bool) or isinstance(a, bool):
        return a is b
    if isinstance(b, int):
        return type(a) is int and a == b
    if isinstance(b, dict):
        return isinstance(a, dict) and sorted(a) == sorted(b) and all(_ints_equal(a[k], b[k]) for k in b)
    if isinstance(b, list):
        return isinstance(a, list) and len(a) == len(b) and all(_ints_equal(x, y) for x, y in zip(a, b))
    return type(a) is type(b) and a == b


def grade_e4(workdir, h, tmp):
    key = h["key"]
    q, err1 = _read_json(os.path.join(workdir, "e4", "out", "quarantine.json"), "e4/out/quarantine.json")
    s, err2 = _read_json(os.path.join(workdir, "e4", "out", "summary.json"), "e4/out/summary.json")
    bad = []
    notes = [e for e in (err1, err2) if e]
    # spec: `out/quarantine.json`: a JSON object with one entry per quarantined data line.
    if not (isinstance(q, dict) and _ints_equal(q, key["quarantine"])):
        bad.append("quarantine.json")
    s = s if isinstance(s, dict) else {}
    # spec: `accepted`: the number of accepted data lines.
    if not _ints_equal(s.get("accepted"), key["summary"]["accepted"]):
        bad.append("accepted")
    # spec: `by_rule`: the number of quarantined data lines per rule (all seven keys, 0 when none).
    if not _ints_equal(s.get("by_rule"), key["summary"]["by_rule"]):
        bad.append("by_rule")
    # spec: `devices`: one entry per device that has at least one accepted line, keyed by its id as written in `devices.csv`.
    if not _ints_equal(s.get("devices"), key["summary"]["devices"]):
        bad.append("devices")
    if isinstance(s, dict) and s and sorted(s) != ["accepted", "by_rule", "devices"]:
        notes.append("summary.json keys are not exactly accepted, by_rule, devices")
    if bad:
        notes.append("wrong: " + ", ".join(bad))
    return (4 - len(bad)) / 4.0, notes


GRADERS = {"E1": grade_e1, "E2": grade_e2, "E3": grade_e3, "E4": grade_e4}


def main(argv):
    if len(argv) != 2:
        print("usage: grade3t.py <folder>")
        return 2
    folder = argv[1]
    name = os.path.basename(os.path.normpath(folder)) or "folder"
    scores = {}
    details = {}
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
                    sub = os.path.join(tmp, t.lower())
                    os.makedirs(sub)
                    try:
                        s, d = GRADERS[t](workdir, hidden[t.lower()], sub)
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
