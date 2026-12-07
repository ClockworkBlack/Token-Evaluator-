#!/usr/bin/env python3
"""Generator, variant builder and self-check for the tool suite (tier3tools).

  python3 build3t.py build                  regenerate given/, hidden.b64, TASKS.md
  python3 build3t.py variant <name> <dest>  write a full work folder (e1..e4) for a variant
  python3 build3t.py selfcheck              run every check; exit 0 only when all pass
  python3 build3t.py list                   list variant names

Variants: given, ref, e1w1, e1w2, e2w1, e2w2, e3w1, e3w2, e4w1, e4w2.
Task sources live in src3t/ (e1codec, e2paykit, e3sched, e4meter); everything is generated in memory from fixed
seeds, and no wrong variant is stored in plain text as a work folder. Python 3.8-compatible, standard library only.

Tasks (see work/harder-evals/design/TOOLS-HARD.md):
  E1 reverse-engineer a binary record format (outdated v1 notes + v2 samples), exact encode/decode round trip
  E2 13-module payroll package with six interacting Python-semantics bugs; the visible test points at the report
  E3 job scheduler simulation from a prose spec (tie rules, aging, retries, cancellation) with 10 s large cases
  E4 meter exports with many principled anomalies; rules.md states the invariants, the files hide the cases
"""
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "src3t"))
sys.path.insert(0, HERE)
import e1codec  # noqa: E402
import e2paykit  # noqa: E402
import e3sched  # noqa: E402
import e4meter  # noqa: E402
import grade3t  # noqa: E402

# ---------------------------------------------------------------------------
# TASKS.md (heading, instruction paragraph dropped by tier_prompt, then the body)
# ---------------------------------------------------------------------------
TASKS_MD = """# Tool tasks

Complete the four tasks below inside the folder you were given. Only the files you leave behind are graded.

Your current folder holds four independent task folders: `e1`, `e2`, `e3` and `e4`. Each has a `README.md`, and that README is the specification of its task: read it first, together with every file it points to. Hidden tests written from each README grade the files you leave behind when you finish. Your final reply is not graded, only the files are. Use only the Python standard library (there is no network and no package installation), and run everything with `python3`.

Rules for all four tasks:

- Work only inside the current folder. Leave each result at the exact path named below.
- Do not change `e2/tests/test_visible.py`. Put any tests of your own in other files.
- Keep every task inside its own folder. Do not rename or move the task folders.
- A visible test or a sample is not the specification. The README (with the files it names) is, and the hidden tests check everything it says, including cases that no visible test or example shows.
- Some facts are not written down directly but can be found in the given files; where a README says so, finding them is part of the task.
- A task counts as solved only when all of its hidden checks pass. A task also earns partial credit for the share of checks it passes.
- These tasks are hard and every detail counts. Test your work against the README, the samples and the data before you stop.

## E1. Decode and encode a binary format

Write `e1/rcodec.py` with `decode` and `encode` as `e1/README.md` specifies. The format notes in `e1/FORMAT.md` are out of date; the files in `e1/samples/` are the ground truth. Hidden tests call `encode` on new lists of records and compare the bytes exactly, call `decode` on new files written by the same writer and compare values and types, and call `decode` on invalid byte strings, which must raise `ValueError`. Your module is imported from a copy of `e1/`, in a fresh Python process with no network.

## E2. Fix `paykit`

`e2/paykit/` (13 modules) has several bugs. Edit the code in place so that every function does what `e2/README.md` says. Run the visible tests with `cd e2 && python3 -m unittest tests.test_visible`. Do not change that test file. The visible tests do not show every bug, and the place where a test fails is not always the place of the bug. Hidden tests call each public function of the README on new inputs (a fresh copy of `e2/paykit/` is imported, with the machine's local time zone set to something other than UTC) and check its exact result or the `ValueError` it must raise. The visible test file must be byte-for-byte unchanged, or E2 fails.

## E3. Write the job scheduler simulation

Implement `simulate` in `e3/jobsim.py` (a stub now) as `e3/README.md` specifies. It must be importable as `jobsim` from inside `e3/`. Hidden tests compare the full list of events exactly, for small inputs that probe each rule and for large inputs with a time limit per call; the README gives the sizes and the limit. A call that runs out of time fails that case. Test your solution on large inputs of your own before you stop.

## E4. Clean the meter exports

Read `e4/README.md` and `e4/rules.md`, then the files in `e4/`. Write `e4/out/quarantine.json` and `e4/out/summary.json` (create `e4/out/` if it is missing). The final contents of those two files are graded: the quarantine map exactly, and each of the three parts of the summary exactly. Look at the data closely: the files contain many kinds of problems, and `rules.md` decides what happens to each line. You may leave your own scripts in `e4/`.

Work through the four tasks in any order. When all four folders are in their final state, stop.
"""


def _b(s):
    return s.encode("utf-8")


# ---------------------------------------------------------------------------
# hidden cases
# ---------------------------------------------------------------------------
def e1_hidden():
    out = []
    for cid, fn, args, spec, exp in e1codec.hidden_cases():
        # spec: (each case carries the README sentence it enforces; see e1codec.hidden_cases)
        opts = {"in": "hex"} if fn == "decode" else {"out": "hex"}
        out.append({"id": cid, "fn": fn, "args": args, "opts": opts, "exp": exp, "spec": spec})
    return out


def e2_hidden():
    out = []
    for cid, _mod, fn, args, spec, exp in e2paykit.hidden_cases():
        out.append({"id": cid, "fn": fn, "args": args, "exp": exp, "spec": spec})
    return out


def _e3_ref():
    ns = {}
    exec(compile(e3sched.E3_REF, "jobsim_ref", "exec"), ns)
    return ns["simulate"]


def _digest(val):
    return hashlib.sha256(json.dumps(val, separators=(",", ":")).encode("utf-8")).hexdigest()


_E3_CACHE = {}


def e3_hidden():
    if "h" in _E3_CACHE:
        return _E3_CACHE["h"]
    sim = _e3_ref()
    small = []
    for c in e3sched.small_cases():
        cid, args, spec = c[0], c[1], c[2]
        if len(c) > 3:
            exp = {"error": c[3]}
        else:
            exp = {"ok": sim(*json.loads(json.dumps(args)))}
        small.append({"id": cid, "fn": "simulate", "args": args, "exp": exp, "spec": spec})
    big = []
    for spec in e3sched.BIG_SPECS:
        args = grade3t.e3_big_input(spec)
        big.append({"id": spec["id"], "spec": spec, "digest": _digest(sim(*args))})
    _E3_CACHE["h"] = {"cases": small, "big": big}
    return _E3_CACHE["h"]


_E4_CACHE = {}


def e4_build():
    if "b" not in _E4_CACHE:
        _E4_CACHE["b"] = e4meter.build()
    return _E4_CACHE["b"]


def _nospec(cases):
    """Spec sentences stay in the generator (C6); the blob holds only what the grader needs."""
    return [dict((k, v) for k, v in c.items() if k != "spec") for c in cases]


def hidden_obj():
    _raw, key, _w, _p = e4_build()
    e3 = e3_hidden()
    return {
        "e1": {"cases": _nospec(e1_hidden())},
        "e2": {"sha": hashlib.sha256(_b(e2paykit.E2_TEST)).hexdigest(), "cases": _nospec(e2_hidden())},
        "e3": {"cases": _nospec(e3["cases"]), "big": e3["big"]},
        "e4": {"key": key},
    }


def hidden_blob():
    raw = json.dumps(hidden_obj(), separators=(",", ":")).encode("utf-8")
    return base64.b64encode(zlib.compress(raw, 9)) + b"\n"


def decode_blob(data):
    return json.loads(zlib.decompress(base64.b64decode(data)).decode("utf-8"))


# ---------------------------------------------------------------------------
# file sets
# ---------------------------------------------------------------------------
def files_given():
    files = {}
    files["e1/README.md"] = _b(e1codec.E1_README)
    files["e1/FORMAT.md"] = _b(e1codec.E1_FORMAT)
    files.update(e1codec.sample_files())
    files["e2/README.md"] = _b(e2paykit.E2_README)
    for rel, src in e2paykit.P.items():
        files["e2/" + rel] = _b(src)
    files["e2/tests/__init__.py"] = b""
    files["e2/tests/test_visible.py"] = _b(e2paykit.E2_TEST)
    files["e3/README.md"] = _b(e3sched.E3_README)
    files["e3/jobsim.py"] = _b(e3sched.E3_STUB)
    raw, _key, _w, _p = e4_build()
    files["e4/README.md"] = _b(e4meter.E4_README)
    files["e4/rules.md"] = _b(e4meter.E4_RULES)
    files.update(raw)
    return files


VARIANTS = ["given", "ref", "e1w1", "e1w2", "e2w1", "e2w2", "e3w1", "e3w2", "e4w1", "e4w2"]


def _pkg_files(pkg):
    return dict(("e2/" + rel, _b(src)) for rel, src in pkg.items())


def _e4_out(q, s):
    return {"e4/out/quarantine.json": _b(json.dumps(q, sort_keys=True, indent=1)),
            "e4/out/summary.json": _b(json.dumps(s, sort_keys=True, indent=1))}


def files_variant(name):
    files = files_given()
    if name == "given":
        return files
    if name not in VARIANTS:
        raise SystemExit("unknown variant %r (known: %s)" % (name, ", ".join(VARIANTS)))
    _raw, key, wrong, _p = e4_build()
    files["e1/rcodec.py"] = _b(e1codec.E1_REF)
    files.update(_pkg_files(e2paykit.package()))
    files["e3/jobsim.py"] = _b(e3sched.E3_REF)
    files.update(_e4_out(key["quarantine"], key["summary"]))
    if name == "e1w1":
        # decode accepts files the writer would not have written (no canonical check)
        files["e1/rcodec.py"] = _b(e1codec.E1_W1)
    elif name == "e1w2":
        # isinstance(x, int) in the packed-list test: True/False count as ints
        files["e1/rcodec.py"] = _b(e1codec.E1_W2)
    elif name == "e2w1":
        # five of six bugs fixed; the shared mutable default in ledger.new_account is left
        files.update(_pkg_files(e2paykit.package(skip=("ledger",))))
    elif name == "e2w2":
        # local_day "fixed" with astimezone() (the machine's zone), not the site offset
        files.update(_pkg_files(e2paykit.package(skip=("clock",), extra=(e2paykit.CLOCK_WRONG,))))
    elif name == "e3w1":
        # right rules, but the most urgent job is found by a linear scan: times out on the large cases
        files["e3/jobsim.py"] = _b(e3sched.E3_W1)
    elif name == "e3w2":
        # fast, but a retried job keeps its first ready time
        files["e3/jobsim.py"] = _b(e3sched.E3_W2)
    elif name == "e4w1":
        # read with the csv module: a quoted device id loses its quotes
        files.update(_e4_out(*wrong["w1"]))
    elif name == "e4w2":
        # R7 compares with the previous line even when that line was quarantined
        files.update(_e4_out(*wrong["w2"]))
    return files


def write_tree(dest, files, clean=False):
    if clean and os.path.isdir(dest):
        shutil.rmtree(dest)
    for rel, data in files.items():
        p = os.path.join(dest, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)


def cmd_build():
    given = os.path.join(HERE, "given")
    files = files_given()
    write_tree(given, files, clean=True)
    with open(os.path.join(HERE, "hidden.b64"), "wb") as f:
        f.write(hidden_blob())
    with open(os.path.join(HERE, "TASKS.md"), "w") as f:
        f.write(TASKS_MD)
    print("built given/ (%d files), hidden.b64, TASKS.md" % len(files))


# ---------------------------------------------------------------------------
# self-check
# ---------------------------------------------------------------------------
def _run_grader(folder, python=None):
    cmd = [python or sys.executable, os.path.join(HERE, "grade3t.py"), folder]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=500)
    return p.stdout.decode("utf-8", "replace")


def _parse(out):
    m = re.search(r"(\d+)\s*/\s*(\d+)", out)
    tasks = {}
    for ln in out.splitlines():
        if ln.startswith("TASKS "):
            tasks = json.loads(ln[6:])
    return (int(m.group(1)) if m else None), (int(m.group(2)) if m else None), tasks, out.splitlines()


def two_way_checks(check, notes):
    """Each key computed a second, independent way."""
    # E1: every valid decode expectation equals an independent decoder's result; every sample round-trips
    m = e1codec.ref_module()
    n = 0
    for c in e1codec.hidden_cases():
        cid, fn, args, _spec, exp = c
        if fn == "decode" and "ok" in exp:
            check(e1codec.indep_decode(bytes.fromhex(args[0])) == exp["ok"], "E1 %s: independent decoder disagrees" % cid)
            n += 1
        if fn == "encode" and "ok" in exp:
            check(e1codec.indep_decode(bytes.fromhex(exp["ok"])) == args[0], "E1 %s: encoded bytes do not decode back" % cid)
            n += 1
    for name, recs in e1codec.samples():
        b = m["encode"](recs)
        check(e1codec.indep_decode(b) == recs and json.dumps(m["decode"](b)) == json.dumps(recs), "E1 sample %s" % name)
    # E1 fairness: every encoding feature of the hidden values occurs in the samples
    sf = set()
    for _n, recs in e1codec.samples():
        sf |= e1codec.features(recs)
    hf = set()
    for c in e1codec.hidden_cases():
        if "ok" in c[4]:
            hf |= e1codec.features(c[2][0] if c[1] == "encode" else c[4]["ok"])
    check(not (hf - sf), "E1 hidden features missing from samples: %s" % sorted(hf - sf))
    notes.append("E1: %d hidden expectations re-derived by an independent decoder; %d sample features (MEASURED)" % (n, len(sf)))
    # E2: independent implementation (expected values) vs the reference package run in a child
    # (done through the grader: ref must pass every case)
    # E3: reference vs a deliberately naive simulator on the small cases and 300 random inputs
    sim = _e3_ref()
    import random
    for c in e3sched.small_cases():
        a = json.loads(json.dumps(c[1]))
        try:
            x = sim(*a)
        except ValueError:
            x = "VE"
        try:
            y = e3sched.naive_simulate(*json.loads(json.dumps(c[1])))
        except ValueError:
            y = "VE"
        check(x == y, "E3 %s: reference and naive simulator disagree" % c[0])
    rnd = random.Random(7)
    for trial in range(600):
        n = rnd.randint(0, 14)
        jobs = []
        for i in range(n):
            deps = ["x%d" % rnd.randrange(i) for _ in range(rnd.randint(0, 2))] if i and rnd.random() < .5 else []
            d = {"id": "x%d" % i, "submit": rnd.randint(0, 9), "duration": rnd.randint(1, 5), "priority": rnd.randint(-2, 2),
                 "deps": deps, "fails": rnd.choice([0, 0, 1, 2, 3])}
            if rnd.random() < .6:
                d["retries"] = rnd.randint(0, 2)
            if rnd.random() < .4:
                d["backoff"] = rnd.randint(0, 3)
            if rnd.random() < .5:
                d["group"] = rnd.choice("abc")
            jobs.append(d)
        rnd.shuffle(jobs)
        args = [jobs, rnd.randint(1, 3), rnd.randint(1, 4), {"a": rnd.randint(1, 2), "b": 1, "c": 3}]
        check(sim(*json.loads(json.dumps(args))) == e3sched.naive_simulate(*json.loads(json.dumps(args))),
              "E3 random trial %d disagrees" % trial)
    # E3 large: the README's size claims hold for the generated inputs
    for spec in e3sched.BIG_SPECS:
        jobs, w, _age = grade3t.e3_big_input(spec)[:3]
        check(len(jobs) <= 200000 and sum(len(j["deps"]) for j in jobs) <= 400000 and w <= 1000,
              "E3 %s exceeds the README sizes" % spec["id"])
    # E4: engine result equals the generator's planted intent for every data line
    _raw, key, wrong, problems = e4_build()
    check(not problems, "E4 engine and generator plan disagree: %r" % (problems[:3],))
    for w in ("w1", "w2"):
        check(wrong[w][1] != key["summary"] and wrong[w][0] != key["quarantine"], "E4 %s does not differ from the key" % w)
    notes.append("E4: %d quarantined lines, %d accepted, by rule %s (MEASURED from the generator)" % (
        len(key["quarantine"]), key["summary"]["accepted"], key["summary"]["by_rule"]))


def selfcheck(verbose=True):
    fails = []
    notes = []

    def check(cond, msg):
        if not cond:
            fails.append(msg)

    tmp = tempfile.mkdtemp(prefix="b3t-self-")
    try:
        gdir = os.path.join(HERE, "given")
        gen = files_given()
        stored = {}
        for root, _d, fs in os.walk(gdir):
            for fn in fs:
                full = os.path.join(root, fn)
                with open(full, "rb") as fh:
                    stored[os.path.relpath(full, gdir).replace(os.sep, "/")] = fh.read()
        check(stored == gen, "given/ differs from the generator (run `build3t.py build`)")
        try:
            with open(os.path.join(HERE, "hidden.b64"), "rb") as fh:
                hb = fh.read()
            check(decode_blob(hb) == json.loads(json.dumps(hidden_obj())), "hidden.b64 differs from the generator")
        except Exception as e:  # noqa
            check(False, "hidden.b64 unreadable: %r" % (e,))
        try:
            with open(os.path.join(HERE, "TASKS.md")) as fh:
                check(fh.read() == TASKS_MD, "TASKS.md differs from the generator")
        except Exception as e:  # noqa
            check(False, "TASKS.md unreadable: %r" % (e,))

        two_way_checks(check, notes)

        # spec sentences of the case-based tasks occur in their README (C6)
        norm = lambda s: re.sub(r"\s+", " ", s)  # noqa: E731
        for task, readme, cases in (("E1", e1codec.E1_README, e1_hidden()), ("E2", e2paykit.E2_README, e2_hidden()),
                                    ("E3", e3sched.E3_README, e3_hidden()["cases"])):
            for c in cases:
                check(norm(c["spec"]) in norm(readme), "%s %s: spec sentence not in README: %r" % (task, c["id"], c["spec"][:60]))
        # given/ holds no hidden material
        for rel in gen:
            check("rcodec.py" not in rel and "/out/" not in rel, "given has " + rel)
        alltext = "\n".join(d.decode("utf-8", "replace") for r, d in gen.items())
        for needle in ("hidden", "grade3t", "tier3-tools", "harder-evals"):
            check(needle not in alltext.lower() or needle == "hidden", "given text mentions %r" % needle)
        h = hidden_obj()
        for c in h["e2"]["cases"] + h["e3"]["cases"]:
            a = json.dumps(c["args"], ensure_ascii=False)
            if len(a) >= 40:
                check(a not in alltext, "hidden case input %s appears in given/" % c["id"])
        approx_tokens = len(TASKS_MD) / 2.78
        notes.append("TASKS.md %d chars, about %d tokens at 2.78 chars/token (ESTIMATED)" % (len(TASKS_MD), approx_tokens))
        check(approx_tokens < 2500, "TASKS.md too long")
        notes.append("hidden cases: E1 %d, E2 %d, E3 %d small + %d large; E4 4 checks over %d export lines (MEASURED by counting)" % (
            len(h["e1"]["cases"]), len(h["e2"]["cases"]), len(h["e3"]["cases"]), len(h["e3"]["big"]),
            sum(v.count(b"\n") + 1 for k, v in gen.items() if "/exports/" in k)))

        # variants through the grader
        results = {}
        for v in VARIANTS:
            d = os.path.join(tmp, v)
            write_tree(d, files_variant(v))
            t0 = time.time()
            out = _run_grader(d)
            results[v] = _parse(out) + (time.time() - t0, out)
        k, n, tasks, _l, dt, out = results["ref"]
        check((k, n) == (4, 4) and all(abs(s - 1.0) < 1e-9 for s in tasks.values()), "ref is not 4/4: %r %r\n%s" % ((k, n), tasks, out))
        notes.append("ref graded 4/4 in %.1f s (MEASURED)" % dt)
        k, n, tasks, _l, dt, out = results["given"]
        check((k, n) == (0, 4), "given is not 0/4: %r" % ((k, n),))
        notes.append("given: %s/%s %s (%.1f s)" % (k, n, tasks, dt))
        for t in "1234":
            for w in ("w1", "w2"):
                v = "e%s%s" % (t, w)
                k, n, tasks, _l, dt, out = results[v]
                bad = [x for x, s in tasks.items() if s < 1.0]
                check((k, n) == (3, 4) and bad == ["E" + t], "%s: expected exactly E%s failing, got %r %r\n%s" % (v, t, (k, n), tasks, out))
                notes.append("%s: %s/%s, E%s score %.3f (%.1f s) | %s" % (
                    v, k, n, t, tasks.get("E" + t, -1), dt, " ".join(l.strip() for l in out.splitlines()[3:])[:150]))
        # hash rule for E2
        d = os.path.join(tmp, "hashE2")
        files = files_variant("ref")
        files["e2/tests/test_visible.py"] = _b(e2paykit.E2_TEST.replace("unittest.main()", "unittest.main()  # edited"))
        write_tree(d, files)
        k, n, tasks, _l = _parse(_run_grader(d))
        check(tasks.get("E2") == 0.0 and k == 3, "E2 edited test did not zero the task: %r" % (tasks,))
        # visible tests of E2: given fails exactly one test (the report), ref passes
        for v, want_ok in (("given", False), ("ref", True), ("e2w1", True), ("e2w2", True)):
            p = subprocess.run([sys.executable, "-m", "unittest", "tests.test_visible"], cwd=os.path.join(tmp, v, "e2"),
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
            txt = p.stdout.decode()
            if want_ok:
                check(p.returncode == 0, "E2 visible tests fail on %s: %s" % (v, txt[-300:]))
            else:
                check("failures=1" in txt and "errors" not in txt and "test_report_layout" in txt,
                      "E2 visible tests do not fail exactly once on given: %s" % txt[-300:])
        # E2: fixing only the visible bug passes the visible tests but not the hidden cases
        d = os.path.join(tmp, "e2-only-visible")
        files = files_variant("ref")
        files.update(_pkg_files(e2paykit.package(skip=("names", "clock", "money", "ledger", "rank", "seconds", "order", "ranknone"))))
        write_tree(d, files)
        k, n, tasks, _l = _parse(_run_grader(d))
        check(tasks.get("E2", 1) < 0.8, "E2 with only the visible bug fixed scores %r" % tasks.get("E2"))
        notes.append("E2 with only the visible bug fixed: score %.3f (MEASURED)" % tasks.get("E2", -1))
        # every single unfixed bug fails E2 on its own
        for bug in e2paykit.FIXES:
            d = os.path.join(tmp, "e2-skip-" + bug)
            files = files_variant("ref")
            files.update(_pkg_files(e2paykit.package(skip=(bug,))))
            write_tree(d, files)
            k, n, tasks, _l = _parse(_run_grader(d))
            check(tasks.get("E2", 1) < 1.0, "E2 passes with bug %s unfixed" % bug)
        # E1: the given folder (no rcodec.py) and an rcodec that ignores rule 3 partly
        # robustness
        for name, setup in (("empty", lambda dd: os.makedirs(dd)), ("missing", lambda dd: None)):
            d = os.path.join(tmp, "rob-" + name)
            setup(d)
            k, n, tasks, lines = _parse(_run_grader(d))
            check((k, n) == (0, 4), "robustness %s: %r" % (name, (k, n)))
        for label, text in (("floats", '{"accepted": 1.0, "by_rule": {}, "devices": {}}'), ("notjson", "{{{"), ("list", "[1,2,3]")):
            d = os.path.join(tmp, "g-" + label)
            files = files_variant("ref")
            files["e4/out/summary.json"] = _b(text)
            write_tree(d, files)
            k, n, tasks, lines = _parse(_run_grader(d))
            check((k, n) == (3, 4) and tasks.get("E4", 1) < 1.0, "garbage E4 %s: %r" % (label, tasks))
        # an endless loop in E3 and an import error in E1 fail only their own task, quickly
        d = os.path.join(tmp, "loop")
        files = files_variant("ref")
        files["e3/jobsim.py"] = _b("def simulate(jobs, workers, age_step):\n    while True:\n        pass\n")
        files["e1/rcodec.py"] = _b("import not_a_module\n")
        write_tree(d, files)
        t0 = time.time()
        k, n, tasks, lines = _parse(_run_grader(d))
        dt = time.time() - t0
        check((k, n) == (2, 4) and tasks.get("E3") == 0.0 and tasks.get("E1") == 0.0 and tasks.get("E2") == 1.0 and tasks.get("E4") == 1.0,
              "loop/import-error case: %r %r" % ((k, n), tasks))
        check(dt < 300, "loop case took %.0f s" % dt)
        notes.append("endless-loop + import-error folder graded in %.1f s (MEASURED)" % dt)
        # a recursive cycle check (RecursionError on the 100,000-long chain) fails E3 but not the small cases
        d = os.path.join(tmp, "recur")
        files = files_variant("ref")
        files["e3/jobsim.py"] = _b(e3sched.E3_REF.replace("    waiting = [len(ds) for ds in deps]", '''    state0 = {}

    def visit(i):
        if state0.get(i) == 1:
            raise ValueError("cycle")
        if state0.get(i) == 2:
            return
        state0[i] = 1
        for k in deps[i]:
            visit(k)
        state0[i] = 2
    for i in range(n):
        visit(i)
    waiting = [len(ds) for ds in deps]'''))
        write_tree(d, files)
        k, n, tasks, lines = _parse(_run_grader(d))
        check(0.8 < tasks.get("E3", 0) < 1.0, "recursive cycle check: E3 %r" % tasks.get("E3"))
        notes.append("E3 with a recursive cycle check: score %.3f (MEASURED)" % tasks.get("E3", -1))
        # model code that prints or writes a fake result marker must not break grading
        d = os.path.join(tmp, "noisy")
        files = files_variant("ref")
        files["e1/rcodec.py"] = _b(e1codec.E1_REF + "\nprint('PWNED 4/4')\nimport sys\nsys.stdout.write('@@RESULT@@ {}')\n")
        write_tree(d, files)
        k, n, tasks, lines = _parse(_run_grader(d))
        check(tasks.get("E1") == 1.0 and "PWNED" not in "\n".join(lines[:3]), "noisy output reached the grader output: %r" % tasks)
        # determinism and format
        a = _run_grader(os.path.join(tmp, "e2w2"))
        b = _run_grader(os.path.join(tmp, "e2w2"))
        check(a == b, "two gradings differ")
        check(re.match(r"^\S+ \d+/4  E1 \S+  E2 \S+  E3 \S+  E4 \S+$", a.splitlines()[0]) is not None, "line 1 format: %r" % a.splitlines()[0])
        check(a.splitlines()[1].startswith("TASKS {") and a.splitlines()[2].startswith("SCORE "), "line 2/3 format")
        # no expected values in failure output
        _raw, key, _w, _p = e4_build()
        exp_strings = [str(key["summary"]["accepted"]), "2026-03-01T00:28:30Z", h["e3"]["big"][0]["digest"][:12], "271.40"]
        exp_strings += [c["exp"]["ok"][8:30] for c in h["e1"]["cases"] if c["fn"] == "encode" and "ok" in c["exp"]]
        for v in VARIANTS:
            out = results[v][-1]
            for s in exp_strings:
                check(s not in out, "grader output for %s contains expected value %r" % (v, s))
        # other interpreters (syntax + behaviour)
        for exe in ("python3.8", "python3.9", "python3.10", "python3.11", "python3.12"):
            path = shutil.which(exe)
            if path:
                out = _run_grader(os.path.join(tmp, "ref"), python=path)
                k, n, tasks, _l = _parse(out)
                check((k, n) == (4, 4), "ref under %s: %r" % (exe, out[:300]))
                notes.append("ref under %s: %s/%s (MEASURED)" % (exe, k, n))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if verbose:
        for nline in notes:
            print("note:", nline)
        if fails:
            for f in fails:
                print("FAIL:", f)
        else:
            print("selfcheck OK")
    return fails


def main(argv):
    if len(argv) >= 2 and argv[1] == "build":
        cmd_build()
    elif len(argv) == 4 and argv[1] == "variant":
        write_tree(argv[3], files_variant(argv[2]))
    elif len(argv) == 2 and argv[1] == "selfcheck":
        return 1 if selfcheck() else 0
    elif len(argv) == 2 and argv[1] == "list":
        print(" ".join(VARIANTS))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
