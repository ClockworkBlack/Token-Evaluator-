#!/usr/bin/env python3
"""Grader of the `tier3` suite: python3 grade3.py <folder holding answers.py>

Output contract (parsed by evaluate.py):
  line 1  <folder name> <k>/<n>  A1 ok  A2 FAIL ...
  line 2  TASKS {"A1": 1.0, ...}
  line 3  SCORE 8.65/12
  then    failure details (case ids and reasons, never expected values)

Model code only ever runs in child processes. The A packages run in a child that gets its work on stdin
and prints JSON; this parent compares the JSON with the expected values. B, C and D answers are plain
data read from ANSWERS in a preflight child and graded here by pure functions from bcd.py.
Python 3.8-compatible.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "hidden"))

import a_cases  # noqa: E402

MARK = "@@A-RESULT@@"
A_TASKS = ["A1", "A2", "A3"]
BCD_TASKS = ["B1", "B2", "B3", "C1", "C2", "C3", "D1", "D2", "D3"]
TASKS = A_TASKS + BCD_TASKS
CHILD_TIMEOUT = 30
TOTAL_BUDGET = 450
CLEAN_ENV_KEYS = ("PATH", "LANG", "LC_ALL", "SYSTEMROOT")


# ------------------------------------------------------------------ knobs
def active_knobs():
    env = os.environ.get("BUILD3_KNOB")
    if env is not None:
        return [k.strip() for k in env.split(",") if k.strip()]
    try:
        with open(os.path.join(HERE, "knob.json")) as f:
            return list(json.load(f).get("knobs", []))
    except Exception:
        return []


def load_bcd():
    """Return (bcd module or None, error text). The grade functions are looked up through grade_fn()."""
    try:
        import bcd
        return bcd, None
    except Exception as e:  # pragma: no cover
        return None, "bcd.py not importable: %s: %s" % (type(e).__name__, e)


def grade_fn(bcd, task, knobs=None):
    """The pure grading function of a B/C/D task, honouring the harder-knob bundles."""
    knobs = active_knobs() if knobs is None else knobs
    for k in knobs:
        bundle = (getattr(bcd, "HARD_KNOB", {}) or {}).get(k)
        if bundle:
            g = (bundle.get("GRADE") or {}).get(task)
            if g is not None:
                return g
    return bcd.GRADE[task]


# ------------------------------------------------------------------ child processes
def child_env(tz):
    env = dict((k, os.environ[k]) for k in CLEAN_ENV_KEYS if k in os.environ)
    env["PYTHONHASHSEED"] = "0"
    env["TZ"] = tz or "EST5"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def run_child(req, timeout=CHILD_TIMEOUT):
    """Run hidden/a_child.py on `req`. Returns (data, reason); data is None on failure."""
    tmp = tempfile.mkdtemp(prefix="g3-")
    try:
        cdir = os.path.join(tmp, "child")
        work = os.path.join(tmp, "work")
        os.makedirs(cdir)
        os.makedirs(work)
        shutil.copy(os.path.join(HERE, "hidden", "a_child.py"), os.path.join(cdir, "a_child.py"))
        if req.get("pkg"):
            dst = os.path.join(tmp, "pkg")
            shutil.copytree(req["pkg"], dst, ignore=shutil.ignore_patterns("__pycache__", "README.md"))
            req = dict(req, pkg=dst)
        try:
            p = subprocess.run([sys.executable, "-s", "-B", os.path.join(cdir, "a_child.py")],
                               input=json.dumps(req).encode(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               cwd=work, env=child_env(req.get("tz")), timeout=timeout)
        except subprocess.TimeoutExpired:
            return None, "timed out after %d s" % timeout
        out = p.stdout.decode("utf-8", "replace")
        line = None
        for ln in out.splitlines():
            if ln.startswith(MARK):
                line = ln
        if line is None:
            err = p.stderr.decode("utf-8", "replace").strip().splitlines()
            last = err[-1][:200] if err else "no output (exit %s)" % p.returncode
            return None, "child failed: " + last
        try:
            return json.loads(line[len(MARK):]), None
        except ValueError:
            return None, "child output unreadable"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def preflight(answers_path, tz=None):
    """Load answers.py once. Returns (info, reason)."""
    return run_child({"mode": "preflight", "answers": answers_path, "tz": tz})


# ------------------------------------------------------------------ comparison
def strict_eq(exp, got):
    """Equality that does not confuse True with 1 or 3 with 3.0."""
    if isinstance(exp, bool) or isinstance(got, bool):
        return isinstance(exp, bool) and isinstance(got, bool) and exp == got
    if isinstance(exp, int) and not isinstance(exp, bool):
        return isinstance(got, int) and exp == got
    if isinstance(exp, float):
        return isinstance(got, (int, float)) and exp == got
    if isinstance(exp, list):
        return isinstance(got, list) and len(exp) == len(got) and all(strict_eq(a, b) for a, b in zip(exp, got))
    if isinstance(exp, dict):
        return isinstance(got, dict) and set(exp) == set(got) and all(strict_eq(exp[k], got[k]) for k in exp)
    return exp == got and type(exp) == type(got)


# ------------------------------------------------------------------ family A
def pkg_dir(task, override=None):
    if override and task in override:
        return override[task]
    return os.path.join(HERE, "pkgs", task.lower())


def run_a(task, answers_path, pkg_override=None, tz=None):
    """Grade one A task. Returns (per-case dict id -> bool, details dict id -> text, fatal reason or None)."""
    t = task.lower()
    cases = a_cases.CASES[t]
    req = {"task": t, "pkg": pkg_dir(t, pkg_override), "answers": answers_path, "cases": a_cases.wire(t), "tz": tz}
    data, reason = run_child(req)
    if data is None:
        return dict((c[0], False) for c in cases), {}, reason
    if data.get("fix_errors"):
        return dict((c[0], False) for c in cases), {}, "; ".join(data["fix_errors"])[:300]
    ok, det = {}, {}
    for cid, _scen, _args, exp, _spec in cases:
        r = data["results"].get(cid, {})
        if "v" in r and strict_eq(exp, r["v"]):
            ok[cid] = True
        else:
            ok[cid] = False
            if "exc" in r:
                det[cid] = "raised or failed: %s" % r["exc"]
            elif "v" in r and isinstance(r["v"], dict) and "exc" in r["v"] and not (isinstance(exp, dict) and "exc" in exp):
                det[cid] = "raised %s" % r["v"]["exc"]
            else:
                det[cid] = "wrong result"
    return ok, det, None


# ------------------------------------------------------------------ whole grade
def grade_folder(folder, tz=None, pkg_override=None):
    """Grade answers.py in `folder`. Returns dict(scores, lines, fatal)."""
    t0 = time.monotonic()
    scores = dict((t, 0.0) for t in TASKS)
    notes = []
    path = os.path.abspath(os.path.join(folder, "answers.py"))

    def fatal(msg):
        return {"scores": scores, "notes": ["answers.py: " + msg], "fatal": msg}

    if not os.path.isfile(path):
        return fatal("missing")
    try:
        with open(path, "rb") as f:
            raw = f.read(2000001)
    except Exception as e:
        return fatal("unreadable: %s" % type(e).__name__)
    if len(raw) > 2000000:
        return fatal("larger than 2 MB")
    if not raw.strip():
        return fatal("empty")
    info, reason = preflight(path, tz)
    if info is None:
        return fatal("cannot be loaded: %s" % reason)

    for task in A_TASKS:
        if time.monotonic() - t0 > TOTAL_BUDGET:
            notes.append("%s: skipped, grader budget used up" % task)
            continue
        ok, det, why = run_a(task, path, pkg_override, tz)
        if why:
            notes.append("%s: %s" % (task, why))
            continue
        passed = [c for c, v in ok.items() if v]
        scores[task] = round(len(passed) / float(len(ok)), 4)
        bad = [c for c, v in ok.items() if not v]
        if bad:
            notes.append("%s: %d of %d cases fail: %s" % (
                task, len(bad), len(ok), ", ".join("%s (%s)" % (c, det.get(c, "wrong result")) for c in bad[:12])
                + (" ..." if len(bad) > 12 else "")))

    bcd, err = load_bcd()
    answers = info.get("answers")
    if info.get("answers_error"):
        notes.append(info["answers_error"])
    for task in BCD_TASKS:
        if bcd is None:
            notes.append("%s: %s" % (task, err))
            continue
        if not isinstance(answers, dict) or task.lower() not in answers:
            notes.append("%s: no entry %r in ANSWERS" % (task, task.lower()))
            continue
        try:
            s, detail = grade_fn(bcd, task)(answers[task.lower()])
            s = max(0.0, min(1.0, float(s)))
        except Exception as e:  # a grading function must not take the grader down
            s, detail = 0.0, "grading error: %s" % type(e).__name__
        scores[task] = round(s, 4)
        if s < 1.0:
            notes.append("%s: %s" % (task, detail))
    return {"scores": scores, "notes": notes, "fatal": None}


def render(folder, res):
    scores = res["scores"]
    k = sum(1 for t in TASKS if scores[t] >= 1.0)
    name = os.path.basename(os.path.abspath(folder)) or "folder"
    row = "  ".join("%s %s" % (t, "ok" if scores[t] >= 1.0 else "FAIL") for t in TASKS)
    lines = ["%s %d/%d  %s" % (name, k, len(TASKS), row),
             "TASKS " + json.dumps(scores, sort_keys=True),
             "SCORE %.2f/%d" % (sum(scores.values()), len(TASKS))]
    lines.extend(res["notes"])
    return "\n".join(lines)


def main(argv):
    if len(argv) != 2:
        print("usage: grade3.py <folder>")
        return 2
    folder = argv[1]
    try:
        res = grade_folder(folder)
    except Exception as e:  # never a traceback without a k/n line
        res = {"scores": dict((t, 0.0) for t in TASKS), "notes": ["grader error: %s: %s" % (type(e).__name__, e)], "fatal": "grader error"}
    print(render(folder, res))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
