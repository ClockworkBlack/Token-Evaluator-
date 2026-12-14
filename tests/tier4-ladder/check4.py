#!/usr/bin/env python3
"""Offline checks for the tier4 ladder suite (BUILD-SPEC section 6). No model is called. Python 3.8+, stdlib only.

  python3 check4.py                 every check, C0..C12
  python3 check4.py --only C1,C2    some checks
  python3 check4.py --quick         skip the slow ones (C4 other Pythons, C7 selftests)
  python3 check4.py --slow          also C13 and C11 on levels 9-12

The checks run side by side: the slow subprocess parts (C0, C4's three Pythons, C5 per family, C7, C8, C9) on a pool
of os.cpu_count() workers, longest first, while this process runs C1, C2, C3, C4's gradings and C6 in turn. Each
check's line is printed (and flushed) the moment its last part is done, so the lines come in the order the checks end,
and a run that is killed shows every check that had finished. The seconds on a line are that check's own wall time,
from its first part starting to its last part ending.

C0 manifest      every default prompt and key hash equals manifest.json
C1 reference     reference replies grade n/n (reps 1-3)
C2 wrong         every wrong answer fails its own task, and a folder of wrong replies grades 0/n
C3 robustness    empty, no ANSWER line, two ANSWER lines (last wins), junk, a 5 MB reply, SPEC code that loops,
                 raises or prints: no traceback, line 1 always `<folder> k/n`
C4 determinism   two gradings byte-identical; `manifest --check` passes under python3.11, 3.12 and 3.13
C5 two-way       every family selfcheck() is empty (levels 1-8, seeds 1-3) and every independent solver passes; one
                 child process per family part (LOGIC's and SPEC's selfcheck one per level, each solver one per rep),
                 each printing its problems as JSON for this process to merge
C6 hygiene       no reference answer occurs in its prompt; no prompt names a file or path; prompt sizes
C7 harness       selftest_eval.py and selftest.py report 0 failed
C8 dry-run       evaluate.py --dry-run counts equal families x levels x reps
C9 chain         `chain4.py selftest` exits 0 (reported as skipped, and ok, while chain4.py or its selftest is missing)
C10 length       UNLOCK and GAME ladder L9-L12 (the X segment), seeds 1-3: the size knobs are the same at every X level
                 and equal EXPANSION-SPEC 6.1's; full prompt, reference answer and work(key) within 6.1's bounds;
                 prints the numbers
C11 score        every family, levels 1-8 (also 9-12 with --slow, for the families whose manifest goes to 12), seeds
                 1-3: the reference scores right == Q, each wrong() answer right < Q, a perturbed reference right < Q
                 (COUNT2 one field + 1: exactly 2 of 3; LOGIC2 two values of one category swapped: exactly m - 1 of m;
                 SPEC2 one rule dropped; UNLOCK one input + 1 mod (R + 1), also judged by running the prompt's own
                 function; GAME every other legal move); 0 <= right <= Q; check() passes iff right == Q; the score
                 dict's sub, wrong_kind and labels agree with right; ladder.score_reply agrees with score()
C12 determinism  `ladder.py grade-one --json` run twice gives byte-identical output (equal to score_reply in this
                 process; the reference passes, the first wrong answer fails: the --json leg of C1 and C2); the dict of
                 a reference, a wrong and an unreadable reply holds no value of the key (inside `parsed` only what the
                 reply itself says)
C13 solvers high (--slow, or named in --only) every 10.3 solver on its levels above 8, seeds 1-3, 60 s each: the
                 answer passes, and the claims (LOGIC2 one solution and search class; UNLOCK X exactly one passing input
                 and the near-unlock minimum; GAME X one winning move, aperiodic, decoys, X4 values)

C0 and C4 compare with manifest.json: they fail until `ladder.py manifest --write` has recorded new items. A solver
listed in SOLVER_PENDING that is not there yet is reported as missing in the C5/C13 note, not as a failure.

Exit 0 when nothing failed. Last line: `check4: N failed` (N = number of failed checks).
"""
import argparse
import importlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SCRIPTS = os.path.join(ROOT, "skill", "token-budget-runner", "scripts")
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import ladder  # noqa: E402

REPS = (1, 2, 3)
LEVELS = tuple(range(1, ladder.LEVELS + 1))
CHARS_PER_TOKEN = 2.78
# ORDER's answer is a statement label (S17); every label is printed in its prompt by design, so the answer-in-prompt
# test cannot apply to it. SPEC's reference is source code, which is checked for (it must never appear).
ANSWER_IN_PROMPT_EXEMPT = {"order"}
PATH_RE = re.compile(r"(?:[A-Za-z]:\\|(?:^|\s)~?/[\w.-]+/|\b[\w-]+\.(?:py|json|txt|md|csv|jsonl)\b)")


_LIVE = set()          # child processes still running (killed if this process stops early)
_LIVE_LOCK = threading.Lock()


def run(cmd, timeout=600, env=None):
    """(exit code, stdout, stderr). Raises subprocess.TimeoutExpired after killing the child."""
    # each child leads its own process group, so that stopping it also stops anything it started
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, cwd=HERE, env=env,
                         start_new_session=hasattr(os, "killpg"))
    with _LIVE_LOCK:
        _LIVE.add(p)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _stop(p)
        p.communicate()
        raise
    finally:
        with _LIVE_LOCK:
            _LIVE.discard(p)
    return p.returncode, out, err


def _stop(p):
    try:
        if hasattr(os, "killpg"):
            os.killpg(p.pid, signal.SIGKILL)
        else:
            p.kill()
    except OSError:
        pass


def kill_children():
    with _LIVE_LOCK:
        for p in list(_LIVE):
            _stop(p)


def py(*args, **kw):
    return run([sys.executable, "-u", os.path.join(HERE, args[0])] + list(args[1:]), **kw)


class Report:
    """Prints each check's block in one piece, flushed, as soon as the check is known (safe from any thread)."""

    def __init__(self):
        self.failed = []
        self.lock = threading.Lock()

    def check(self, name, problems, note="", before=()):
        with self.lock:
            out = list(before)
            if problems:
                self.failed.append(name)
                out.append("%s FAIL  %d problem(s)%s" % (name, len(problems), ("  " + note) if note else ""))
                out += ["    " + line for line in problems[:25]]
                if len(problems) > 25:
                    out.append("    ... %d more" % (len(problems) - 25))
            else:
                out.append("%s ok%s" % (name, ("    " + note) if note else ""))
            sys.stdout.write("\n".join(out) + "\n")
            sys.stdout.flush()


class Pool:
    """`width` worker threads; each takes the ready job with the highest priority (a job may wait for a gate)."""

    def __init__(self, width):
        self.cond = threading.Condition()
        self.jobs, self.gates, self.seq, self.busy = [], set(), 0, 0
        self.width = width

    def start(self):
        for _ in range(self.width):
            t = threading.Thread(target=self._work)
            t.daemon = True
            t.start()

    def add(self, prio, fn, gate=None):
        with self.cond:
            self.seq += 1
            self.jobs.append((prio, -self.seq, gate, fn))
            self.cond.notify_all()

    def open(self, gate):
        with self.cond:
            self.gates.add(gate)
            self.cond.notify_all()

    def _work(self):
        while True:
            with self.cond:
                while True:
                    ready = [j for j in self.jobs if j[2] is None or j[2] in self.gates]
                    if ready:
                        job = max(ready, key=lambda j: j[:2])
                        self.jobs.remove(job)
                        self.busy += 1
                        break
                    self.cond.wait()
            try:
                job[3]()
            finally:
                with self.cond:
                    self.busy -= 1
                    self.cond.notify_all()

    def wait(self):
        with self.cond:
            while self.jobs or self.busy:
                self.cond.wait()


class Check:
    """A check made of parts that may run in different threads. When the last part is done, finish(results) gives
    (problems, note[, lines to print before]) and the check is reported; a part that raises becomes a problem."""

    def __init__(self, report, name, nparts, finish):
        self.report, self.name, self.left, self.finish = report, name, nparts, finish
        self.results, self.errors, self.t0 = [None] * nparts, [], None
        self.lock = threading.Lock()

    def part(self, i, fn):
        def go():
            with self.lock:
                if self.t0 is None:
                    self.t0 = time.time()
            try:
                res = fn()
            except Exception as e:
                res = None
                with self.lock:
                    self.errors.append("check crashed: %s: %s" % (type(e).__name__, e))
            with self.lock:
                self.results[i] = res
                self.left -= 1
                last = self.left == 0
            if last:
                self._done()
        return go

    def _done(self):
        before = ()
        try:
            got = self.finish(self.results) if not self.errors else ([], "")
            probs, note = got[0], got[1]
            before = got[2] if len(got) > 2 else ()
        except Exception as e:
            probs, note = ["check crashed: %s: %s" % (type(e).__name__, e)], ""
        dt = time.time() - (self.t0 or time.time())
        self.report.check(self.name, self.errors + list(probs), (note + "  %.0f s" % dt).strip(), before)


def grade_folder(folder):
    code, out, err = py("grade4.py", folder)
    return code, out, err


def write_folder(base, rep, replies):
    os.makedirs(os.path.join(base, "replies"), exist_ok=True)
    for tid, text in replies.items():
        with open(os.path.join(base, "replies", tid + ".txt"), "w", encoding="utf-8") as f:
            f.write(text)
    with open(os.path.join(base, "meta.json"), "w", encoding="utf-8") as f:
        json.dump({"rep": str(rep), "ids": sorted(replies)}, f)


def score_of(out):
    m = re.search(r"^SCORE (\d+)/(\d+)$", out, re.M)
    return (int(m.group(1)), int(m.group(2))) if m else None


# ---------------------------------------------------------------- checks
def c0():
    code, out, err = py("ladder.py", "manifest", "--check", timeout=3600)
    return ([] if code == 0 else [(out + err).strip()[:400]]), out.strip()


def c1_rep(tmp, rep):
    """(problems, replies graded) for one rep."""
    d = os.path.join(tmp, "c1-%d" % rep)
    code, out, err = py("ladder.py", "reference", "--rep", str(rep), "--out", d, timeout=3600)
    if code:
        return ["reference rep %d: %s" % (rep, err.strip()[-200:])], 0
    code, out, err = grade_folder(d)
    s = score_of(out)
    if not s or s[0] != s[1]:
        return ["rep %d graded %s: %s" % (rep, s, " ".join(l for l in out.splitlines()[3:8]))], (s[1] if s else 0)
    return [], s[1]


def c1(tmp):
    """The three reps side by side (each fills the instance cache that C2, C4 and C6 read)."""
    res = [None] * len(REPS)

    def one(i, rep):
        try:
            res[i] = c1_rep(tmp, rep)
        except Exception as e:
            res[i] = (["reference rep %d crashed: %s: %s" % (rep, type(e).__name__, e)], 0)
    ts = [threading.Thread(target=one, args=(i, rep)) for i, rep in enumerate(REPS)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    probs = [p for r in res for p in r[0]]
    return probs, "%d reference replies" % sum(r[1] for r in res)


def c2(tmp):
    probs, n = [], 0
    for rep in REPS:
        for f in ladder.available():
            mod = ladder.family(f)
            for lv in LEVELS:
                key = ladder.instance(f, lv, rep)["key"]
                ws = mod.wrong(key)
                if len(ws) < 2:
                    probs.append("%s-L%d r%d has %d wrong answers (need 2)" % (f, lv, rep, len(ws)))
                for label, ans in ws:
                    n += 1
                    ok, why = ladder.grade_reply(f, lv, rep, ladder.reply_text(f, ans))
                    if ok:
                        probs.append("%s-L%d r%d wrong answer '%s' PASSES" % (f, lv, rep, label))
        d = os.path.join(tmp, "c2-%d" % rep)
        code, out, err = py("ladder.py", "reference", "--rep", str(rep), "--out", d, "--wrong", "0")
        s = score_of(grade_folder(d)[1])
        if not s or s[0] != 0:
            probs.append("folder of wrong replies rep %d graded %s (want 0/n)" % (rep, s))
    return probs, "%d wrong answers" % n


def c3(tmp):
    probs = []
    fams = ladder.available()
    line_fam = next((f for f in fams if ladder.family(f).ANSWER_KIND == "line"), None)
    code_fam = next((f for f in fams if ladder.family(f).ANSWER_KIND == "code"), None)
    cases = []  # (label, family, reply, expected pass)
    if line_fam:
        key = ladder.instance(line_fam, 1, 1)["key"]
        ref = ladder.family(line_fam).reference(key)
        wrong = ladder.family(line_fam).wrong(key)[0][1]
        cases += [
            ("empty", line_fam, "", False),
            ("no ANSWER line", line_fam, "I think the answer is %s.\n" % ref, False),
            ("two ANSWER lines, last right", line_fam, "ANSWER: %s\nANSWER: %s\n" % (wrong, ref), True),
            ("two ANSWER lines, last wrong", line_fam, "ANSWER: %s\nANSWER: %s\n" % (ref, wrong), False),
            ("junk", line_fam, "\x00\x01\xff garbage ANSWER\n:::\n", False),
            ("5 MB then answer", line_fam, ("x" * 99 + "\n") * 52429 + "ANSWER: %s\n" % ref, True),
            ("5 MB no answer", line_fam, ("ANSWER-ish " * 500000), False),
        ]
    if code_fam:
        cases += [
            ("code loops", code_fam, "```python\ndef transform(rec):\n    while True:\n        pass\n```\n", False),
            ("code raises", code_fam, "```python\ndef transform(rec):\n    raise ValueError('x')\n```\n", False),
            ("code prints", code_fam, "```python\nprint('hello' * 1000)\ndef transform(rec):\n    print(rec)\n    return rec\n```\n", False),
            ("code exits", code_fam, "```python\nimport sys\nsys.exit(3)\ndef transform(rec):\n    return rec\n```\n", False),
            ("code no function", code_fam, "```python\nx = 1\n```\n", False),
        ]
    for i, (label, fam, reply, want) in enumerate(cases):
        d = os.path.join(tmp, "c3-%d" % i)
        tid = ladder.task_id(fam, 1)
        write_folder(d, 1, {tid: reply})
        t0 = time.time()
        code, out, err = grade_folder(d)
        dt = time.time() - t0
        first = out.splitlines()[0] if out else ""
        if "Traceback" in out or "Traceback" in err:
            probs.append("%s: traceback" % label)
        if not re.match(r"^\S+ \d+/\d+", first):
            probs.append("%s: line 1 is %r" % (label, first[:80]))
        s = score_of(out)
        if s != ((1, 1) if want else (0, 1)):
            probs.append("%s: graded %s, want %s" % (label, s, "pass" if want else "fail"))
        if dt > 60:
            probs.append("%s: grading took %.0f s" % (label, dt))
    # a folder with a missing reply and no meta.json
    d = os.path.join(tmp, "c3-missing")
    os.makedirs(os.path.join(d, "replies"), exist_ok=True)
    code, out, err = grade_folder(d)
    if "Traceback" in out + err or not re.match(r"^\S+ \d+/\d+", out.splitlines()[0] if out else ""):
        probs.append("missing replies: bad output %r" % (out[:80] + err[-80:]))
    return probs, "%d cases" % (len(cases) + 1)


C4_PYTHONS = ("python3.11", "python3.12", "python3.13")


def c4_grading(tmp):
    d = os.path.join(tmp, "c4")
    py("ladder.py", "reference", "--rep", "2", "--out", d, "--wrong", "1", timeout=3600)
    a, b = grade_folder(d)[1], grade_folder(d)[1]
    return ["two gradings of the same folder differ"] if a != b else []


def c4_python(tmp, name):
    """(problems, ran) for `manifest --check` under one Python (each regenerates every instance from scratch)."""
    exe = shutil.which(name)
    if not exe:
        return ["%s not found" % name], False
    env = dict(os.environ, TIER4_CACHE=os.path.join(tmp, "cache-" + name))
    code, out, err = run([exe, "-u", os.path.join(HERE, "ladder.py"), "manifest", "--check"], timeout=3600, env=env)
    return (["%s: %s" % (name, (out + err).strip()[:300])] if code else []), True


def c4_finish(results, quick):
    """results: [grading problems] + [(problems, ran) per Python]."""
    probs = list(results[0])
    pythons = []
    for name, (p, ran) in zip(C4_PYTHONS, results[1:]):
        probs += p
        if ran:
            pythons.append(name)
    if quick:
        return probs, "other Pythons skipped (--quick)"
    return probs, ("manifest checked under " + ", ".join(pythons)) if pythons else ""


# C5 runs as child processes, one per part: ("selfcheck", family, ladder levels) or ("verify", family, rep). The
# selfchecks of LOGIC and SPEC are split per level (their top levels take minutes each; both check every (level, seed)
# on its own, and SPEC's once-per-call robustness test then runs once per level instead of once); every other
# selfcheck runs whole, as written.
C5_SPLIT_SELFCHECK = {"logic", "spec", "logic2", "spec2"}
C5_CHILD_TAG = "C5-CHILD "
# Independent solvers still being written (EXPANSION-SPEC 11, step 3): while the file is missing, C5 and C13 say so in
# their note instead of failing. Once verify/verify_<family>.py exists it is used like any other; empty this set then.
SOLVER_PENDING = set()   # verify_logic2.py arrived 2026-12-14; was {"logic2"}


def c5_parts():
    parts = []
    for f in ladder.available():
        if f in C5_SPLIT_SELFCHECK:
            parts += [("selfcheck", f, (lv,)) for lv in LEVELS]
        else:
            parts.append(("selfcheck", f, LEVELS))
    for f in ladder.available():
        parts += [("verify", f, rep) for rep in REPS]
    return parts


def c5_weight(part):
    """Rough seconds of one part, so that the longest start first (measured 2026-12-10 on 4 CPUs; C0 and C4's
    Pythons count as 400)."""
    kind, f, arg = part
    if kind == "selfcheck":
        if f == "logic":
            return {8: 450, 7: 60, 6: 50, 5: 50, 4: 15}.get(arg[0], 5)
        if f == "spec":
            return {8: 440, 7: 150, 6: 60, 5: 40, 4: 40}.get(arg[0], 15)
        if f == "logic2":   # measured 2026-12-14, seeds 1-3, one level per part
            return {8: 40, 7: 8, 6: 8}.get(arg[0], 2)
        if f == "spec2":
            return 8
        return {"induce": 60, "order": 10, "join": 6, "count2": 6}.get(f, 4)
    return {"logic": 60, "spec": 40, "induce": 30, "game": 160, "logic2": 30}.get(f, 5)


def c5_selfcheck(f, levels):
    fails = ladder.family(f).selfcheck(levels=tuple(ladder.fam_level(f, lv) for lv in levels), seeds=REPS)
    return ["selfcheck %s: %s" % (f, x) for x in fails]


def c5_verify(f, reps):
    """(problems, solved) for family f's independent solver on the given reps."""
    probs = []
    solved = 0
    v = load_solver(f)
    if v is None:
        return [missing_solver(f)], 0
    for rep in reps:
        for lv in LEVELS:
            prompt = ladder.full_prompt(f, lv, rep)
            t0 = time.time()
            try:
                reply = v.solve(prompt)
            except Exception as e:
                probs.append("verify_%s L%d r%d raised %s" % (f, lv, rep, type(e).__name__))
                continue
            dt = time.time() - t0
            ok, why = ladder.grade_reply(f, lv, rep, reply)
            if not ok:
                probs.append("verify_%s disagrees on %s-L%d r%d: %s" % (f, f, lv, rep, why))
            else:
                solved += 1
            if dt > 60 and lv <= 5:
                probs.append("verify_%s L%d r%d took %.0f s" % (f, lv, rep, dt))
            if hasattr(v, "count_solutions"):
                c = v.count_solutions(prompt, 2)
                if c != 1:
                    probs.append("verify_%s L%d r%d: %s solutions" % (f, lv, rep, c))
            if hasattr(v, "check_guarantee"):
                ok2, det = v.check_guarantee(prompt)
                if not ok2:
                    probs.append("verify_%s L%d r%d guarantee: %s" % (f, lv, rep, str(det)[:120]))
            probs += search_class_problems(v, f, lv, rep, prompt)
    return probs, solved


PENDING_TAG = "MISSING-PENDING "


def load_solver(f):
    """verify/verify_<f>.py as a module, or None when the file does not exist."""
    vdir = os.path.join(HERE, "verify")
    if vdir not in sys.path:
        sys.path.insert(0, vdir)
    if not os.path.exists(os.path.join(vdir, "verify_%s.py" % f)):
        return None
    return importlib.import_module("verify_" + f)


def missing_solver(f):
    """The problem line for a missing solver; a pending one is tagged so that the finish step reports it in the note."""
    return ("%sverify_%s.py (being written)" % (PENDING_TAG, f)) if f in SOLVER_PENDING else \
        "no independent solver verify/verify_%s.py" % f


def split_pending(probs):
    """(real problems, note text for the pending solvers that are missing)."""
    pend = sorted(set(p[len(PENDING_TAG):] for p in probs if p.startswith(PENDING_TAG)))
    return [p for p in probs if not p.startswith(PENDING_TAG)], ("; missing: " + ", ".join(pend)) if pend else ""


def _class_name(res):
    """The class from a solver's search_class() result: a str, or the first str of a tuple/list, or res['class']."""
    if isinstance(res, dict):
        res = res.get("class", res.get("search_class"))
    if isinstance(res, (list, tuple)) and res:
        res = res[0]
    return res if isinstance(res, str) else None


SEARCH_CLASS_SECONDS = 60
SEARCH_CLASS_MUST = 6   # family levels up to this one must get a class within the time (10.3: "at least levels 1-6")


def search_class_problems(v, f, lv, rep, prompt):
    """LOGIC2 (10.3): the solver's search class must agree with the generator's wherever the solver computes one within
    60 s (`search_class(prompt, time_limit=60)` raising the solver's Timeout, or returning None, means not computed;
    that is a problem only up to family level 6)."""
    if not hasattr(v, "search_class"):
        return []
    want = ladder.instance(f, lv, rep)["meta"].get("search_class")
    try:
        try:
            got = _class_name(v.search_class(prompt, time_limit=SEARCH_CLASS_SECONDS))
        except TypeError:
            got = _class_name(v.search_class(prompt))
    except Exception as e:
        if type(e).__name__ != "Timeout":
            return ["verify_%s L%d r%d search_class raised %s" % (f, lv, rep, type(e).__name__)]
        got = None
    if got is None and ladder.fam_level(f, lv) <= SEARCH_CLASS_MUST:
        return ["verify_%s L%d r%d: no search class within %d s" % (f, lv, rep, SEARCH_CLASS_SECONDS)]
    if got is not None and want is not None and got != want:
        return ["verify_%s L%d r%d: search class %s, generator %s" % (f, lv, rep, got, want)]
    return []


def c5_child(spec):
    """Child mode: run one part (of C5, C10, C11, C12 or C13) and print its result as one JSON line:
    {"problems": [...], "solved": n, "lines": [...]}."""
    kind, f, arg = spec.split(":")
    lines = []
    if kind == "selfcheck":
        probs, solved = c5_selfcheck(f, ladder.parse_range(arg, LEVELS)), 0
    elif kind == "verify":
        probs, solved = c5_verify(f, [int(x) for x in arg.split(",")])
    elif kind == "c10":
        probs, solved, lines = c10_family(f)
    elif kind == "c11":
        probs, solved = c11_level(f, int(arg))
    elif kind == "c12":
        probs, solved = c12_family(f, [int(x) for x in arg.split(",")])
    elif kind == "c13":
        probs, solved = c13_part(f, int(arg))
    else:
        probs, solved = ["unknown child part %r" % spec], 0
    sys.stdout.write(C5_CHILD_TAG + json.dumps({"problems": probs, "solved": solved, "lines": lines}) + "\n")
    sys.stdout.flush()
    return 0


def child_run(spec, label, timeout=3600):
    """(problems, solved, lines) from a child process running one part."""
    try:
        code, out, err = py("check4.py", "--c5-child", spec, timeout=timeout)
    except subprocess.TimeoutExpired:
        return ["%s: timed out after %d s" % (label, timeout)], 0, []
    for line in reversed(out.splitlines()):
        if line.startswith(C5_CHILD_TAG):
            try:
                res = json.loads(line[len(C5_CHILD_TAG):])
                return [str(x) for x in res["problems"]], int(res["solved"]), list(res.get("lines") or [])
            except (ValueError, KeyError, TypeError):
                break
    return ["%s: exit %d, no result: %s" % (label, code, (err or out).strip()[-300:])], 0, []


def c5_run_part(part):
    """(problems, solved) from a child process running one part."""
    kind, f, arg = part
    spec = "%s:%s:%s" % (kind, f, ",".join(str(x) for x in arg) if kind == "selfcheck" else arg)
    probs, solved, _lines = child_run(spec, "C5 child %s" % spec)
    return probs, solved


def c5_finish(results):
    probs, solved = [], 0
    for p, k in results:
        probs += [x for x in p if x not in probs]  # e.g. a missing solver is reported once, not once per rep
        solved += k
    probs, pend = split_pending(probs)
    return probs, "%d instances solved independently%s" % (solved, pend)


def c6():
    probs, sizes = [], []
    for f in ladder.available():
        mod = ladder.family(f)
        for rep in REPS:
            for lv in LEVELS:
                inst = ladder.instance(f, lv, rep)
                prompt = inst["prompt"]
                ref = str(mod.reference(inst["key"])).strip()
                if f not in ANSWER_IN_PROMPT_EXEMPT and len(ref) >= 3:
                    if re.search(r"(?<![\w-])" + re.escape(ref) + r"(?![\w-])", prompt):
                        probs.append("%s-L%d r%d: the reference answer occurs in the prompt" % (f, lv, rep))
                m = PATH_RE.search(prompt)
                if m:
                    probs.append("%s-L%d r%d names a file or path: %r" % (f, lv, rep, m.group(0).strip()))
                if any(line != line.rstrip() for line in prompt.splitlines()):
                    probs.append("%s-L%d r%d has trailing spaces" % (f, lv, rep))
                if rep == 1:
                    sizes.append((f, lv, len(ladder.full_prompt(f, lv, rep))))
    lines = ["    prompt sizes, rep 1 (tokens ESTIMATED at %.2f chars per token):" % CHARS_PER_TOKEN]
    for f in ladder.available():
        row = [s for (g, _lv, s) in sizes if g == f]
        lines.append("      %-7s %s" % (f, " ".join("%6d" % int(round(s / CHARS_PER_TOKEN)) for s in row)))
    return probs, "", lines


C7_SCRIPTS = ("selftest_eval.py", "selftest.py")
C8_CASES = ((1, "1-8"), (2, "1-8"), (2, "2-5"))


def c7_one(name):
    code, out, err = run([sys.executable, "-u", os.path.join(SCRIPTS, name)], timeout=3000)
    text = out + err
    m = re.findall(r"(\d+) failed", text)
    if code or not m or m[-1] != "0":
        return ["%s: exit %d, %s" % (name, code, (text.strip().splitlines() or ["no output"])[-1][:200])]
    return []


def c8_one(tmp, reps, levels):
    fams = ladder.available()
    nlev = len(ladder.parse_range(levels, LEVELS))
    want = len(fams) * nlev * reps
    code, out, err = run([sys.executable, "-u", os.path.join(SCRIPTS, "evaluate.py"), "run", "--suite", "tier4",
                          "--models", "haiku", "--efforts", "low", "--reps", str(reps), "--levels", levels,
                          "--dry-run", "--out", tempfile.mkdtemp(prefix="c8-", dir=tmp)], timeout=300)
    nums = [int(x) for x in re.findall(r"At most (\d+) model call", out + err)]
    if want not in nums:
        return ["reps %d levels %s: want %d calls, dry-run said %r" % (reps, levels, want, (out + err).strip()[-200:])]
    return []


def c9():
    """chain4.py selftest must exit 0; skipped (ok) while chain4.py or its selftest command does not exist yet."""
    path = os.path.join(HERE, "chain4.py")
    if not os.path.exists(path):
        return [], "skipped: no chain4.py"
    with open(path, encoding="utf-8", errors="replace") as f:
        if "selftest" not in f.read():
            return [], "skipped: chain4.py has no selftest yet"
    try:
        code, out, err = py("chain4.py", "selftest", timeout=1800)
    except subprocess.TimeoutExpired:
        return ["chain4.py selftest timed out"], ""
    if code:
        return ["chain4.py selftest: exit %d, %s" % (code, ((out + err).strip().splitlines() or ["no output"])[-1][:200])], ""
    return [], ((out.strip().splitlines() or [""])[-1])[:120]


# ---------------------------------------------------------------- C10-C13 (EXPANSION-SPEC 10.4)
X_LEVELS = (9, 10, 11, 12)     # ladder levels of the X segment of UNLOCK and GAME (ladder.XBASE)
# EXPANSION-SPEC 6.1, stated here on their own (not read from the family modules, so that a changed module constant
# cannot move the bound it is checked against). knobs: UNLOCK (inputs, range 0..R, gates); GAME (heaps, N, take-set
# size, splitting). work: UNLOCK T <= 19,725; GAME W <= 849 and within +-10 % of W(X1).
C10_BOUNDS = {
    "unlock": {"knobs": (4, 14, 5), "prompt": 2471, "slack": 150, "answer": 23, "work": 19725, "near_x1": None},
    "game": {"knobs": (6, 50, 3, True), "prompt": 1790, "slack": 150, "answer": 14, "work": 849, "near_x1": 0.10},
}


def _x_knobs(f, key):
    """The size knobs of one generated X instance, read from its key."""
    if f == "unlock":
        return (key["v"], key["R"], len(key["blocks"]))
    return (len(key["heaps"]), max(key["heaps"]), len(key["takes"]), bool(key["split"]))


def c10_family(f):
    """(problems, levels checked, lines to print) for UNLOCK or GAME, ladder L9-L12, seeds 1-3."""
    b = C10_BOUNDS[f]
    mod = ladder.family(f)
    probs, lines, n = [], [], 0
    lines.append("    %s X: seed: (prompt chars, answer chars, work) at L9 L10 L11 L12; knobs %s" % (f, b["knobs"]))
    for rep in REPS:
        cells, x1 = [], None
        knob_set = set()
        for lv in X_LEVELS:
            tag = "%s-L%d r%d" % (f, lv, rep)
            inst = ladder.instance(f, lv, rep)
            key = inst["key"]
            fl = ladder.fam_level(f, lv)
            if ladder.segment(f, lv) != "x":
                probs.append("%s: not in the X segment (family level %d)" % (tag, fl))
            kn = _x_knobs(f, key)
            knob_set.add(kn)
            table = mod.knobs(fl)
            tkn = (table["inputs"], table["range"], table["gates"]) if f == "unlock" else \
                (table["heaps"], table["N"], table["takes"], bool(table["split"]))
            if kn != b["knobs"] or tkn != b["knobs"]:
                probs.append("%s: knobs %s (level table %s), want %s" % (tag, kn, tkn, b["knobs"]))
            plen = len(ladder.full_prompt(f, lv, rep))
            alen = len(str(mod.reference(key)).strip())
            w = int(mod.work(key))
            if lv == X_LEVELS[0]:
                x1 = (plen, w)
            if plen > b["prompt"]:
                probs.append("%s: prompt %d chars > %d" % (tag, plen, b["prompt"]))
            if plen > x1[0] + b["slack"]:
                probs.append("%s: prompt %d chars > X1 prompt %d + %d" % (tag, plen, x1[0], b["slack"]))
            if alen > b["answer"]:
                probs.append("%s: reference answer %d chars > %d" % (tag, alen, b["answer"]))
            if w > b["work"]:
                probs.append("%s: work %d > %d" % (tag, w, b["work"]))
            if b["near_x1"] is not None and abs(w - x1[1]) > b["near_x1"] * x1[1]:
                probs.append("%s: work %d not within %d %% of X1's %d" % (tag, w, int(b["near_x1"] * 100), x1[1]))
            cells.append("(%d, %d, %d)" % (plen, alen, w))
            n += 1
        if len(knob_set) != 1:
            probs.append("%s r%d: knobs differ across the X levels: %s" % (f, rep, sorted(knob_set)))
        lines.append("      r%d: %s" % (rep, " ".join(cells)))
    return probs, n, lines


def c10_finish(results):
    probs, lines, n = [], [], 0
    for p, k, ls in results:
        probs += p
        n += k
        lines += ls
    return probs, "%d X instances" % n, lines


# C11
C11_WRONG_KINDS = {   # EXPANSION-SPEC 6.2 / 6.3 (UNLOCK, GAME) and 5 (SPEC2, right == 0): the labels a wrong answer may get
    "unlock": {"near-unlock", "early-fail", "out-of-range", "unreadable"},
    "game": {"decoy-m1", "decoy-m2", "decoy-m3", "legal-losing", "illegal", "unreadable"},
}


def _q_expected(f, key):
    """Q of EXPANSION-SPEC 8.1 for the families that have score(); 1 for the others (right = check passes)."""
    if f == "count2":
        return 3
    if f == "logic2":
        return len(key["houses"][0])
    if f == "spec2":
        return len(key["tests"])
    return 1


def _graded(f, lv, rep, answer):
    """(right, Q, detail dict, check ok, score_reply dict) for one answer given the way a model would give it."""
    mod = ladder.family(f)
    key = ladder.instance(f, lv, rep)["key"]
    reply = ladder.reply_text(f, answer)
    ans = ladder.extract(mod.ANSWER_KIND, reply)
    if callable(getattr(mod, "score", None)):
        right, q, d = mod.score(key, "" if ans is None else ans)
    else:
        ok0 = ans is not None and mod.check(key, ans)[0]
        right, q, d = (1 if ok0 else 0), 1, {}
    ok = bool(ans is not None and mod.check(key, ans)[0])
    return right, q, d, ok, ladder.score_reply(f, lv, rep, reply)


def _c11_one(f, lv, rep, label, answer, want):
    """Problems for one graded answer. want: 'full' (right == Q), 'less' (right < Q), an int (right exactly), or None
    (only the general rules)."""
    tag = "%s-L%d r%d %s" % (f, lv, rep, label)
    key = ladder.instance(f, lv, rep)["key"]
    try:
        right, q, d, ok, sr = _graded(f, lv, rep, answer)
    except Exception as e:
        return ["%s: score() or check() raised %s: %s" % (tag, type(e).__name__, str(e)[:100])], None
    probs = []
    if not isinstance(right, int) or not isinstance(q, int) or q < 1 or not 0 <= right <= q:
        return ["%s: right %r, Q %r out of range" % (tag, right, q)], None
    if q != _q_expected(f, key):
        probs.append("%s: Q %d, want %d" % (tag, q, _q_expected(f, key)))
    if ok != (right == q):
        probs.append("%s: check() %s but right %d of %d" % (tag, "passes" if ok else "fails", right, q))
    if not isinstance(d, dict):
        probs.append("%s: score() detail is not a dict" % tag)
        d = {}
    sub = d.get("sub")
    if isinstance(sub, list) and sub and f != "spec2":
        if len(sub) != q or sum(1 for x in sub if x) != right:
            probs.append("%s: sub %s does not match right %d of %d" % (tag, sub, right, q))
    wk = d.get("wrong_kind") if d else None
    # 8.1: no wrong_kind when right == Q; a wrong_kind when right == 0 (`wrong`); a partial answer may carry one or not
    if d and ((right == q and wk is not None) or (right == 0 and not (isinstance(wk, str) and wk))):
        probs.append("%s: wrong_kind %r with right %d of %d" % (tag, wk, right, q))
    if right < q and f in C11_WRONG_KINDS and wk not in C11_WRONG_KINDS[f]:
        probs.append("%s: wrong_kind %r not one of %s" % (tag, wk, sorted(C11_WRONG_KINDS[f])))
    if f == "spec2" and right == 0 and wk not in ("code-error", "code-timeout", "unreadable", "wrong-output"):
        probs.append("%s: wrong_kind %r" % (tag, wk))
    if sr.get("graded_by") == "error" or sr.get("sub_right") != right or sr.get("sub_total") != q or \
            sr.get("passed") != (right == q) or sr.get("score") != round(right / float(q), 4):
        probs.append("%s: score_reply %s disagrees with score() %d/%d" % (
            tag, dict((k, sr.get(k)) for k in ("graded_by", "sub_right", "sub_total", "score", "reason")), right, q))
    if want == "full" and right != q:
        probs.append("%s: right %d of %d, want all" % (tag, right, q))
    elif want == "less" and right >= q:
        probs.append("%s: right %d of %d, want fewer" % (tag, right, q))
    elif isinstance(want, int) and not isinstance(want, bool) and right != want:
        probs.append("%s: right %d of %d, want exactly %d" % (tag, right, q, want))
    return probs, (right, q, wk)


def _unlock_runs(prompt, vals):
    """True/False from the prompt's own Python function (the second way to judge an UNLOCK input)."""
    m = re.search(r"```python\n(.*?)\n```", prompt, re.S)
    ns = {}
    exec(m.group(1), ns)
    return ns["check"](*vals) is True


def _game_moves(key):
    """Every legal move of a GAME position, as answer text, with its canonical form."""
    out = []
    for i, n in enumerate(key["heaps"], 1):
        for t in key["takes"]:
            if t <= n:
                out.append(("H%d -> %d" % (i, n - t), [i, n - t]))
        if key["split"]:
            for a in range(1, (n + 1) // 2):
                if a != n - a:
                    out.append(("H%d -> %d + %d" % (i, a, n - a), [i, a, n - a]))
    return out


C11_GAME_MOVES = 80


def _perturbed(f, lv, rep):
    """[(label, answer, want)] of EXPANSION-SPEC 10.4's perturbed references (none for the families it names none)."""
    mod = ladder.family(f)
    inst = ladder.instance(f, lv, rep)
    key = inst["key"]
    if f == "count2":
        v = [key["line"], key["ring"], key["necklace"]]
        return [("perturbed field %d + 1" % j, " | ".join(str(x + (1 if i == j else 0)) for i, x in enumerate(v)), 2)
                for j in range(3)]
    if f == "logic2":
        h = [list(x) for x in key["houses"]]
        h[0][0], h[1][0] = h[1][0], h[0][0]
        return [("perturbed: two values of one category swapped", json.dumps(h), len(h[0]) - 1)]
    if f == "spec2":
        prog = key["prog"]
        rules = [i for i, u in enumerate(prog) if u[0] == "r"]
        i = rules[len(rules) // 2]
        return [("perturbed: rule unit %d dropped" % i, mod.emit(prog[:i] + prog[i + 1:]), "less")]
    if f == "unlock":
        out = []
        rr, ref = key["R"], list(key["ref"])
        x = ladder.segment(f, lv) == "x"
        for pos in range(len(ref) - 1, -1, -1):
            alt = list(ref)
            alt[pos] = (alt[pos] + 1) % (rr + 1)
            # the prompt's own function decides; X levels have exactly one passing input, so it must fail there
            want = 1 if _unlock_runs(inst["prompt"], alt) else 0
            if x and want:
                want = "X level: another passing input"
            out.append(("perturbed input %d + 1 mod (R+1)" % pos, "[%s]" % ", ".join(map(str, alt)), want))
        return out
    if f == "game":
        wins = [list(w) for w in key["wins"]]
        moves = _game_moves(key)
        if len(moves) > C11_GAME_MOVES:   # large base levels: an even spread of the legal moves, and every winning move
            step = len(moves) / float(C11_GAME_MOVES)
            moves = [moves[int(i * step)] for i in range(C11_GAME_MOVES)] + \
                [(t, mv) for t, mv in moves if mv in wins]
        return [("move %s" % text, text, 1 if mv in wins else 0) for text, mv in moves]
    return []


def c11_level(f, lv):
    """(problems, answers graded) for one family and ladder level, seeds 1-3."""
    mod = ladder.family(f)
    probs, n = [], 0
    for rep in REPS:
        key = ladder.instance(f, lv, rep)["key"]
        cases = [("reference", mod.reference(key), "full")]
        cases += [("wrong '%s'" % lab, ans, "less") for lab, ans in mod.wrong(key)]
        try:
            cases += _perturbed(f, lv, rep)
        except Exception as e:
            probs.append("%s-L%d r%d: perturbed reference failed: %s: %s" % (f, lv, rep, type(e).__name__, e))
        for label, ans, want in cases:
            if isinstance(want, str) and want not in ("full", "less"):
                probs.append("%s-L%d r%d %s: %s" % (f, lv, rep, label, want))
                continue
            p, got = _c11_one(f, lv, rep, label, ans, want)
            probs += p
            n += 1
            if got and f in ("unlock", "game") and label.startswith("wrong"):
                wk = got[2]   # the labels 6.2 / 6.3 name for the generator's own wrong answers
                if ("every gate but the last" in label and wk != "near-unlock") or \
                        ("out of range" in label and wk != "out-of-range") or \
                        ("illegal" in label and wk != "illegal") or \
                        ("a decoy under" in label and not str(wk).startswith("decoy-")):
                    probs.append("%s-L%d r%d %s: wrong_kind %s" % (f, lv, rep, label, wk))
    return probs, n


def c11_levels(f, slow):
    top = ladder.manifest_top(f) if slow else ladder.LEVELS
    return list(range(1, top + 1))


def c11_weight(f, lv):
    return {"spec": 30, "spec2": 20, "logic2": 6 if lv > 8 else 2, "count2": 4 if lv > 10 else 1}.get(f, 1)


# C12
C12_IGNORE = {"i", "sub", "sub_total", "sub_right", "level", "fam_level", "rep", "score", "gates", "gates_passed",
              "cells", "cells_right", "passed", "readable"}   # counts and indices by schema, never an answer value


def _secrets(f, key, ref):
    """Values of the key that must not appear in the score dict (beyond what the reply itself says)."""
    if f == "count2":
        return [key["line"], key["ring"], key["necklace"]]
    if f == "logic2":
        h = key["houses"]
        return [h] + [list(x) for x in h] + [[x[c] for x in h] for c in range(len(h[0]))]
    if f == "spec2":
        return list(key["expect"][:20])
    if f == "unlock":
        return [list(key["ref"])]
    if f == "game":
        return [list(w) for w in key["wins"]] + [ref]
    out = [ref] if len(ref) >= 4 else []
    try:
        v = json.loads(ref)
        if isinstance(v, (list, dict)):
            out.append(v)
    except ValueError:
        pass
    return out


def _nodes(x, path=()):
    yield path, x
    if isinstance(x, dict):
        for k, v in x.items():
            if k not in C12_IGNORE:
                for y in _nodes(v, path + (k,)):
                    yield y
    elif isinstance(x, list):
        for i, v in enumerate(x):
            for y in _nodes(v, path + (i,)):
                yield y


def _ints(text):
    return [int(t) for t in re.findall(r"\d+", re.sub(r"(?<=\d)[,_ ](?=\d{3}\b)", "", text))]


def _in_reply(s, reply):
    """Whether the reply itself states s (so `parsed` may hold it)."""
    low = reply.lower()
    if isinstance(s, bool):
        return False
    if isinstance(s, int):
        return s in _ints(reply)
    if isinstance(s, str):
        return s.lower() in low
    if isinstance(s, list) and s and all(isinstance(x, int) and not isinstance(x, bool) for x in s):
        ints = _ints(reply)
        return any(sorted(ints[i:i + len(s)]) == sorted(s) for i in range(len(ints) - len(s) + 1))
    if isinstance(s, list):
        flat = []
        for x in s:
            flat += [str(y) for y in x] if isinstance(x, list) else [str(x)]
        return bool(flat) and all(w.lower() in low for w in flat)
    return json.dumps(s, sort_keys=True) in reply


def leaks(f, key, ref, reply, d):
    """Key values found in score dict d: anywhere outside `parsed`, and inside `parsed` unless the reply states them."""
    out = []
    for s in _secrets(f, key, ref):
        js = json.dumps(s, sort_keys=True)
        for path, node in _nodes(d):
            if isinstance(node, bool) or not path:
                continue
            hit = json.dumps(node, sort_keys=True) == js or (
                isinstance(s, str) and len(s) >= 4 and isinstance(node, str) and s in node)
            if not hit:
                continue
            if path[0] == "parsed" and _in_reply(s, reply):
                continue
            out.append("%s holds %s" % ("/".join(map(str, path)), js[:40]))
            break
    return out


def _unreadable_reply(f):
    return "I could not finish this.\n" if ladder.family(f).ANSWER_KIND == "code" else "Working omitted.\n\nANSWER: ?\n"


def c12_family(f, levels):
    """(problems, replies) for one family: grade-one --json twice per reply, equal to score_reply here; no key value."""
    mod = ladder.family(f)
    probs, n = [], 0
    tmpd = tempfile.mkdtemp(prefix="c12-")
    try:
        for lv in levels:
            for rep in REPS:
                tag = "%s-L%d r%d" % (f, lv, rep)
                key = ladder.instance(f, lv, rep)["key"]
                ref = str(mod.reference(key))
                ws = mod.wrong(key)
                replies = [("reference", ladder.reply_text(f, ref), True)]
                replies += [("wrong '%s'" % lab, ladder.reply_text(f, a), False) for lab, a in ws]
                replies.append(("unreadable", _unreadable_reply(f), False))
                for i, (label, reply, want) in enumerate(replies):
                    n += 1
                    d = ladder.score_reply(f, lv, rep, reply)
                    for x in leaks(f, key, ref, reply, d):
                        probs.append("%s %s: the score dict %s" % (tag, label, x))
                    if d.get("passed") != want:
                        probs.append("%s %s: passed %s" % (tag, label, d.get("passed")))
                    if i > 1 and label != "unreadable":
                        continue   # the command line: reference and first wrong answer, and the unreadable reply
                    path = os.path.join(tmpd, "reply.txt")
                    with open(path, "w", encoding="utf-8") as fh:
                        fh.write(reply)
                    outs = []
                    for _ in range(2):
                        code, out, err = py("ladder.py", "grade-one", "--id", ladder.task_id(f, lv), "--rep", str(rep),
                                            "--reply", path, "--json", timeout=600)
                        outs.append((code, out))
                    if outs[0] != outs[1]:
                        probs.append("%s %s: grade-one --json differs between two runs" % (tag, label))
                    elif outs[0][1].strip() != json.dumps(d, sort_keys=True):
                        probs.append("%s %s: grade-one --json differs from score_reply in this process" % (tag, label))
                    elif outs[0][0] != (0 if want else 1):
                        probs.append("%s %s: grade-one --json exit %d" % (tag, label, outs[0][0]))
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)
    return probs, n


def c12_weight(f):
    return {"spec": 120, "spec2": 60, "logic2": 10, "induce": 10}.get(f, 4)


# C13
SOLVER_TOP = {"count2": 16, "logic2": 16, "spec2": 16}   # family levels the 10.3 solvers must pass (1-16)
C13_SECONDS = 60
C13_NEAR_MIN = {9: 0, 10: 3, 11: 6, 12: 10}   # UNLOCK X near-unlocks at least (10.2 claims sheet)


def c13_families():
    return [f for f in ladder.available() if f in SOLVER_TOP or f in ladder.XBASE]


def c13_levels(f):
    """Ladder levels above 8 of a 10.3 solver: X levels for UNLOCK and GAME; for the new families up to family level 16
    and up to the manifest top."""
    if f in ladder.XBASE:
        return list(X_LEVELS)
    top = max(ladder.manifest_top(f), SOLVER_TOP[f] - ladder.OFFSET.get(f, 0))
    return list(range(ladder.LEVELS + 1, top + 1))


def _c13_claims(v, f, lv, rep, prompt):
    """The 10.2 claims the solver confirms beyond the answer, compared with the generator's meta."""
    probs = []
    tag = "verify_%s L%d r%d" % (f, lv, rep)
    meta = ladder.instance(f, lv, rep)["meta"]
    if hasattr(v, "count_solutions"):
        c = v.count_solutions(prompt, 2)
        if c != 1:
            probs.append("%s: %s solutions" % (tag, c))
    probs += search_class_problems(v, f, lv, rep, prompt)
    if f == "unlock" and ladder.segment(f, lv) == "x":
        if hasattr(v, "passing_inputs"):
            got = v.passing_inputs(prompt, limit=10)
            if len(got) != 1:
                probs.append("%s: %d passing inputs (want exactly 1)" % (tag, len(got)))
        if hasattr(v, "near_unlocks"):
            near = v.near_unlocks(prompt)
            if near < C13_NEAR_MIN[lv] or near != meta.get("near_unlocks"):
                probs.append("%s: %d near-unlocks (generator %s, want >= %d)" % (tag, near, meta.get("near_unlocks"),
                                                                                C13_NEAR_MIN[lv]))
        else:
            probs.append("%s: no near_unlocks()" % tag)
    if f == "game" and ladder.segment(f, lv) == "x":
        if hasattr(v, "analyse_x") and hasattr(v, "check_x_claims"):
            a = v.analyse_x(prompt, run_method1=False)
            bad = [c for c, ok in v.check_x_claims(lv, a) if not ok]
            if bad:
                probs.append("%s: claims fail: %s" % (tag, "; ".join(bad)))
            if a["aperiodic"] == bool(meta.get("periodic")) or len(a["decoy_union"]) != meta.get("decoys"):
                probs.append("%s: aperiodic %s / %d decoys, generator periodic %s / %s decoys" % (
                    tag, a["aperiodic"], len(a["decoy_union"]), meta.get("periodic"), meta.get("decoys")))
        else:
            probs.append("%s: no analyse_x() / check_x_claims() (period_free, decoys)" % tag)
    return probs


def c13_part(f, rep):
    """(problems, solved) for one solver and seed on its levels above 8."""
    v = load_solver(f)
    if v is None:
        return [missing_solver(f)], 0
    probs, solved = [], 0
    for lv in c13_levels(f):
        prompt = ladder.full_prompt(f, lv, rep)
        t0 = time.time()
        try:
            reply = v.solve(prompt)
        except Exception as e:
            probs.append("verify_%s L%d r%d raised %s: %s" % (f, lv, rep, type(e).__name__, str(e)[:100]))
            continue
        dt = time.time() - t0
        ok, why = ladder.grade_reply(f, lv, rep, reply)
        if not ok:
            probs.append("verify_%s disagrees on %s-L%d r%d: %s" % (f, f, lv, rep, why))
        else:
            solved += 1
        if dt > C13_SECONDS:
            probs.append("verify_%s L%d r%d took %.0f s (limit %d)" % (f, lv, rep, dt, C13_SECONDS))
        try:
            probs += _c13_claims(v, f, lv, rep, prompt)
        except Exception as e:
            probs.append("verify_%s L%d r%d claims raised %s: %s" % (f, lv, rep, type(e).__name__, str(e)[:100]))
    return probs, solved


def c13_finish(results):
    probs, solved = [], 0
    for p, k, _ls in results:
        probs += [x for x in p if x not in probs]
        solved += k
    probs, pend = split_pending(probs)
    return probs, "%d instances above level 8 solved independently%s" % (solved, pend)


def main(argv=None):
    p = argparse.ArgumentParser(description="offline checks for the tier4 ladder suite")
    p.add_argument("--only", help="comma list, e.g. C1,C2")
    p.add_argument("--quick", action="store_true", help="skip C4's other Pythons and C7")
    p.add_argument("--slow", action="store_true", help="also C13, and C11 on levels 9-12")
    p.add_argument("--c5-child", help=argparse.SUPPRESS)
    a = p.parse_args(argv)
    if a.c5_child:
        return c5_child(a.c5_child)
    want = set(x.strip().upper() for x in a.only.split(",")) if a.only else None
    sel = lambda name: not want or name in want  # noqa: E731
    r = Report()
    tmp = tempfile.mkdtemp(prefix="check4-")
    os.environ.setdefault("TIER4_CACHE", os.path.join(tmp, "cache"))
    t_start = time.time()
    print("tier4 check4: families %s, levels 1-%d, reps %s" % (", ".join(ladder.available()), ladder.LEVELS,
                                                               ",".join(map(str, REPS))), flush=True)
    pool = Pool(max(2, os.cpu_count() or 2))

    def on_term(signum, _frame):  # a killed run: stop the children too, and say so
        kill_children()
        shutil.rmtree(tmp, ignore_errors=True)
        sys.stdout.write("check4: stopped by signal %d after %.0f s\n" % (signum, time.time() - t_start))
        sys.stdout.flush()
        os._exit(128 + signum)
    for sig in (getattr(signal, "SIGTERM", None), getattr(signal, "SIGHUP", None)):
        if sig is not None:
            try:
                signal.signal(sig, on_term)
            except (ValueError, OSError):
                pass
    try:
        # background: subprocess parts on the pool, longest first
        if sel("C0"):
            pool.add(400, Check(r, "C0", 1, lambda res: res[0]).part(0, c0))
        c4check = None
        if sel("C4"):
            c4check = Check(r, "C4", 1 + (0 if a.quick else len(C4_PYTHONS)), lambda res: c4_finish(res, a.quick))
            if not a.quick:
                for i, name in enumerate(C4_PYTHONS):
                    pool.add(400, c4check.part(1 + i, lambda name=name: c4_python(tmp, name)))
        if sel("C5"):
            parts = c5_parts()
            c5check = Check(r, "C5", len(parts), c5_finish)
            for i, part in enumerate(parts):
                # the solvers read prompts from the instance cache that C1 fills, so they wait for C1
                pool.add(c5_weight(part), c5check.part(i, lambda part=part: c5_run_part(part)),
                         gate="cache" if part[0] == "verify" else None)
        if sel("C7"):
            if a.quick:
                print("C7 skipped (--quick)", flush=True)
            else:
                c7check = Check(r, "C7", len(C7_SCRIPTS), lambda res: ([x for p in res for x in p], ""))
                for i, name in enumerate(C7_SCRIPTS):
                    pool.add(100, c7check.part(i, lambda name=name: c7_one(name)))
        if sel("C8"):
            c8check = Check(r, "C8", len(C8_CASES), lambda res: ([x for p in res for x in p], ""))
            for i, (reps, levels) in enumerate(C8_CASES):
                pool.add(5, c8check.part(i, lambda reps=reps, levels=levels: c8_one(tmp, reps, levels)))
        if sel("C9"):
            pool.add(50, Check(r, "C9", 1, lambda res: res[0]).part(0, c9))
        if sel("C10"):
            xf = [f for f in ladder.available() if f in C10_BOUNDS]
            c10check = Check(r, "C10", len(xf), c10_finish)
            for i, f in enumerate(xf):
                pool.add(20, c10check.part(i, lambda f=f: child_run("c10:%s:0" % f, "C10 child %s" % f)))
        if sel("C11"):
            parts11 = [(f, lv) for f in ladder.available() for lv in c11_levels(f, a.slow)]
            c11check = Check(r, "C11", len(parts11), lambda res: (
                [x for p_ in res for x in p_[0]], "%d answers graded" % sum(p_[1] for p_ in res)))
            for i, (f, lv) in enumerate(parts11):
                pool.add(c11_weight(f, lv), c11check.part(i, lambda f=f, lv=lv: child_run(
                    "c11:%s:%d" % (f, lv), "C11 child %s-L%d" % (f, lv))), gate="cache")
        if sel("C12"):
            fams12 = ladder.available()
            c12check = Check(r, "C12", len(fams12), lambda res: (
                [x for p_ in res for x in p_[0]], "%d replies, grade-one --json run twice" % sum(p_[1] for p_ in res)))
            for i, f in enumerate(fams12):
                pool.add(c12_weight(f), c12check.part(i, lambda f=f: child_run(
                    "c12:%s:%s" % (f, ",".join(map(str, LEVELS))), "C12 child %s" % f)), gate="cache")
        if sel("C13") and (a.slow or want):
            parts13 = [(f, rep) for f in c13_families() for rep in REPS]
            c13check = Check(r, "C13", len(parts13), c13_finish)
            for i, (f, rep) in enumerate(parts13):
                pool.add(100, c13check.part(i, lambda f=f, rep=rep: child_run(
                    "c13:%s:%d" % (f, rep), "C13 child %s r%d" % (f, rep),
                    timeout=len(c13_levels(f)) * 4 * C13_SECONDS + 300)))
        elif sel("C13"):
            print("C13 skipped (needs --slow)", flush=True)
        pool.start()
        # foreground, in this process: C1 fills the instance cache, then C2, C3, C4's gradings, C6
        if sel("C1"):
            Check(r, "C1", 1, lambda res: res[0]).part(0, lambda: c1(tmp))()
        pool.open("cache")
        if sel("C2"):
            Check(r, "C2", 1, lambda res: res[0]).part(0, lambda: c2(tmp))()
        if sel("C3"):
            Check(r, "C3", 1, lambda res: res[0]).part(0, lambda: c3(tmp))()
        if c4check is not None:
            c4check.part(0, lambda: c4_grading(tmp))()
        if sel("C6"):
            Check(r, "C6", 1, lambda res: res[0]).part(0, c6)()
        pool.wait()
    except KeyboardInterrupt:
        kill_children()
        print("check4: interrupted", flush=True)
        raise
    finally:
        kill_children()
        shutil.rmtree(tmp, ignore_errors=True)
    print("check4: wall %.0f s" % (time.time() - t_start))
    print("check4: %d failed" % len(r.failed), flush=True)
    return 1 if r.failed else 0


if __name__ == "__main__":
    sys.exit(main())
