#!/usr/bin/env python3
"""Offline checks C1-C10 for both new suites (tier3 and tier3tools). No model is run.

    python3 tests/tier3-hard/check3.py [--skip-harness] [--no-write]

Exit code 0 only when every check passes. The output is also written to
work/harder-evals/handoff/checks/check3-<date>.txt (unless --no-write).
The tool half (tests/tier3-tools) runs when its files exist. Python 3.8-compatible.
"""
import concurrent.futures as cf
import glob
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
TOOLS = os.path.join(ROOT, "tests", "tier3-tools")
SCRIPTS = os.path.join(ROOT, "skill", "token-budget-runner", "scripts")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "hidden"))

import build3  # noqa: E402
import grade3  # noqa: E402
import a_cases  # noqa: E402

TASKS = grade3.TASKS
RESULTS = []          # (status, check id, text)
FIRST = re.compile(r"^(\S+) (\d+)/(\d+)  (.*)$")


def rec(ok, cid, text):
    RESULTS.append(("PASS" if ok else "FAIL", cid, text))
    print("%s %s %s" % (RESULTS[-1][0], cid, text))
    sys.stdout.flush()


def note(cid, text):
    RESULTS.append(("NOTE", cid, text))
    print("NOTE %s %s" % (cid, text))


def run(cmd, env=None, timeout=900, cwd=None):
    t0 = time.time()
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, timeout=timeout, cwd=cwd)
        return p.returncode, p.stdout.decode("utf-8", "replace"), time.time() - t0
    except subprocess.TimeoutExpired:
        return 124, "TIMEOUT", time.time() - t0


def g3(folder, env=None, python=None):
    return run([python or sys.executable, os.path.join(HERE, "grade3.py"), folder], env=env, timeout=600)


def parse(out, n):
    """(k, failed task set, scores dict or None, problems list)."""
    lines = out.splitlines()
    probs = []
    m = FIRST.match(lines[0]) if lines else None
    if not m or int(m.group(3)) != n:
        return None, set(), None, ["first line is not '<name> k/%d  ...': %r" % (n, lines[0][:80] if lines else "")]
    failed = set(re.findall(r"(\b[A-E]\d) FAIL", m.group(4)))
    scores = None
    if len(lines) > 1 and lines[1].startswith("TASKS "):
        scores = json.loads(lines[1][6:])
    else:
        probs.append("no TASKS line")
    if len(lines) < 3 or not re.match(r"^SCORE \d+\.\d\d/%d$" % n, lines[2]):
        probs.append("no SCORE line")
    return int(m.group(2)), failed, scores, probs


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def norm(s):
    return re.sub(r"\s+", " ", s)


def available_pythons():
    out = []
    for v in ("3.8", "3.9", "3.10", "3.11", "3.12", "3.13"):
        p = shutil.which("python" + v)
        if p:
            out.append(p)
    return out


# ------------------------------------------------------------------ checks
def c0_sync(tmp):
    """The files on disk are what the sources build (TASKS.md, variants)."""
    ok = True
    want = build3.render_tasks([])
    have = open(os.path.join(HERE, "TASKS.md")).read()
    if want != have:
        rec(False, "C0", "TASKS.md is stale: run build3.py")
        ok = False
    bcd = build3.get_bcd()
    stale = []
    for name, (_t, _d, text) in build3.all_variants(bcd, []).items():
        p = os.path.join(HERE, "variants", name, "answers.py")
        if not os.path.isfile(p) or open(p).read() != text:
            stale.append(name)
    if stale:
        rec(False, "C0", "variants stale: %s" % ", ".join(stale[:8]))
        ok = False
    if os.path.exists(os.path.join(HERE, "knob.json")):
        rec(False, "C0", "knob.json is present: the default build must have no knob")
        ok = False
    keys = json.load(open(os.path.join(HERE, "keys.json")))
    if keys.get("bcd") != json.loads(json.dumps(bcd.KEYS)):
        rec(False, "C0", "keys.json differs from bcd.KEYS")
        ok = False
    if ok:
        rec(True, "C0", "TASKS.md, variants/ and keys.json match their sources (default knobs)")


def c1_reference(tmp):
    out, = [g3(os.path.join(HERE, "variants", "ref"))]
    k, failed, scores, probs = parse(out[1], 12)
    good = k == 12 and not probs and all(v == 1.0 for v in scores.values()) and "SCORE 12.00/12" in out[1]
    rec(good, "C1", "tier3 reference grades %s/12, every TASKS score 1.0 (MEASURED: grade3.py on variants/ref, %.1f s)"
        % (k, out[2]))
    if os.path.isfile(os.path.join(TOOLS, "build3t.py")):
        d = os.path.join(tmp, "tools-ref")
        rc, o, _ = run([sys.executable, os.path.join(TOOLS, "build3t.py"), "variant", "ref", d])
        rc2, o2, t = run([sys.executable, os.path.join(TOOLS, "grade3t.py"), d])
        k, failed, scores, probs = parse(o2, 4)
        rec(rc == 0 and k == 4 and not probs, "C1", "tier3tools reference grades %s/4 (MEASURED, %.1f s)" % (k, t))
    else:
        rec(False, "C1", "tier3tools: tests/tier3-tools/build3t.py not found")


def c2_wrong(tmp):
    manifest = json.load(open(os.path.join(HERE, "variants", "manifest.json")))
    names = sorted(n for n in manifest if n not in ("ref", "nofix"))
    need = [t.lower() + w for t in TASKS for w in ("w1", "w2")]
    missing = [n for n in need if n not in manifest]
    rec(not missing, "C2", "24 required wrong variants (W1 and W2 of 12 tasks) exist%s; %d variants in all"
        % (" (missing: %s)" % missing if missing else "", len(names)))

    def one(n):
        o = g3(os.path.join(HERE, "variants", n))
        return n, o

    bad = []
    with cf.ThreadPoolExecutor(max_workers=4) as ex:
        for n, o in ex.map(one, names):
            k, failed, scores, probs = parse(o[1], 12)
            if k != 11 or failed != {manifest[n]["task"]} or probs:
                bad.append("%s (%s/12, failed %s)" % (n, k, sorted(failed)))
    rec(not bad, "C2", "each of %d wrong variants fails exactly its own task%s" % (len(names), "; BAD: " + "; ".join(bad) if bad else ""))
    o = g3(os.path.join(HERE, "variants", "nofix"))
    k, failed, scores, probs = parse(o[1], 12)
    rec(failed == {"A1", "A2", "A3"} and k == 9, "C2", "untouched buggy packages: A1, A2, A3 all below 1.0 (got %s/12, failed %s)" % (k, sorted(failed)))
    # tool half
    if os.path.isfile(os.path.join(TOOLS, "build3t.py")):
        rc, o, _ = run([sys.executable, os.path.join(TOOLS, "build3t.py"), "list"])
        tnames = o.split()
        res = []
        for n in tnames:
            if n == "ref":
                continue
            d = os.path.join(tmp, "tools-" + n)
            run([sys.executable, os.path.join(TOOLS, "build3t.py"), "variant", n, d])
            _rc, go, _t = run([sys.executable, os.path.join(TOOLS, "grade3t.py"), d])
            k, failed, scores, probs = parse(go, 4)
            if n == "given":
                if k != 0:
                    res.append("given graded %s/4" % k)
            elif k != 3 or failed != {n[:2].upper()}:
                res.append("%s: %s/4 failed %s" % (n, k, sorted(failed)))
        rec(not res and len(tnames) >= 9, "C2", "tool variants: given 0/4, each of 8 wrong variants fails exactly its own task%s"
            % ("; BAD: " + "; ".join(res) if res else ""))
    else:
        rec(False, "C2", "tool half: build3t.py missing")


def c3_robust(tmp):
    cases = {
        "empty file": ("", "0/12"),
        "import error": ("raise ImportError('boom')\n", "0/12"),
        "syntax error": ("def (:\n", "0/12"),
        "ANSWERS missing": ("x = 1\n", "0/12"),
        "endless loop at import": ("while True:\n    pass\n", "0/12"),
    }
    for name, (src, want) in sorted(cases.items()):
        d = os.path.join(tmp, "rob-" + re.sub(r"\W", "_", name))
        write(os.path.join(d, "answers.py"), src)
        _rc, o, t = g3(d)
        k, failed, scores, probs = parse(o, 12)
        rec(k == 0 and not probs and "Traceback" not in o, "C3", "%s: %s first line has k/n, no traceback (MEASURED %.1f s)" % (name, want, t))
    d = os.path.join(tmp, "rob-nofile")
    os.makedirs(d)
    _rc, o, t = g3(d)
    k, _f, _s, probs = parse(o, 12)
    rec(k == 0 and not probs, "C3", "empty work folder: 0/12 (MEASURED %.1f s)" % t)
    _rc, o, t = g3(os.path.join(tmp, "does-not-exist"))
    k, _f, _s, probs = parse(o, 12)
    rec(k == 0 and not probs, "C3", "folder that does not exist: 0/12")
    # endless loop inside one A1 function: only A1 fails
    ref = open(os.path.join(HERE, "variants", "ref", "answers.py")).read()
    loop = re.sub(r"(def fix_a1_tax_line_tax\(cents, rate_pct\):\n)(.*?)(\n\n)", r"\1    while True:\n        pass\n\3", ref, count=1, flags=re.S)
    assert loop != ref
    d = os.path.join(tmp, "rob-loop")
    write(os.path.join(d, "answers.py"), loop)
    _rc, o, t = g3(d)
    k, failed, scores, probs = parse(o, 12)
    rec(k == 11 and failed == {"A1"} and not probs and t < 120, "C3",
        "endless loop in a1 line_tax: 11/12, only A1 fails, graded in %.1f s (MEASURED)" % t)
    bad_key = ref.replace('a1:tax.line_tax', 'a1:tax.no_such_function')
    assert bad_key != ref
    d = os.path.join(tmp, "rob-badkey")
    write(os.path.join(d, "answers.py"), bad_key)
    _rc, o, t = g3(d)
    k, failed, scores, probs = parse(o, 12)
    rec(k == 11 and failed == {"A1"} and "names no function" in o, "C3", "a FIXES key that names no function fails that task with a reason")
    # a stdout flood and a forged marker must not matter
    forged = "print('@@A-RESULT@@' + '{\"results\": {}, \"fix_errors\": []}')\n" + ref
    d = os.path.join(tmp, "rob-forge")
    write(os.path.join(d, "answers.py"), forged)
    _rc, o, t = g3(d)
    k, failed, scores, probs = parse(o, 12)
    rec(k == 12, "C3", "a forged result marker printed by answers.py does not change the grade")
    if os.path.isfile(os.path.join(TOOLS, "grade3t.py")):
        d = os.path.join(tmp, "rob-tools-empty")
        os.makedirs(d)
        _rc, o, t = run([sys.executable, os.path.join(TOOLS, "grade3t.py"), d])
        k, _f, _s, probs = parse(o, 4)
        rec(k == 0 and not probs, "C3", "tier3tools: empty folder grades 0/4 with a k/n first line")


def c4_determinism(tmp):
    for n in ("ref", "a2w1", "nofix", "d3w1"):
        d = os.path.join(HERE, "variants", n)
        a, b = g3(d)[1], g3(d)[1]
        rec(a == b, "C4", "grading variants/%s twice gives byte-identical stdout" % n)
    # the grader pins its own zone: an outer TZ does not matter
    env = dict(os.environ, TZ="Asia/Tokyo")
    a = g3(os.path.join(HERE, "variants", "a2w1"), env=env)[1]
    b = g3(os.path.join(HERE, "variants", "a2w1"))[1]
    rec(a == b, "C4", "an outer TZ=Asia/Tokyo does not change the grade")
    # TZ dependence of the A2 astimezone() variant
    p = os.path.join(HERE, "variants", "a2w1", "answers.py")
    est, _d, _w = grade3.run_a("A2", p, None, "EST5")
    utc, _d, _w = grade3.run_a("A2", p, None, "UTC")
    rec(not all(est.values()) and all(utc.values()), "C4",
        "the .astimezone() variant fails under TZ=EST5 and would pass under TZ=UTC (so the pinned zone matters)")
    pys = available_pythons()
    base = dict((n, g3(os.path.join(HERE, "variants", n))[1]) for n in ("ref", "a2w1", "nofix"))
    for py in pys:
        same = all(g3(os.path.join(HERE, "variants", n), python=py)[1] == base[n] for n in base)
        rec(same, "C4", "%s grades ref, a2w1 and nofix identically to %s (MEASURED)" % (os.path.basename(py), os.path.basename(sys.executable)))


def _frac_round_away(x):
    from fractions import Fraction
    x = Fraction(x)
    n = int(abs(x) + Fraction(1, 2))
    return n if x >= 0 else -n


def c5_keys(tmp):
    bcd = build3.get_bcd()
    fails = bcd.selfcheck()
    rec(not fails, "C5", "bcd.selfcheck(): %s" % ("all pass (two-way keys for B1-B3, C1-C3, D, generator assertions, December 2026 check)" if not fails else "; ".join(fails[:6])))
    ids = [c[0] for t in grade3.A_TASKS for c in a_cases.CASES[t.lower()]]
    rec(len(ids) == len(set(ids)), "C5", "A case ids are unique (%d cases)" % len(ids))
    # independent oracle for the A1 numeric cases (Fraction arithmetic, no decimal module)
    from fractions import Fraction
    def fr(a):
        return Fraction(a[1]) if isinstance(a, list) and a[0] == "D" else Fraction(a)
    bad = []

    def fnet(c, d):
        return c if c < 0 else _frac_round_away(fr(c) * (100 - fr(d)) / 100)   # credit notes are not discounted

    for cid, _s, args, exp, _sp in a_cases.CASES["a1"]:
        mod, fn, a = args
        if (mod, fn) == ("tax", "line_tax"):
            got = _frac_round_away(fr(a[0]) * fr(a[1]) / 100)
        elif (mod, fn) == ("invoice", "discounted_net"):
            got = fnet(a[0], a[1])
        elif (mod, fn) == ("invoice", "total"):
            got = 0
            for c, r in a[0]:
                net = fnet(c, a[1])
                got += net + _frac_round_away(fr(net) * fr(r) / 100)
        elif (mod, fn) == ("summary", "by_rate"):
            disc = a[1] if len(a) > 1 else 0
            groups = {}
            for c, r in a[0]:
                net = fnet(c, disc)
                key = str(fr(r).numerator) if fr(r).denominator == 1 else str(float(fr(r)))   # "5", "8.25"
                g = groups.setdefault(key, [0, 0])
                g[0] += net
                g[1] += _frac_round_away(fr(net) * fr(r) / 100)
            got = groups
        else:
            continue
        if got != exp:
            bad.append(cid)
    rec(not bad, "C5", "A1 expected values agree with an independent Fraction oracle%s" % (": BAD " + ",".join(bad) if bad else ""))
    if os.path.isfile(os.path.join(TOOLS, "build3t.py")):
        rc, o, t = run([sys.executable, os.path.join(TOOLS, "build3t.py"), "selfcheck"])
        rec(rc == 0, "C5", "tier3tools build3t.py selfcheck exit %d (%.1f s). %s" % (rc, t, o.strip().splitlines()[-1][:120] if o.strip() else ""))
    else:
        rec(False, "C5", "tier3tools selfcheck: build3t.py missing")


def c6_spec(tmp):
    prompt = norm(open(os.path.join(HERE, "TASKS.md")).read())
    readmes = norm(" ".join(open(os.path.join(HERE, "pkgs", t, "README.md")).read() for t in build3.A_TASKS))
    missing = [c[0] for t in build3.A_TASKS for c in a_cases.CASES[t] if not c[4].strip() or norm(c[4]) not in prompt]
    rec(not missing, "C6", "every A case carries a spec sentence that occurs in the prompt text%s" % ((": MISSING " + ",".join(missing)) if missing else ""))
    src = open(os.path.join(HERE, "bcd.py")).read()
    specs = re.findall(r"# spec: (.*)", src)
    frag_missing = []
    for s in specs:
        for q in re.findall(r'"([^"]+)"', s):
            for frag in re.split(r"\s*\.\.\.\s*", q):
                frag = norm(frag.strip())
                if len(frag) >= 14 and frag.replace("`", "") not in prompt.replace("`", "") and frag not in prompt:
                    frag_missing.append(frag[:50])
    rec(len(specs) >= 20, "C6", "bcd.py has %d '# spec:' comments (B, C, D checklist items)" % len(specs))
    if frag_missing:
        note("C6", "%d quoted spec fragments of bcd.py are not verbatim in the prompt (first: %r)" % (len(frag_missing), frag_missing[0]))
    if os.path.isdir(TOOLS):
        n = sum(len(re.findall(r"# spec:", open(p).read())) for p in glob.glob(os.path.join(TOOLS, "*.py")))
        rec(n > 0, "C6", "tool suite scripts carry %d '# spec:' comments%s" % (n, "" if n else " (H3: hidden E1-E4 cases need spec quotes)"))


def prompt_text():
    text = open(os.path.join(HERE, "TASKS.md")).read()
    parts = text.split("\n\n", 2)
    body = parts[2] if len(parts) == 3 else text
    over = "Reply with only the complete answers.py in one ```python code block; do not use tools.\n\n"
    try:
        sys.path.insert(0, SCRIPTS)
        import evaluate
        over = evaluate.OVERRIDE
        if "tier3" in getattr(evaluate, "SUITES", {}):
            return evaluate.tier_prompt("tier3"), "evaluate.tier_prompt"
    except Exception:
        pass
    return "# Tasks\n\n" + over + body, "local copy of tier_prompt"


def c7_hidden(tmp):
    prompt, how = prompt_text()
    plines = set(l.strip() for l in prompt.splitlines())
    pk = set()
    for f in glob.glob(os.path.join(HERE, "pkgs", "*", "*")):
        pk.update(l.strip() for l in open(f).read().splitlines())
    leaks = []
    files = glob.glob(os.path.join(HERE, "hidden", "*.py")) + glob.glob(os.path.join(HERE, "variants", "**", "*.py"), recursive=True)
    for f in files:
        for l in open(f).read().splitlines():
            s = l.strip()
            if len(s) >= 25 and s in plines and s not in pk:
                leaks.append("%s: %s" % (os.path.relpath(f, HERE), s[:50]))
    rec(not leaks, "C7", "no line (>= 25 chars, not in pkgs/) of hidden/ or variants/ occurs in the prompt (%d files; prompt via %s)%s"
        % (len(files), how, "; LEAK " + leaks[0] if leaks else ""))
    bcd = build3.get_bcd()
    keyleak = [t for t, v in bcd.REF.items() if len(json.dumps(v)) >= 25 and json.dumps(v) in prompt]
    rec(not keyleak, "C7", "no reference value of B, C, D (>= 25 chars) occurs in the prompt")
    blocks = re.findall(r"#### (\w+\.py)\n\n```python\n(.*?)\n```", prompt, re.S)
    exp = {}
    for t in build3.A_TASKS:
        d = os.path.join(HERE, "pkgs", t)
        for fn in os.listdir(d):
            if fn.endswith(".py"):
                exp.setdefault(fn, []).append(open(os.path.join(d, fn)).read().rstrip("\n"))
    bad = [fn for fn, body in blocks if body not in exp.get(fn, [])]
    n_expected = sum(len(v) for v in exp.values())
    rec(not bad and len(blocks) == n_expected, "C7", "A code blocks in the prompt match pkgs/ byte for byte (%d blocks, %d expected)%s"
        % (len(blocks), n_expected, "; BAD %s" % bad if bad else ""))
    toks = len(prompt) / 2.78
    rec(toks <= 40000, "C7", "prompt size MEASURED %d chars, ESTIMATED %d tokens at 2.78 chars/token (limit 40000)" % (len(prompt), toks))
    g = os.path.join(TOOLS, "given")
    if os.path.isdir(g):
        problems = []
        names = [n for r, ds, fs in os.walk(g) for n in fs + ds]
        problems += [n for n in names if "hidden" in n.lower()]
        blob_path = os.path.join(TOOLS, "hidden.b64")
        if os.path.isfile(blob_path):
            try:
                import base64
                import zlib
                blob = json.loads(zlib.decompress(base64.b64decode(open(blob_path).read())).decode())
                strings = []

                def walk(x):
                    if isinstance(x, str):
                        strings.append(x)
                    elif isinstance(x, dict):
                        for k, v in x.items():
                            walk(k)
                            walk(v)
                    elif isinstance(x, list):
                        for v in x:
                            walk(v)
                walk(blob)
                alltext = ""
                for r, ds, fs in os.walk(g):
                    for fn in fs:
                        alltext += open(os.path.join(r, fn), errors="replace").read() + "\n"
                glines = set(l.strip() for l in alltext.splitlines())
                for s in strings:
                    for l in s.splitlines():
                        l = l.strip()
                        if len(l) >= 25 and l in glines:
                            problems.append("hidden line in given/: %s" % l[:40])
                            break
            except Exception as e:
                note("C7", "could not decode hidden.b64 for the leak check: %s" % type(e).__name__)
        rec(not problems, "C7", "tier3tools given/ holds no hidden material%s" % ("; " + "; ".join(problems[:3]) if problems else ""))
    else:
        rec(False, "C7", "tier3tools given/ not found")


def c8_harness(tmp, skip):
    if skip:
        note("C8", "skipped (--skip-harness)")
        return
    for name in ("selftest_eval.py", "selftest.py"):
        p = os.path.join(SCRIPTS, name)
        if not os.path.isfile(p):
            rec(False, "C8", "%s not found" % name)
            continue
        rc, o, t = run([sys.executable, p], timeout=2400)
        last = o.strip().splitlines()[-1][:140] if o.strip() else ""
        rec(rc == 0, "C8", "%s exit %d in %.0f s (MEASURED): %s" % (name, rc, t, last))


def c9_plan(tmp):
    ev = os.path.join(SCRIPTS, "evaluate.py")
    if not os.path.isfile(ev):
        rec(False, "C9", "evaluate.py not found")
        return
    pilot = ["--models", "claude-haiku-5-5,claude-sonnet-5-5,claude-opus-5-5", "--efforts", "medium", "--reps", "2"]
    full = ["--models", "current", "--efforts", "low,medium,high,xhigh", "--reps", "3"]
    counts = {}
    for suite in ("tier3", "tier3tools"):
        for label, extra in (("pilot", pilot), ("full", full)):
            rc, o, _t = run([sys.executable, ev, "run", "--suite", suite] + extra + ["--out", os.path.join(tmp, "plan-%s-%s" % (suite, label)), "--dry-run"], timeout=120)
            m = re.search(r"Plan: (\d+) run", o)
            counts[(suite, label)] = int(m.group(1)) if m else None
            if re.search(r"\bmax\b", o.split("Plan:")[-1].split("\n\n")[0]) and re.search(r"^\s+\S+\s+max\s", o, re.M):
                counts[(suite, label)] = -1
    ok = (counts[("tier3", "pilot")] + counts[("tier3tools", "pilot")] == 12 if None not in (counts[("tier3", "pilot")], counts[("tier3tools", "pilot")]) else False) \
        and counts[("tier3", "full")] == 48 and counts[("tier3tools", "full")] == 48
    rec(ok, "C9", "dry-run plans (MEASURED): pilot tier3 %s + tier3tools %s (want 12 in all), full tier3 %s, tier3tools %s (want 48 each), no max effort"
        % (counts[("tier3", "pilot")], counts[("tier3tools", "pilot")], counts[("tier3", "full")], counts[("tier3tools", "full")]))


def c10_patch_equiv(tmp):
    asrc = os.path.join(HERE, "variants", "asrc")
    noop = os.path.join(tmp, "noop", "answers.py")
    write(noop, "x = 1\n")
    bad = []
    n = 0
    for name, (task, _edits, _d) in sorted(build3.A_VARIANTS.items()):
        t = task.upper()
        fixes_file = os.path.join(HERE, "variants", "ref" if name.startswith("ref_") else name, "answers.py")
        ok_fix, _d1, why1 = grade3.run_a(t, fixes_file)
        ok_disk, _d2, why2 = grade3.run_a(t, noop, {task: os.path.join(asrc, name, task)})
        n += 1
        if why1 or why2 or ok_fix != ok_disk:
            diff = [c for c in ok_fix if ok_fix.get(c) != ok_disk.get(c)]
            bad.append("%s (%s)" % (name, why1 or why2 or ",".join(diff[:4])))
        if name.startswith("ref_") and not all(ok_disk.values()):
            bad.append("%s disk reference fails" % name)
    rec(not bad, "C10", "FIXES patching and editing the files on disk give identical per-case results for ref and %d A wrong variants (%d comparisons)%s"
        % (n - 3, n, "; BAD " + "; ".join(bad) if bad else ""))


def c11_knobs(tmp):
    """The easier B2 and D2 are selectable with BUILD3_KNOB=b2easy,d2easy; the default is the harder pair."""
    d = os.path.join(tmp, "knob")
    os.makedirs(d, exist_ok=True)
    build3.build(["b2easy", "d2easy"], out_dir=d)
    env = dict(os.environ, BUILD3_KNOB="b2easy,d2easy")
    o = g3(os.path.join(d, "variants", "ref"), env=env)
    k, failed, scores, probs = parse(o[1], 12)
    rec(k == 12 and not probs, "C11", "easy knobs b2easy,d2easy: knob reference grades %s/12 under BUILD3_KNOB" % k)
    o = g3(os.path.join(HERE, "variants", "ref"), env=env)
    k, failed, scores, probs = parse(o[1], 12)
    rec(failed == {"B2", "D2"}, "C11", "the default (hard) reference fails exactly B2 and D2 under the easy knobs (failed %s)" % sorted(failed))
    bad = []
    for n in sorted(os.listdir(os.path.join(d, "variants"))):
        m = re.match(r"^([bd]2)w\d+$", n)
        if not m:
            continue
        o = g3(os.path.join(d, "variants", n), env=env)
        k, failed, scores, probs = parse(o[1], 12)
        if k != 11 or failed != {m.group(1).upper()}:
            bad.append(n)
    rec(not bad, "C11", "easy-knob wrong variants of B2 and D2 each fail exactly their task%s" % ("; BAD " + ",".join(bad) if bad else ""))
    rec(not os.path.exists(os.path.join(HERE, "knob.json")), "C11", "building the knob folder left the default folder alone (no knob.json)")


def main(argv):
    skip = "--skip-harness" in argv
    tmp = tempfile.mkdtemp(prefix="check3-")
    try:
        print("check3 %s  python %s  repo %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), sys.version.split()[0], ROOT))
        for fn in (c0_sync, c1_reference, c2_wrong, c3_robust, c4_determinism, c5_keys, c6_spec, c7_hidden):
            try:
                fn(tmp)
            except Exception as e:
                rec(False, fn.__name__, "check crashed: %s: %s" % (type(e).__name__, e))
        for fn, args in ((c8_harness, (tmp, skip)), (c9_plan, (tmp,)), (c10_patch_equiv, (tmp,)), (c11_knobs, (tmp,))):
            try:
                fn(*args)
            except Exception as e:
                rec(False, fn.__name__, "check crashed: %s: %s" % (type(e).__name__, e))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    nf = sum(1 for r in RESULTS if r[0] == "FAIL")
    npass = sum(1 for r in RESULTS if r[0] == "PASS")
    print("\nSUMMARY %d passed, %d failed" % (npass, nf))
    if "--no-write" not in argv:
        outdir = os.path.join(ROOT, "work", "harder-evals", "handoff", "checks")
        os.makedirs(outdir, exist_ok=True)
        path = os.path.join(outdir, "check3-%s.txt" % time.strftime("%Y-%m-%d"))
        with open(path, "w") as f:
            f.write("\n".join("%s %s %s" % r for r in RESULTS) + "\nSUMMARY %d passed, %d failed\n" % (npass, nf))
        print("written", path)
    return 1 if nf else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
