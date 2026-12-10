"""TRACE: run a small Python program by hand (serial exact state tracking). The exemplar family: copy this structure.

Levels: N data items = 8, 14, 24, 40, 70, 120, 200, 340, then x1.7 per level. Three branches up to level 2, four after;
one statement per branch up to level 3, up to two after.
In the head: N loop passes, each a few additions, multiplications and remainders mod 1000 behind data-dependent branches,
so there is no closed form and one slip anywhere changes the answer.
Two-way key: the generator's own interpreter over the rule objects against exec() of the rendered program text.
"""
import contextlib
import io
import re

from rng import R, EPOCH

NAME = "trace"
TITLE = "Run the program by hand"
SKILL = "serial exact state tracking"
ANSWER_KIND = "line"

_SIZES = {1: 8, 2: 14, 3: 24, 4: 40, 5: 70, 6: 120, 7: 200, 8: 340}
_VARS = ["x", "y", "z", "w"]
MOD = 1000


def knobs(level):
    level = max(1, int(level))
    n = _SIZES.get(level)
    if n is None:
        n = int(round(_SIZES[8] * 1.7 ** (level - 8)))
    return {"items": n, "branches": 3 if level <= 2 else 4, "stmts": 1 if level <= 3 else 2}


# ---- tiny expression language: int | name | ("m", name) = m[name % 5] | ("+", a, b, ...) | ("*", atom, c)
def _rx(e):
    if isinstance(e, int):
        return str(e)
    if isinstance(e, str):
        return e
    if e[0] == "m":
        return "m[%s %% 5]" % e[1]
    if e[0] == "*":
        return "%s * %d" % (_rx(e[1]), e[2])
    return " + ".join(_rx(p) for p in e[1:])


def _ev(e, st):
    if isinstance(e, int):
        return e
    if isinstance(e, str):
        return st[e]
    if e[0] == "m":
        return st["m"][st[e[1]] % 5]
    if e[0] == "*":
        return _ev(e[1], st) * e[2]
    return sum(_ev(p, st) for p in e[1:])


def _stmt_text(s):
    if s[0] == "set":
        return "%s = (%s) %% %d" % (s[1], _rx(s[2]), MOD)
    if s[0] == "swap":
        return "%s, %s = %s, %s" % (s[1], s[2], s[2], s[1])
    return "m[%s %% 5] = (%s) %% %d" % (s[1], _rx(s[2]), MOD)


def _stmt_run(s, st):
    if s[0] == "set":
        st[s[1]] = _ev(s[2], st) % MOD
    elif s[0] == "swap":
        st[s[1]], st[s[2]] = st[s[2]], st[s[1]]
    else:
        st["m"][st[s[1]] % 5] = _ev(s[2], st) % MOD


def _cond_text(c):
    if c[0] == "mod":
        inner = _rx(c[1])
        return "%s %% %d == %d" % (inner if isinstance(c[1], str) or c[1][0] == "m" else "(" + inner + ")", c[2], c[3])
    return "%s > %s" % (c[1], c[2])


def _cond_run(c, st):
    if c[0] == "mod":
        return _ev(c[1], st) % c[2] == c[3]
    return st[c[1]] > st[c[2]]


def _two(r):
    a, b = r.sample(_VARS, 2)
    return a, b


def _make_stmt(r):
    t = r.below(8)
    a, b = _two(r)
    if t == 0:
        return ("set", a, ("+", ("*", a, r.between(2, 7)), "v"))
    if t == 1:
        return ("set", a, ("+", a, b, "v"))
    if t == 2:
        return ("set", a, ("+", a, ("*", b, r.between(2, 7))))
    if t == 3:
        return ("swap", a, b)
    if t == 4:
        return ("mset", a, ("+", ("m", a), "v"))
    if t == 5:
        return ("set", a, ("+", a, ("m", b), "i"))
    if t == 6:
        return ("set", a, ("+", ("*", b, r.between(2, 7)), "i"))
    return ("mset", "i", ("+", a, b))


def _make_cond(r):
    t = r.below(6)
    a, b = _two(r)
    if t == 0:
        k = r.between(3, 5)
        return ("mod", ("+", a, "v"), k, r.below(k))
    if t == 1:
        return ("gt", a, b)
    if t == 2:
        k = r.between(2, 3)
        return ("mod", "v", k, r.below(k))
    if t == 3:
        k = r.between(3, 4)
        return ("mod", "i", k, r.below(k))
    if t == 4:
        return ("mod", ("m", a), 2, r.below(2))
    k = r.between(3, 5)
    return ("mod", ("+", a, b), k, r.below(k))


def _run(prog, n_items=None, skip_first=False):
    """Interpret the program; returns (the five outputs, how often each branch ran)."""
    st = dict(zip(_VARS, prog["init"]))
    st["m"] = list(prog["m"])
    data = prog["data"] if n_items is None else prog["data"][:n_items]
    hits = [0] * (len(prog["branches"]) + 1)
    for i, v in enumerate(data):
        st["i"], st["v"] = i, v
        for bi, (cond, body) in enumerate(prog["branches"]):
            if (not (skip_first and bi == 0)) and _cond_run(cond, st):
                break
        else:
            bi, body = len(prog["branches"]), prog["else"]
        hits[bi] += 1
        for s in body:
            _stmt_run(s, st)
    return [st["x"], st["y"], st["z"], st["w"], sum(st["m"]) % MOD], hits


def _render(prog):
    out = ["x, y, z, w = %s" % ", ".join(str(v) for v in prog["init"]),
           "m = [%s]" % ", ".join(str(v) for v in prog["m"]),
           "data = ["]
    d = prog["data"]
    for k in range(0, len(d), 20):
        out.append("    " + ", ".join(str(v) for v in d[k:k + 20]) + ",")
    out.append("]")
    out.append("for i, v in enumerate(data):")
    for bi, (cond, body) in enumerate(prog["branches"]):
        out.append("    %s %s:" % ("if" if bi == 0 else "elif", _cond_text(cond)))
        out.extend("        " + _stmt_text(s) for s in body)
    out.append("    else:")
    out.extend("        " + _stmt_text(s) for s in prog["else"])
    out.append("print(x, y, z, w, sum(m) % 1000)")
    return "\n".join(out)


def _program(level, seed):
    kn = knobs(level)
    n = kn["items"]
    root = R("tier4", EPOCH, NAME, level, seed)
    need = max(1, n // 12)
    for attempt in range(400):
        r = root.child("try", attempt)
        conds = []
        while len(conds) < kn["branches"]:
            c = _make_cond(r)
            if c not in conds:
                conds.append(c)
        bodies = [[_make_stmt(r) for _ in range(r.between(1, kn["stmts"]))] for _ in range(kn["branches"] + 1)]
        prog = {"init": [r.below(100) for _ in range(4)], "m": [r.below(10) for _ in range(5)],
                "data": [r.below(100) for _ in range(n)],
                "branches": [[conds[i], bodies[i]] for i in range(kn["branches"])], "else": bodies[-1]}
        out, hits = _run(prog)
        if min(hits) < need:
            continue
        start = prog["init"] + [sum(prog["m"]) % MOD]
        if sum(1 for a, b in zip(start, out) if a != b) < 4:
            continue  # at least four of the five outputs must move, so every part of the state matters
        wrongs = []
        for label, alt in (("one data item short", _run(prog, n_items=n - 1)[0]),
                           ("first branch never taken", _run(prog, skip_first=True)[0]),
                           ("x and y exchanged", [out[1], out[0]] + out[2:])):
            if alt != out and all(alt != w[1] for w in wrongs):
                wrongs.append((label, alt))
        if len(wrongs) >= 2:
            return prog, out, wrongs
    raise RuntimeError("trace: no balanced program for level %s seed %s" % (level, seed))


def generate(level, seed):
    prog, out, wrongs = _program(level, seed)
    code = _render(prog)
    prompt = ("Run this Python 3 program by hand and report exactly what it prints. `i` counts from 0, and every "
              "value stays between 0 and 999.\n\n```python\n%s\n```\n\n"
              "It prints five numbers. Finish with one line that holds those five numbers separated by spaces, "
              "for example: `ANSWER: 1 2 3 4 5`\n") % code
    key = {"out": out, "wrong": [[lab, " ".join(str(v) for v in alt)] for lab, alt in wrongs]}
    return {"prompt": prompt, "key": key, "meta": dict(knobs(level), chars=len(prompt))}


def check(key, answer):
    try:
        text = str(answer)
        if re.search(r"[^\d\s,;()\[\]-]", text):
            return False, "the answer line must hold only the five numbers"
        nums = [int(t) for t in re.findall(r"-?\d+", text)]
        if len(nums) != 5:
            return False, "expected five numbers, found %d" % len(nums)
        return (nums == list(key["out"])), ("ok" if nums == list(key["out"]) else "numbers differ")
    except Exception as e:  # never raise
        return False, "unreadable answer (%s)" % type(e).__name__


def reference(key):
    return " ".join(str(v) for v in key["out"])


def wrong(key):
    return [(lab, ans) for lab, ans in key["wrong"]]


def selfcheck(levels=(1, 2, 3, 4), seeds=(1, 2)):
    fails = []
    for level in levels:
        for seed in seeds:
            tag = "%s L%s s%s" % (NAME, level, seed)
            a, b = generate(level, seed), generate(level, seed)
            if a != b:
                fails.append(tag + ": not deterministic")
            m = re.search(r"```python\n(.*?)\n```", a["prompt"], re.S)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                exec(m.group(1), {})  # second way: Python itself runs the rendered text
            if buf.getvalue().split() != [str(v) for v in a["key"]["out"]]:
                fails.append(tag + ": exec of the rendered program disagrees with the key")
            if not check(a["key"], reference(a["key"]))[0]:
                fails.append(tag + ": reference rejected")
            ws = wrong(a["key"])
            if len(ws) < 2:
                fails.append(tag + ": fewer than 2 wrong answers")
            for lab, ans in ws:
                if check(a["key"], ans)[0]:
                    fails.append(tag + ": wrong answer accepted (%s)" % lab)
            if reference(a["key"]) in a["prompt"]:
                fails.append(tag + ": the answer occurs in the prompt")
            if not all(0 <= v < MOD for v in a["key"]["out"]):
                fails.append(tag + ": value out of range")
    return fails


if __name__ == "__main__":
    f = selfcheck()
    print("selfcheck %s: %s" % (NAME, "OK" if not f else "; ".join(f)))
    raise SystemExit(1 if f else 0)
