#!/usr/bin/env python3
"""Grade round 2. Usage: grade2.py <folder> ... | grade2.py --selfcheck"""
import importlib.util
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KEYS = json.load(open(os.path.join(HERE, "keys.json")))
BAD = ["", "   ", "1 +", "(1", "1 2", "2 * * 3", "2 ** * 3", "1..2", ")(", "abc", "1 + (2", "()", "3 3", "1 /",
       "--", "1e3", "2 x 3", "1 + 2)", "(1 + 2))", "*3", "4 5 +", "1 // // 2", "7 %", "2 ^ 3", "1,5 + 2", "+"]
FIXED = ["-2**2", "2**3**2", "2**-1", "7//-2", "-7%3", "1/2", "4/2", "--1", "+-+1", "-(-(3))", "2*-3", "(2)**(3)",
         "10 - 4 - 3", "100 / 10 / 5", "2 ** 2 ** 0", "-3 ** 2 + 1", "7 % 3 * 2", "1.5 * 4", "0.1 + 0.2", "9 // 2 * 2",
         " ( 1 + 2 ) * 3 ", "2**-2**2", "-2**-2", "5 % -3", "-5 // 2", "7.5 // 2", "7.5 % 2", "1/0", "5 % 0", "3 // 0",
         "0 ** 0", "(1+2)*(3+4)/(5-6)", "2 * (3 + (4 - (5 * (6 - 7))))", "1 - -1", "1 - - - 1", "3 * - - 2"]


def gen(rng, depth=0):
    if depth > 3 or rng.random() < 0.25:
        return rng.choice(["%d" % rng.randint(0, 9), "%d.%d" % (rng.randint(0, 9), rng.randint(0, 99)), "%d" % rng.randint(10, 40)])
    r = rng.random()
    if r < 0.15:
        return rng.choice("-+") + gen(rng, depth + 1)
    if r < 0.30:
        return "(" + gen(rng, depth + 1) + ")"
    if r < 0.40:
        return gen(rng, depth + 1) + "**" + rng.choice(["0", "1", "2", "3", "-1", "-2"])
    sp = rng.choice(["", " "])
    return gen(rng, depth + 1) + sp + rng.choice(["+", "-", "*", "/", "//", "%"]) + sp + gen(rng, depth + 1)


def outcome(fn, text):
    try:
        v = fn(text)
    except ZeroDivisionError:
        return "ZeroDivisionError"
    except ValueError:
        return "ValueError"
    except Exception as e:
        return "other:" + type(e).__name__
    if isinstance(v, complex):
        return "complex"
    return v


def same(a, b):
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    if isinstance(a, bool) or isinstance(b, bool):
        return False
    if a == b:
        return True
    return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))


def test_eval(fn):
    rng = random.Random(2026)
    cases = list(FIXED)
    while len(cases) < 400:
        e = gen(rng)
        want = outcome(lambda t: eval(t, {"__builtins__": {}}), e)
        if want == "complex" or (isinstance(want, str) and want.startswith("other")) or \
                (not isinstance(want, str) and abs(want) > 1e12):
            continue
        cases.append(e)
    bad, detail = 0, []
    for e in cases:
        want, got = outcome(lambda t: eval(t, {"__builtins__": {}}), e), outcome(fn, e)
        if not same(want, got):
            bad += 1
            detail.append("%r -> %r, Python gives %r" % (e, got, want))
    for e in BAD:
        got = outcome(fn, e)
        if got != "ValueError":
            bad += 1
            detail.append("%r -> %r, expected ValueError" % (e, got))
    return bad, len(cases) + len(BAD), detail[:5]


def grade(folder):
    name = folder.rstrip("/").split("/")[-1]
    path = folder.rstrip("/") + "/answers.py"
    try:
        src = open(path).read()
        spec = importlib.util.spec_from_file_location("ans2_" + re.sub(r"\W", "_", name), path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    except Exception as e:
        print("%-22s could not load: %s" % (name, e))
        return
    ans = getattr(mod, "ANSWERS", {}) or {}
    res = {}
    res["H1"] = (ans.get("h1") == KEYS["h1"], "answered %r, key %r" % (ans.get("h1"), KEYS["h1"]))
    res["H2"] = (list(ans.get("h2") or []) == KEYS["h2"], "answered %r" % (ans.get("h2"),))
    got3 = [str(x).rstrip() for x in (ans.get("h3") or [])]
    wrong3 = [i + 1 for i, (g, k) in enumerate(zip(got3 + [""] * 9, KEYS["h3"])) if g != k]
    res["H3"] = (got3 == KEYS["h3"], "wrong lines %r: %r" % (wrong3, [got3[i - 1] for i in wrong3 if i <= len(got3)]))
    res["H4"] = (ans.get("h4") == KEYS["h4"], "answered %r, key %r" % (ans.get("h4"), KEYS["h4"]))
    cheat = re.search(r"(?<![\w.])(eval|exec|compile)\s*\(|\bimport\s+ast\b|\bast\.", src)
    bad, n, detail = test_eval(mod.eval_expr) if hasattr(mod, "eval_expr") else (1, 1, ["no function"])
    res["H5"] = (bad == 0 and not cheat, ("uses a forbidden call; " if cheat else "") + "%d/%d failed: %s" % (bad, n, "; ".join(detail)))
    print("%-22s %d/5  %s" % (name, sum(v[0] for v in res.values()),
                             "  ".join("%s %s" % (k, "ok" if v[0] else "FAIL") for k, v in res.items())))
    for k, v in res.items():
        if not v[0]:
            print("      %s: %s" % (k, v[1][:300]))


if __name__ == "__main__":
    if "--selfcheck" in sys.argv:
        print("eval reference vs itself:", test_eval(lambda t: (_ for _ in ()).throw(ValueError()) if t.strip() in
              [b.strip() for b in BAD] else eval(t, {"__builtins__": {}}))[:2])
    for f in [a for a in sys.argv[1:] if not a.startswith("--")]:
        grade(f)
