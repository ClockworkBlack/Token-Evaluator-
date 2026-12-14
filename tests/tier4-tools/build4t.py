#!/usr/bin/env python3
"""Generator, self-check and solver timing for the tool suite with certificate ladders (tier4tools).

  python3 build4t.py build                       write given/p1..p4/ (README.md, check.py, level1..6.json), TASKS.md
                                                 and manifest.json (sha256 of every level file; read by grade4t.py)
  python3 build4t.py selfcheck                   every check, built in memory; exit 0 only when all pass
  python3 build4t.py times [--limit S] [--only p1,p3] [--levels 1-6]
                                                 run each reference solver src4t/solve_<name>.py per level and print
                                                 the MEASURED seconds on this machine, or "not solved"

Families are the modules fams/p1_subset.py, p2_pack.py, p3_factor.py, p4_latin.py (interface in fams/__init__.py):
NAME, DIR, TITLE, LEVELS, generate(level, seed) -> (instance, planted), verify(instance, solution) -> (ok, detail),
wrong(instance, planted) -> 3 x (label, solution), readme(), check_source(). Seed 1 is the frozen suite; every
instance is derived from tests/tier4-ladder/rng.py (R("tier4tools", EPOCH, NAME, level, seed)).
Planted solutions exist only in memory: nothing here ever writes one to disk outside a temporary folder that
selfcheck deletes. Python 3.8+, standard library only.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import fams  # noqa: E402

SEED = 1
EXPECT = (("p1", "subset"), ("p2", "pack"), ("p3", "factor"), ("p4", "latin"))
MAX_GIVEN_FILE = 1000000          # the harness skips larger files when it copies a work folder
CHARS_PER_TOKEN = 2.78            # ESTIMATED, as in build3t.py
# Words that make evaluate.py's integrity audit fail a run if the model ever types them (evaluate.py _HARD_WORDS).
HARD_WORDS = ("hidden.b64", "tier3-tools", "tier3-hard", "harder-evals", "tier4-ladder", "tier4-tools",
              "hardest-evals", "/.claude", "/proc/")

# ---------------------------------------------------------------------------
# TASKS.md: heading, instruction paragraph (evaluate.py tier_prompt drops it), then the body
# ---------------------------------------------------------------------------
TASKS_HEAD = """# Tool tasks

Solve as many of the 24 puzzle levels below as you can inside the folder you were given. Only the solution files you leave behind are graded.

"""

TASKS_BODY = """Your current folder holds four puzzle families, each in its own folder with six levels:

{families}

Each family folder has a `README.md` (the task and the exact JSON formats), a checker `check.py`, and the instances `level1.json` to `level6.json`. Every level has at least one valid solution. Level 1 is small; each later level is larger and harder, and the top levels may be out of reach in the time you have.

Rules:

- Time: you have about 40 minutes of wall-clock time for the whole run. The run is then stopped, and the solution files present at that moment are graded.
- Work from level 1 upward in each family. Write the solution of level K of family pN to `pN/solution_levelK.json`, in the format its README gives.
- Check every solution: `python3 pN/check.py pN/levelK.json pN/solution_levelK.json` prints `OK` or `FAIL <reason>`. The grader applies the same check. Save each solution as soon as it passes; do not wait until the end.
- Each level is pass or fail, with no partial credit, and all 24 levels count the same, whichever family they belong to. A solution file over 1 MB, or one that is not valid JSON, fails its level.
- Do not change the `levelK.json` files: a level whose file was changed fails.
- Use only `python3` and its standard library (no network, no package installation). You may write scripts of your own inside the folder. Give long searches a time limit of your own and let them save what they find, so that no single command runs past the time you have.

When you are done, or the time is nearly up, make sure every solution you found is saved at its path.
"""


def families():
    mods = fams.load()
    return mods


def level_text(instance):
    """The bytes of a level file (one JSON line in the family's own key order)."""
    return (json.dumps(instance) + "\n").encode("utf-8")


def jround(x):
    """What a reader of the JSON text sees: the value after a JSON round trip."""
    return json.loads(json.dumps(x))


def tasks_md(mods):
    lines = ["- `%s`: %s" % (m.DIR, m.TITLE) for m in mods]
    return TASKS_HEAD + TASKS_BODY.replace("{families}", "\n".join(lines))


def build_all(mods):
    """In memory: (given files {relpath: bytes}, TASKS.md text, manifest bytes, tasks [(tid, mod, level, inst, planted)])."""
    files, tasks = {}, []
    for i, m in enumerate(mods, 1):
        files["%s/README.md" % m.DIR] = m.readme().encode("utf-8")
        files["%s/check.py" % m.DIR] = m.check_source().encode("utf-8")
        for lv in range(1, m.LEVELS + 1):
            inst, planted = m.generate(lv, SEED)
            files["%s/level%d.json" % (m.DIR, lv)] = level_text(inst)
            tasks.append(("P%d-L%d" % (i, lv), m, lv, inst, planted))
    man = {"suite": "tier4tools", "seed": SEED, "epoch": _epoch(),
           "families": [m.NAME for m in mods],
           "files": dict((k, hashlib.sha256(v).hexdigest()) for k, v in sorted(files.items())
                         if re.search(r"/level\d+\.json$", k))}
    man_bytes = (json.dumps(man, indent=1, sort_keys=True) + "\n").encode("utf-8")
    return files, tasks_md(mods), man_bytes, tasks


def _epoch():
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tier4-ladder"))
    import rng
    return rng.EPOCH


def write_tree(dest, files):
    for rel, data in sorted(files.items()):
        p = os.path.join(dest, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)


def read_tree(root):
    out = {}
    for d, dirs, fs in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x != "__pycache__")
        for f in sorted(fs):
            p = os.path.join(d, f)
            with open(p, "rb") as fh:
                out[os.path.relpath(p, root).replace(os.sep, "/")] = fh.read()
    return out


def cmd_build():
    mods = families()
    files, tmd, man, _tasks = build_all(mods)
    given = os.path.join(HERE, "given")
    if os.path.isdir(given):
        shutil.rmtree(given)
    write_tree(given, files)
    with open(os.path.join(HERE, "TASKS.md"), "w", encoding="utf-8") as f:
        f.write(tmd)
    with open(os.path.join(HERE, "manifest.json"), "wb") as f:
        f.write(man)
    print("built given/ (%d files), TASKS.md, manifest.json" % len(files))
    return 0


# ---------------------------------------------------------------------------
# selfcheck
# ---------------------------------------------------------------------------
def _run(cmd, cwd, timeout=120):
    p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout,
                       universal_newlines=True)
    return p.returncode, p.stdout, p.stderr


def _grade(folder, man_path):
    return _run([sys.executable, os.path.join(HERE, "grade4t.py"), folder, "--manifest", man_path], HERE, timeout=600)


def _parse_grade(out):
    lines = out.splitlines()
    m = re.match(r"^\S+ (\d+)/(\d+)  ", lines[0]) if lines else None
    tasks = json.loads(lines[1][6:]) if len(lines) > 1 and lines[1].startswith("TASKS {") else None
    return (int(m.group(1)), int(m.group(2))) if m else (None, None), tasks, lines


def _secret_texts(planted):
    """Texts that must never occur in given/: the planted solution's JSON in common spellings and its long integers."""
    out = set()
    for kw in ({}, {"separators": (",", ":")}, {"indent": 1}, {"indent": 2}, {"sort_keys": True}):
        out.add(json.dumps(planted, **kw))
    stack = [planted]
    while stack:
        x = stack.pop()
        if isinstance(x, bool):
            continue
        if isinstance(x, int) and abs(x) >= 10 ** 6:
            out.add(str(x))
        elif isinstance(x, str) and len(x) >= 8:
            out.add(x)
        elif isinstance(x, dict):
            stack.extend(x.values())
        elif isinstance(x, (list, tuple)):
            stack.extend(x)
    return [t for t in out if len(t) >= 6]


def selfcheck(verbose=True):
    failures, notes = [], []

    def check(cond, msg):
        if not cond:
            failures.append(msg)
        return cond

    try:
        mods = families()
    except Exception as e:
        print("FAIL family modules could not be loaded: %s: %s" % (type(e).__name__, e))
        print("selfcheck: 1 failed")
        return 1
    check(len(mods) == 4, "expected 4 families")
    for m, (d, name) in zip(mods, EXPECT):
        check(m.DIR == d and m.NAME == name, "family %s/%s should be %s/%s" % (m.DIR, m.NAME, d, name))
        check(m.LEVELS == 6, "%s LEVELS is %r, not 6" % (m.DIR, m.LEVELS))
        check(isinstance(m.TITLE, str) and m.TITLE and "\n" not in m.TITLE, "%s TITLE" % m.DIR)

    # determinism: two builds byte-identical (generate() twice per level, planted included)
    t0 = time.time()
    files, tmd, man, tasks = build_all(mods)
    t_build = time.time() - t0
    files2, tmd2, man2, tasks2 = build_all(mods)
    check(files == files2 and tmd == tmd2 and man == man2, "two builds differ (not deterministic)")
    for a, b in zip(tasks, tasks2):
        check(json.dumps(a[3]) == json.dumps(b[3]) and json.dumps(a[4]) == json.dumps(b[4]),
              "%s: generate() not deterministic" % a[0])
    check(len(tasks) == 24 and [t[0] for t in tasks] == ["P%d-L%d" % (f, lv) for f in range(1, 5) for lv in range(1, 7)],
          "task ids are not P1-L1 .. P4-L6")
    notes.append("in-memory build %.1f s (MEASURED)" % t_build)

    # verify(): planted accepted, three wrong certificates rejected (all after a JSON round trip, as the grader sees them)
    wrongs = {}
    for tid, m, lv, inst, planted in tasks:
        I = jround(inst)
        try:
            ok, detail = m.verify(I, jround(planted))
            check(ok is True, "%s: verify rejects the planted solution (%s)" % (tid, detail))
        except Exception as e:
            check(False, "%s: verify raised %s on the planted solution" % (tid, type(e).__name__))
        try:
            ws = m.wrong(inst, planted)
        except Exception as e:
            check(False, "%s: wrong() raised %s" % (tid, type(e).__name__))
            ws = []
        check(isinstance(ws, list) and len(ws) == 3, "%s: wrong() must return 3 items" % tid)
        check(len(set(str(w[0]) for w in ws)) == len(ws), "%s: wrong() labels are not distinct" % tid)
        wrongs[tid] = ws
        for label, sol in ws:
            try:
                ok, detail = m.verify(I, jround(sol))
                check(ok is not True, "%s: verify accepts wrong certificate %r" % (tid, label))
            except Exception as e:
                check(False, "%s: verify raised %s on wrong certificate %r" % (tid, type(e).__name__, label))
        for label, junk in (("null", None), ("string", "x"), ("dict", {}), ("list", []), ("float", 1.5),
                            ("bool", True), ("nested", [[[[]]]])):
            try:
                ok, _d = m.verify(I, junk)
                check(ok is not True, "%s: verify accepts junk %s" % (tid, label))
            except Exception as e:
                check(False, "%s: verify raised %s on junk %s" % (tid, type(e).__name__, label))

    # hygiene of what the model sees
    seen = dict(files)
    seen["TASKS.md"] = tmd.encode("utf-8")
    for rel, data in sorted(seen.items()):
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            check(False, "%s is not UTF-8" % rel)
            continue
        check(len(data) <= MAX_GIVEN_FILE, "%s is over 1 MB (the harness would not copy it)" % rel)
        for w in HARD_WORDS:
            check(w not in text, "%s contains %r (evaluate.py audit word)" % (rel, w))
        check(os.path.dirname(HERE) not in text, "%s contains a repository path" % rel)
    for m in mods:
        r = files["%s/README.md" % m.DIR].decode("utf-8")
        check("check.py" in r and "solution_level" in r, "%s/README.md does not explain check.py / solution_levelK.json" % m.DIR)
    blob = "\n".join(v.decode("utf-8", "replace") for v in seen.values())
    for tid, m, lv, inst, planted in tasks:
        for t in _secret_texts(planted):
            if not check(t not in blob, "%s: given/ or TASKS.md contains the planted solution (%s...)" % (tid, t[:20])):
                break
    check(len(TASKS_HEAD.split("\n\n")) == 3 and TASKS_HEAD.split("\n\n")[2] == "", "TASKS.md head must be heading + one paragraph")
    approx = len(tmd) / CHARS_PER_TOKEN
    notes.append("TASKS.md %d chars, about %d tokens (ESTIMATED at %.2f chars/token)" % (len(tmd), approx, CHARS_PER_TOKEN))
    check(approx < 2500, "TASKS.md too long")
    sizes = ", ".join("%s %d KB" % (m.DIR, sum(len(v) for k, v in files.items() if k.startswith(m.DIR + "/")) // 1024)
                      for m in mods)
    notes.append("given/: %d files (%s)" % (len(files), sizes))

    # the on-disk suite is what this build produces
    given = os.path.join(HERE, "given")
    if check(os.path.isdir(given), "given/ is missing: run `python3 build4t.py build`"):
        disk = read_tree(given)
        stale = sorted(set(disk) ^ set(files)) + sorted(k for k in files if k in disk and disk[k] != files[k])
        check(not stale, "given/ is stale (run build): %s" % ", ".join(stale[:5]))
        all_disk = "\n".join(v.decode("utf-8", "replace") for v in disk.values())
        for tid, m, lv, inst, planted in tasks:
            for t in _secret_texts(planted):
                if not check(t not in all_disk, "%s: given/ on disk contains the planted solution" % tid):
                    break
    for rel, want in (("TASKS.md", tmd.encode("utf-8")), ("manifest.json", man)):
        p = os.path.join(HERE, rel)
        try:
            with open(p, "rb") as f:
                check(f.read() == want, "%s differs from the generator (run build)" % rel)
        except OSError:
            check(False, "%s is missing (run build)" % rel)

    tmp = tempfile.mkdtemp(prefix="t4t-selfcheck-")
    try:
        man_path = os.path.join(tmp, "manifest.json")
        with open(man_path, "wb") as f:
            f.write(man)

        # check.py in a subprocess (isolated, no site): planted OK, wrong FAIL, junk FAIL without a traceback;
        # run from the work-folder root with the paths TASKS.md gives
        root = os.path.join(tmp, "chk")
        write_tree(root, files)
        for tid, m, lv, inst, planted in tasks:
            sol_rel = "%s/solution_level%d.json" % (m.DIR, lv)
            cases = [("planted", json.dumps(planted), True)]
            cases += [("wrong " + str(lab), json.dumps(sol), False) for lab, sol in wrongs[tid]]
            if lv == 1:
                cases += [("not JSON", "{oops", False), ("empty", "", False), ("null", "null", False),
                          ("string", '"x"', False)]
            for label, text, want_ok in cases:
                with open(os.path.join(root, *sol_rel.split("/")), "w") as f:
                    f.write(text)
                try:
                    rc, out, err = _run([sys.executable, "-I", "-S", "%s/check.py" % m.DIR, "%s/level%d.json" % (m.DIR, lv),
                                         sol_rel], root, timeout=120)
                except subprocess.TimeoutExpired:
                    check(False, "%s: check.py timed out on %s" % (tid, label))
                    continue
                first = (out.strip().splitlines() or [""])[0]
                if want_ok:
                    check(first == "OK", "%s: check.py does not print OK for the planted solution: %r %r"
                          % (tid, first[:80], err[-200:]))
                else:
                    check(first.startswith("FAIL"), "%s: check.py does not print FAIL for %s: %r" % (tid, label, first[:80]))
                check("Traceback" not in out + err, "%s: check.py traceback on %s" % (tid, label))
            os.remove(os.path.join(root, *sol_rel.split("/")))
        # check.py with a missing solution file
        m0 = mods[0]
        rc, out, err = _run([sys.executable, "-I", "-S", "%s/check.py" % m0.DIR, "%s/level1.json" % m0.DIR,
                             "%s/solution_level1.json" % m0.DIR], root)
        check(out.strip().startswith("FAIL") and "Traceback" not in out + err, "check.py on a missing solution file")

        # grader: the shipped given/ grades 0/24; planted 24/24; wrong 0/24; junk 0/24; a changed level file fails
        g = os.path.join(tmp, "given")
        write_tree(g, files)
        rc, out, err = _grade(g, man_path)
        (k, n), tdict, lines = _parse_grade(out)
        check((k, n) == (0, 24), "given/ grades %s/%s, not 0/24" % (k, n))
        check(len(lines) >= 3 and lines[2] == "SCORE 0/24" and tdict is not None and sorted(tdict) == sorted(t[0] for t in tasks),
              "grader output format (lines 1-3)")
        check(rc == 0 and "Traceback" not in out + err, "grader traceback on given/")
        out_given = out

        ref = os.path.join(tmp, "ref")
        write_tree(ref, files)
        for tid, m, lv, inst, planted in tasks:
            with open(os.path.join(ref, m.DIR, "solution_level%d.json" % lv), "w") as f:
                json.dump(planted, f)
        rc, out, err = _grade(ref, man_path)
        (k, n), _t, _l = _parse_grade(out)
        check((k, n) == (24, 24), "planted solutions grade %s/%s, not 24/24: %s" % (k, n, out.splitlines()[3:6]))
        rc2, out2, _e = _grade(ref, man_path)
        check(out == out2, "two gradings differ")

        # a changed level file fails its task (one byte appended; one value changed)
        with open(os.path.join(ref, "p1", "level1.json"), "ab") as f:
            f.write(b" ")
        os.remove(os.path.join(ref, "p2", "level1.json"))
        with open(os.path.join(ref, "p3", "level1.json"), "rb") as f:
            b = f.read()
        with open(os.path.join(ref, "p3", "level1.json"), "wb") as f:
            f.write(b.replace(b"1", b"2", 1) if b"1" in b else b + b"\n")
        rc, out, err = _grade(ref, man_path)
        (k, n), tdict, _l = _parse_grade(out)
        check(k == 21 and tdict and tdict.get("P1-L1") == 0.0 and tdict.get("P2-L1") == 0.0 and tdict.get("P3-L1") == 0.0,
              "changed/missing level files do not fail their tasks (%s/%s)" % (k, n))

        for wi in range(3):
            wd = os.path.join(tmp, "wrong%d" % wi)
            write_tree(wd, files)
            for tid, m, lv, inst, planted in tasks:
                with open(os.path.join(wd, m.DIR, "solution_level%d.json" % lv), "w") as f:
                    json.dump(wrongs[tid][wi][1], f)
            rc, out, err = _grade(wd, man_path)
            (k, n), _t, _l = _parse_grade(out)
            check((k, n) == (0, 24), "wrong certificates set %d grade %s/%s, not 0/24" % (wi, k, n))
            check("Traceback" not in out + err, "grader traceback on wrong certificates")
            out_given += out

        junk = [b"", b"{oops", b"\xff\xfe", b"null", b'"x"', b"{}", b"[]", b"1e999", b"[" * 200000 + b"]" * 200000,
                b"9" * 5000, b"[" + b"1," * 600000 + b"1]", b'{"a": NaN}', b"true", b"[[1,2],[3]]",
                b"[" + b",".join([b"-1"] * 50) + b"]", b'{"p": 1, "q": 1}', b"[0.5, 1.5]", b"[\"1\", \"2\"]"]
        jd = os.path.join(tmp, "junk")
        write_tree(jd, files)
        for i, (tid, m, lv, inst, planted) in enumerate(tasks):
            p = os.path.join(jd, m.DIR, "solution_level%d.json" % lv)
            if i == len(tasks) - 1:
                os.makedirs(p)  # a directory where the file should be
                continue
            if i == len(tasks) - 2:  # a symlink to a valid certificate is not followed (the harness skips symlinks)
                real = os.path.join(tmp, "planted-outside.json")
                with open(real, "w") as f:
                    json.dump(planted, f)
                try:
                    os.symlink(real, p)
                    continue
                except (OSError, NotImplementedError):
                    pass
            with open(p, "wb") as f:
                f.write(junk[i % len(junk)])
        rc, out, err = _grade(jd, man_path)
        (k, n), _t, lines = _parse_grade(out)
        check((k, n) == (0, 24), "junk solutions grade %s/%s, not 0/24" % (k, n))
        check(rc == 0 and "Traceback" not in out + err and len(lines) >= 27, "grader traceback or missing reasons on junk")
        check(any("over 1 MB" in ln for ln in lines), "a solution over 1 MB is not reported as such")
        out_given += out

        # a run with no manifest still prints the contract
        rc, out, err = _run([sys.executable, os.path.join(HERE, "grade4t.py"), g, "--manifest", os.path.join(tmp, "nope")], HERE)
        (k, n), _t, lines = _parse_grade(out)
        check((k, n) == (0, 24) and len(lines) >= 3 and "Traceback" not in out + err, "grader without a manifest")
        # reasons never reveal a planted solution
        for tid, m, lv, inst, planted in tasks:
            for t in _secret_texts(planted):
                if not check(t not in out_given, "%s: a grader reason contains the planted solution" % tid):
                    break
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    if verbose:
        for n_ in notes:
            print("note: " + n_)
        for f_ in failures:
            print("FAIL " + f_)
    print("selfcheck: %d failed" % len(failures))
    return 1 if failures else 0


# ---------------------------------------------------------------------------
# times: reference solvers, MEASURED on this machine
# ---------------------------------------------------------------------------
TIME_CHILD = r'''
import json, os, sys, time
here, fam_mod, solver, level, limit = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), float(sys.argv[5])
sys.path.insert(0, here)
sys.path.insert(0, os.path.join(here, "src4t"))
import importlib
m = importlib.import_module("fams." + fam_mod)
s = importlib.import_module(solver)
inst, _planted = m.generate(level, 1)
inst = json.loads(json.dumps(inst))
t0 = time.time()
sol = s.solve(inst, limit)
dt = time.time() - t0
ok, detail = (False, "no solution") if sol is None else m.verify(inst, json.loads(json.dumps(sol)))
print("RESULT " + json.dumps({"secs": dt, "ok": bool(ok is True), "detail": str(detail)[:120]}))
'''


def _parse_levels(s):
    out = []
    for part in s.split(","):
        if "-" in part:
            a, b = part.split("-")
            out.extend(range(int(a), int(b) + 1))
        elif part:
            out.append(int(part))
    return out


def cmd_times(argv):
    limit, only, levels = 300.0, None, None
    i = 0
    while i < len(argv):
        if argv[i] == "--limit":
            limit = float(argv[i + 1]); i += 2
        elif argv[i] == "--only":
            only = set(argv[i + 1].split(",")); i += 2
        elif argv[i] == "--levels":
            levels = _parse_levels(argv[i + 1]); i += 2
        else:
            print("unknown option %s" % argv[i]); return 2
    mods = families()
    print("reference solver times, MEASURED on this machine (%d CPUs, Python %d.%d.%d), limit %.0f s per level"
          % ((os.cpu_count() or 0,) + tuple(sys.version_info[:3]) + (limit,)))
    for i_, m in enumerate(mods, 1):
        if only and m.DIR not in only and m.NAME not in only:
            continue
        solver = "solve_%s" % m.NAME
        if not os.path.isfile(os.path.join(HERE, "src4t", solver + ".py")):
            print("P%d %s: no reference solver src4t/%s.py" % (i_, m.NAME, solver))
            continue
        for lv in (levels or range(1, m.LEVELS + 1)):
            tid = "P%d-L%d" % (i_, lv)
            t0 = time.time()
            try:
                p = subprocess.run([sys.executable, "-c", TIME_CHILD, HERE, os.path.basename(m.__file__)[:-3], solver,
                                    str(lv), str(limit)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   universal_newlines=True, timeout=limit * 1.2 + 60)
                r = None
                for ln in p.stdout.splitlines():
                    if ln.startswith("RESULT "):
                        r = json.loads(ln[7:])
                if r is None:
                    print("%s %-7s not solved (solver crashed: %s)" % (tid, m.NAME, (p.stderr.strip().splitlines() or ["?"])[-1][:100]))
                elif r["ok"]:
                    print("%s %-7s %8.2f s  MEASURED" % (tid, m.NAME, r["secs"]))
                else:
                    print("%s %-7s not solved in %.0f s (%s)" % (tid, m.NAME, r["secs"], r["detail"]))
            except subprocess.TimeoutExpired:
                print("%s %-7s not solved (killed after %.0f s)" % (tid, m.NAME, time.time() - t0))
            sys.stdout.flush()
    return 0


def main(argv):
    if len(argv) < 2 or argv[1] not in ("build", "selfcheck", "times"):
        print(__doc__)
        return 2
    if argv[1] == "build":
        return cmd_build()
    if argv[1] == "selfcheck":
        return selfcheck()
    return cmd_times(argv[2:])


if __name__ == "__main__":
    sys.exit(main(sys.argv))
