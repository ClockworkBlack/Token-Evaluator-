#!/usr/bin/env python3
"""Offline checks for the tier4 ladder suite (BUILD-SPEC section 6). No model is called. Python 3.8+, stdlib only.

  python3 check4.py                 every check, C0..C8
  python3 check4.py --only C1,C2    some checks
  python3 check4.py --quick         skip the slow ones (C4 other Pythons, C7 selftests)

C0 manifest      every default prompt and key hash equals manifest.json
C1 reference     reference replies grade n/n (reps 1-3)
C2 wrong         every wrong answer fails its own task, and a folder of wrong replies grades 0/n
C3 robustness    empty, no ANSWER line, two ANSWER lines (last wins), junk, a 5 MB reply, SPEC code that loops,
                 raises or prints: no traceback, line 1 always `<folder> k/n`
C4 determinism   two gradings byte-identical; `manifest --check` passes under python3.11, 3.12 and 3.13
C5 two-way       every family selfcheck() is empty (levels 1-8, seeds 1-3) and every independent solver passes
C6 hygiene       no reference answer occurs in its prompt; no prompt names a file or path; prompt sizes
C7 harness       selftest_eval.py and selftest.py report 0 failed
C8 dry-run       evaluate.py --dry-run counts equal families x levels x reps

Exit 0 when nothing failed. Last line: `check4: N failed` (N = number of failed checks).
"""
import argparse
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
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


def run(cmd, timeout=600, env=None):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                       timeout=timeout, cwd=HERE, env=env)
    return p.returncode, p.stdout, p.stderr


def py(*args, **kw):
    return run([sys.executable, os.path.join(HERE, args[0])] + list(args[1:]), **kw)


class Report:
    def __init__(self):
        self.failed = []

    def check(self, name, problems, note=""):
        if problems:
            self.failed.append(name)
            print("%s FAIL  %d problem(s)%s" % (name, len(problems), ("  " + note) if note else ""))
            for line in problems[:25]:
                print("    " + line)
            if len(problems) > 25:
                print("    ... %d more" % (len(problems) - 25))
        else:
            print("%s ok%s" % (name, ("    " + note) if note else ""))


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
    code, out, err = py("ladder.py", "manifest", "--check")
    return ([] if code == 0 else [(out + err).strip()[:400]]), out.strip()


def c1(tmp):
    probs, total = [], 0
    for rep in REPS:
        d = os.path.join(tmp, "c1-%d" % rep)
        code, out, err = py("ladder.py", "reference", "--rep", str(rep), "--out", d)
        if code:
            probs.append("reference rep %d: %s" % (rep, err.strip()[-200:]))
            continue
        code, out, err = grade_folder(d)
        s = score_of(out)
        total += s[1] if s else 0
        if not s or s[0] != s[1]:
            probs.append("rep %d graded %s: %s" % (rep, s, " ".join(l for l in out.splitlines()[3:8])))
    return probs, "%d reference replies" % total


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


def c4(tmp, quick):
    probs = []
    d = os.path.join(tmp, "c4")
    py("ladder.py", "reference", "--rep", "2", "--out", d, "--wrong", "1")
    a, b = grade_folder(d)[1], grade_folder(d)[1]
    if a != b:
        probs.append("two gradings of the same folder differ")
    pythons = []
    if not quick:
        for name in ("python3.11", "python3.12", "python3.13"):
            exe = shutil.which(name)
            if not exe:
                probs.append("%s not found" % name)
                continue
            pythons.append(name)
            env = dict(os.environ, TIER4_CACHE=os.path.join(tmp, "cache-" + name))
            code, out, err = run([exe, os.path.join(HERE, "ladder.py"), "manifest", "--check"], timeout=1800, env=env)
            if code:
                probs.append("%s: %s" % (name, (out + err).strip()[:300]))
    return probs, ("manifest checked under " + ", ".join(pythons)) if pythons else "other Pythons skipped (--quick)"


def c5():
    probs = []
    for f in ladder.available():
        fails = ladder.family(f).selfcheck(levels=tuple(ladder.fam_level(f, lv) for lv in LEVELS), seeds=REPS)
        probs += ["selfcheck %s: %s" % (f, x) for x in fails]
    vdir = os.path.join(HERE, "verify")
    if vdir not in sys.path:
        sys.path.insert(0, vdir)
    solved = 0
    for f in ladder.available():
        try:
            v = importlib.import_module("verify_" + f)
        except ImportError:
            probs.append("no independent solver verify/verify_%s.py" % f)
            continue
        for rep in REPS:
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
    print("    prompt sizes, rep 1 (tokens ESTIMATED at %.2f chars per token):" % CHARS_PER_TOKEN)
    for f in ladder.available():
        row = [s for (g, _lv, s) in sizes if g == f]
        print("      %-7s %s" % (f, " ".join("%6d" % int(round(s / CHARS_PER_TOKEN)) for s in row)))
    return probs, ""


def c7():
    probs = []
    for name in ("selftest_eval.py", "selftest.py"):
        code, out, err = run([sys.executable, os.path.join(SCRIPTS, name)], timeout=3000)
        text = out + err
        m = re.findall(r"(\d+) failed", text)
        if code or not m or m[-1] != "0":
            probs.append("%s: exit %d, %s" % (name, code, (text.strip().splitlines() or ["no output"])[-1][:200]))
    return probs, ""


def c8():
    probs = []
    fams = ladder.available()
    for reps, levels in ((1, "1-8"), (2, "1-8"), (2, "2-5")):
        nlev = len(ladder.parse_range(levels, LEVELS))
        want = len(fams) * nlev * reps
        code, out, err = run([sys.executable, os.path.join(SCRIPTS, "evaluate.py"), "run", "--suite", "tier4",
                              "--models", "haiku", "--efforts", "low", "--reps", str(reps), "--levels", levels,
                              "--dry-run", "--out", tempfile.mkdtemp(prefix="c8-")], timeout=300)
        nums = [int(x) for x in re.findall(r"At most (\d+) model call", out + err)]
        if want not in nums:
            probs.append("reps %d levels %s: want %d calls, dry-run said %r" % (reps, levels, want, (out + err).strip()[-200:]))
    return probs, ""


def main(argv=None):
    p = argparse.ArgumentParser(description="offline checks for the tier4 ladder suite")
    p.add_argument("--only", help="comma list, e.g. C1,C2")
    p.add_argument("--quick", action="store_true", help="skip C4's other Pythons and C7")
    a = p.parse_args(argv)
    want = set(x.strip().upper() for x in a.only.split(",")) if a.only else None
    r = Report()
    tmp = tempfile.mkdtemp(prefix="check4-")
    os.environ.setdefault("TIER4_CACHE", os.path.join(tmp, "cache"))
    print("tier4 check4: families %s, levels 1-%d, reps %s" % (", ".join(ladder.available()), ladder.LEVELS, ",".join(map(str, REPS))))
    try:
        steps = [("C0", lambda: c0()), ("C1", lambda: c1(tmp)), ("C2", lambda: c2(tmp)), ("C3", lambda: c3(tmp)),
                 ("C4", lambda: c4(tmp, a.quick)), ("C5", c5), ("C6", c6), ("C7", c7), ("C8", c8)]
        for name, fn in steps:
            if want and name not in want:
                continue
            if a.quick and name == "C7":
                print("C7 skipped (--quick)")
                continue
            t0 = time.time()
            try:
                probs, note = fn()
            except Exception as e:
                probs, note = ["check crashed: %s: %s" % (type(e).__name__, e)], ""
            r.check(name, probs, (note + "  %.0f s" % (time.time() - t0)).strip())
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("check4: %d failed" % len(r.failed))
    return 1 if r.failed else 0


if __name__ == "__main__":
    sys.exit(main())
