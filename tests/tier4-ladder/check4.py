#!/usr/bin/env python3
"""Offline checks for the tier4 ladder suite (BUILD-SPEC section 6). No model is called. Python 3.8+, stdlib only.

  python3 check4.py                 every check, C0..C9
  python3 check4.py --only C1,C2    some checks
  python3 check4.py --quick         skip the slow ones (C4 other Pythons, C7 selftests)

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
C5_SPLIT_SELFCHECK = {"logic", "spec"}
C5_CHILD_TAG = "C5-CHILD "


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
        return {"induce": 60, "order": 10, "join": 6}.get(f, 4)
    return {"logic": 60, "spec": 40, "induce": 30}.get(f, 5)


def c5_selfcheck(f, levels):
    fails = ladder.family(f).selfcheck(levels=tuple(ladder.fam_level(f, lv) for lv in levels), seeds=REPS)
    return ["selfcheck %s: %s" % (f, x) for x in fails]


def c5_verify(f, reps):
    """(problems, solved) for family f's independent solver on the given reps."""
    probs = []
    vdir = os.path.join(HERE, "verify")
    if vdir not in sys.path:
        sys.path.insert(0, vdir)
    solved = 0
    try:
        v = importlib.import_module("verify_" + f)
    except ImportError:
        return ["no independent solver verify/verify_%s.py" % f], 0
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
    return probs, solved


def c5_child(spec):
    """Child mode: run one C5 part and print its result as one JSON line."""
    kind, f, arg = spec.split(":")
    if kind == "selfcheck":
        res = {"problems": c5_selfcheck(f, ladder.parse_range(arg, LEVELS)), "solved": 0}
    else:
        probs, solved = c5_verify(f, [int(x) for x in arg.split(",")])
        res = {"problems": probs, "solved": solved}
    sys.stdout.write(C5_CHILD_TAG + json.dumps(res) + "\n")
    sys.stdout.flush()
    return 0


def c5_run_part(part):
    """(problems, solved) from a child process running one part."""
    kind, f, arg = part
    spec = "%s:%s:%s" % (kind, f, ",".join(str(x) for x in arg) if kind == "selfcheck" else arg)
    label = "C5 child %s" % spec
    try:
        code, out, err = py("check4.py", "--c5-child", spec, timeout=3600)
    except subprocess.TimeoutExpired:
        return ["%s: timed out" % label], 0
    for line in reversed(out.splitlines()):
        if line.startswith(C5_CHILD_TAG):
            try:
                res = json.loads(line[len(C5_CHILD_TAG):])
                return [str(x) for x in res["problems"]], int(res["solved"])
            except (ValueError, KeyError, TypeError):
                break
    return ["%s: exit %d, no result: %s" % (label, code, (err or out).strip()[-300:])], 0


def c5_finish(results):
    probs, solved = [], 0
    for p, k in results:
        probs += [x for x in p if x not in probs]  # e.g. a missing solver is reported once, not once per rep
        solved += k
    return probs, "%d instances solved independently" % solved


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


def main(argv=None):
    p = argparse.ArgumentParser(description="offline checks for the tier4 ladder suite")
    p.add_argument("--only", help="comma list, e.g. C1,C2")
    p.add_argument("--quick", action="store_true", help="skip C4's other Pythons and C7")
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
