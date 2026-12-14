"""UNLOCK: find an input that makes a small Python function return True (reasoning backward through code).

The prompt shows `def check(a, b, ...)` over v whole numbers, each 0..R. It is a chain of k gates: state variables (s,
and t from level 3) are updated from the inputs and the earlier state, always reduced mod a small prime, and after each
update a test either lets the run continue or does `return False`; the last line is `return True`. Any in-range input
that returns True is accepted: check() parses the list and RUNS the function with this module's own interpreter over
its rule objects (never exec of model text).
Levels (v inputs, range 0..R, k gates): 1 (2,9,2)  2 (3,9,3)  3 (3,19,4)  4 (4,14,5)  5 (4,24,6)  6 (5,19,7)
7 (5,29,8)  8 (6,24,9); beyond: one more gate per level, odd levels R x1.5 (half up), even levels one more input with R
cut so that D = (R+1)**v grows about 8x. From level 4 a product of two inputs; from level 5 one loop and one if/else.
The table ENDS at level 10: measured (seeds 1-3) levels 1-10 generate in at most about 13 s each; level 11 took 32 s
for seed 1 (over the 30 s budget), so levels above 10 are accepted by the code but not offered or verified.
Shape that defeats a one-pass forward solver: the gates fall into front blocks (each brings in one or two new inputs,
the first two) and at least ceil(k/3) final blocks that use no new input, so they are pure checks of the mixed state.
Front gates get stricter towards the end (early ones pass about 1/3, the last about 1/10 to 1/25), so a search cannot
prune early. Every gate depends on at least two inputs (no gate pins one input), every input feeds at least two gates,
every gate is passed by 1/40 to 1/2 of the inputs that reach it (exact shares in meta), and a solver that keeps any
value passing each front gate succeeds with chance passing / front_survivors (meta), asserted at most 1/4 and far lower
from level 3.
Exactly 1 to 3 in-range inputs return True, counted EXACTLY by a depth-first search over the inputs in order of first
use that abandons a prefix at the first failed gate; meta T = the partial assignments that search visits.
In the head: search across the whole input space with backward reasoning (which state values the late gates allow, and
which inputs can lead there); the gates do not decompose input by input.
Two-way key: the generator's closure interpreter (used by the search) against exec() of the RENDERED function text on
every passing input, all one-value changes of them, inputs reaching every gate and 300 random inputs, and against the
recursive checked interpreter that check() uses; the count re-done by brute force through the exec'd text when
D <= 200,000; value bounds by interval analysis of the rule objects plus a checked run.

X segment (family levels 21-24 = ladder L9-L12): the size of family level 4 (4 inputs, 0..14, 5 gates, D = 50,625) at every
X level, so only structure differs. Exactly ONE passing input (the prompt says so: "Exactly one input in this range makes
it return True"). Layout: front blocks = min(k - ceil(k/2), v - 1) = 2 (two inputs each), 3 final blocks of pure checks.
NEAR-UNLOCKS = inputs that pass every gate but the last (their run reaches the last `return False` line and returns False
there), counted exactly: X1 1 to 3, X2 >= 3, X3 >= 6, X4 >= 10. X3+: a flat front (each front gate passes 1/5 to 1/3 of what
reaches it). X4: every gate condition reads both s and t, one loop and one if/else (loop and if/else appear only at X4).
Bounds (check4 C10): search size T <= 19,725; full prompt <= 2,471 characters and <= the X1 prompt of the same seed + 150
(X1 itself is at least 1,200 characters so that X4's loop and if/else fit). At most 400 sub-seeds per (level, seed).
`score` returns wrong_kind `near-unlock`, `early-fail` (diag gates_passed of gates), `out-of-range` or `unreadable`;
`work` is T. Lower levels are unchanged.
"""
import itertools
import re

from rng import R, EPOCH

NAME = "unlock"
TITLE = "Find the input that unlocks the function"
SKILL = "reasoning backward through code"
ANSWER_KIND = "line"

_TABLE = {1: (2, 9, 2), 2: (3, 9, 3), 3: (3, 19, 4), 4: (4, 14, 5), 5: (4, 24, 6), 6: (5, 19, 7), 7: (5, 29, 8),
          8: (6, 24, 9)}
_NAMES = ["a", "b", "c", "d", "e", "f", "g", "h", "j", "k", "m", "n", "p", "q", "r", "u", "w", "x", "y", "z"]
_PRIMES = [37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97, 101]
LIMIT = 10 ** 6          # every intermediate value stays within -LIMIT..LIMIT
SCALE = 10 ** 6          # fixed point for share targets (no floats in any decision)
NCAP = 30000             # cap on the inputs that pass every front gate
BRUTE_MAX = 200000       # selfcheck brute-forces the whole domain through the exec'd text up to this D
_XLEVEL = {21: 1, 22: 2, 23: 3, 24: 4}      # X segment: family level -> X step (ladder L9-L12 via XBASE)
_XSIZE = 4               # the X levels use the size knobs of family level 4 (4 inputs, 0..14, 5 gates)
_NEAR_MIN = {1: 0, 2: 3, 3: 6, 4: 10}       # near-unlocks at least (X1: at most 3, see _NEAR_KEEP)
_NEAR_KEEP = {1: (2, 4), 2: (4, 40), 3: (7, 40), 4: (11, 40)}   # inputs reaching the last gate (= near-unlocks + 1)
_NEAR_TK = {1: (2, 4), 2: (5, 8), 3: (9, 14), 4: (14, 22)}      # target for that count
T_MAX_X = 19725          # X levels: search size at most the smallest T of family level 4 (check4 C10)
LEN_MAX_X = 2471         # X levels: full prompt (header included) at most the longest base prompt
LEN_SLACK_X = 150        # ... and at most the X1 prompt of the same seed + this
LEN_MIN_X1 = 1200        # X1 is not a very short program (X4's loop and if/else must fit within X1 + LEN_SLACK_X)
_HEADER_CHARS = 354      # len(ladder.HEADER); selfcheck asserts it
_X1_LEN = {}


def knobs(level):
    level = max(1, int(level))
    if level in _XLEVEL:
        v, rr, k = _TABLE[_XSIZE]
    elif level in _TABLE:
        v, rr, k = _TABLE[level]
    else:
        v, rr, k = _TABLE[8]
        for lv in range(9, level + 1):
            k += 1
            if lv % 2 == 1:
                rr = (3 * rr + 1) // 2
            else:
                want = 8 * (rr + 1) ** v
                v += 1
                best = None
                for cand in range(1, rr + 1):
                    d = (cand + 1) ** v
                    hi, lo = max(d, want), min(d, want)
                    if best is None or hi * best[2] < best[1] * lo:
                        best = (cand, hi, lo)
                rr = best[0]
    return {"inputs": v, "range": rr, "gates": k, "D": (rr + 1) ** v}


def _layout(v, k, x=False):
    """Input groups of the front blocks (first group has two inputs) and the number of final blocks. The X regime
    has min(k - ceil(k/2), v - 1) front blocks (2 of 5 gates, so 3 pure checks at the end)."""
    nf = min(k - (k + 1) // 2, v - 1) if x else min(k - (k + 2) // 3, v - 1)
    groups = [1] * nf
    for x in range(v - nf):
        groups[x % nf] += 1
    out, at = [], 0
    for g in groups:
        out.append(_NAMES[at:at + g])
        at += g
    return out, k - nf


# ---------------------------------------------------------------- rule objects (JSON lists)
# expr: ["n", c] | ["v", name] | ["+", e, e, ...] | ["-", e, e] | ["*", e, e] | ["abs", e] | ["min", e, e]
#       | ["max", e, e] | ["%", e, m] | ["//", e, m]
# cond: ["cmp", op, e, e] | ["and", c, c] | ["or", c, c] | ["not", c]
# stmt: ["set", name, e] | ["if", c, [stmts], [stmts]] | ["for", n, [stmts]]
# block: [new input names, [stmts], gate cond]   (the gate is rendered `if cond: return False`)
def V(n):
    return ["v", n]


def N(c):
    return ["n", c]


_ATOMS = ("n", "v", "abs", "min", "max")


def _rx(e):
    op = e[0]
    if op == "n":
        return str(e[1])
    if op == "v":
        return e[1]
    if op == "+":
        return " + ".join(_rx(x) for x in e[1:])
    if op in ("-", "*"):
        return "%s %s %s" % (_br(e[1]), op, _br(e[2]))
    if op == "abs":
        return "abs(%s)" % _rx(e[1])
    if op in ("min", "max"):
        return "%s(%s, %s)" % (op, _rx(e[1]), _rx(e[2]))
    return "%s %s %d" % (_br(e[1]), op, e[2])  # % and //


def _br(e):
    return _rx(e) if e[0] in _ATOMS else "(" + _rx(e) + ")"


def _cx(c):
    if c[0] == "cmp":
        return "%s %s %s" % (_rx(c[2]), c[1], _rx(c[3]))
    if c[0] == "not":
        return "not (%s)" % _cx(c[1])
    return "(%s) %s (%s)" % (_cx(c[1]), c[0], _cx(c[2]))


def _st_lines(st, depth):
    ind = "    " * depth
    if st[0] == "set":
        return [ind + "%s = %s" % (st[1], _rx(st[2]))]
    if st[0] == "if":
        out = [ind + "if %s:" % _cx(st[1])]
        for s in st[2]:
            out += _st_lines(s, depth + 1)
        out.append(ind + "else:")
        for s in st[3]:
            out += _st_lines(s, depth + 1)
        return out
    out = [ind + "for i in range(%d):" % st[1]]
    for s in st[2]:
        out += _st_lines(s, depth + 1)
    return out


def _render(params, blocks):
    lines = ["def check(%s):" % ", ".join(params)]
    for new, body, gate in blocks:
        for st in body:
            lines += _st_lines(st, 1)
        lines.append("    if %s: return False" % _cx(gate))
    lines.append("    return True")
    return "\n".join(lines)


# ---------------------------------------------------------------- interpreter 1: closures (used by the search)
_OPS = {"<": lambda x, y: x < y, "<=": lambda x, y: x <= y, ">": lambda x, y: x > y, ">=": lambda x, y: x >= y,
        "==": lambda x, y: x == y, "!=": lambda x, y: x != y}


def _ce(e, slot):
    op = e[0]
    if op == "n":
        c = e[1]
        return lambda env: c
    if op == "v":
        k = slot[e[1]]
        return lambda env: env[k]
    fs = [_ce(x, slot) for x in e[1:]] if op not in ("%", "//") else [_ce(e[1], slot)]
    if op == "+":
        if len(fs) == 2:
            f0, f1 = fs
            return lambda env: f0(env) + f1(env)
        if len(fs) == 3:
            f0, f1, f2 = fs
            return lambda env: f0(env) + f1(env) + f2(env)
        if len(fs) == 4:
            f0, f1, f2, f3 = fs
            return lambda env: f0(env) + f1(env) + f2(env) + f3(env)
        return lambda env: sum(f(env) for f in fs)
    if op == "-":
        f0, f1 = fs
        return lambda env: f0(env) - f1(env)
    if op == "*":
        f0, f1 = fs
        return lambda env: f0(env) * f1(env)
    if op == "abs":
        f0 = fs[0]
        return lambda env: abs(f0(env))
    if op == "min":
        f0, f1 = fs
        return lambda env: min(f0(env), f1(env))
    if op == "max":
        f0, f1 = fs
        return lambda env: max(f0(env), f1(env))
    f0, m = fs[0], e[2]
    if op == "%":
        return lambda env: f0(env) % m
    return lambda env: f0(env) // m


def _cc(c, slot):
    if c[0] == "cmp":
        f, a, b = _OPS[c[1]], _ce(c[2], slot), _ce(c[3], slot)
        return lambda env: f(a(env), b(env))
    if c[0] == "not":
        a = _cc(c[1], slot)
        return lambda env: not a(env)
    a, b = _cc(c[1], slot), _cc(c[2], slot)
    if c[0] == "and":
        return lambda env: a(env) and b(env)
    return lambda env: a(env) or b(env)


def _cs(stmts, slot):
    fs = []
    for st in stmts:
        if st[0] == "set":
            fs.append(_cset(slot[st[1]], _ce(st[2], slot)))
        elif st[0] == "if":
            fs.append(_cif(_cc(st[1], slot), _cs(st[2], slot), _cs(st[3], slot)))
        else:
            fs.append(_cfor(st[1], slot["i"], _cs(st[2], slot)))
    if len(fs) == 1:
        return fs[0]

    def run(env):
        for f in fs:
            f(env)
    return run


def _cset(k, f):
    def g(env):
        env[k] = f(env)
    return g


def _cif(c, a, b):
    def g(env):
        if c(env):
            a(env)
        else:
            b(env)
    return g


def _cfor(n, k, body):
    def g(env):
        for i in range(n):
            env[k] = i
            body(env)
    return g


def _slots(params):
    slot = dict((p, i) for i, p in enumerate(params))
    v = len(params)
    slot.update({"s": v, "t": v + 1, "i": v + 2})
    return slot


def _compiled(key):
    slot = _slots(key["params"])
    return [([slot[x] for x in new], _cs(body, slot), _cc(gate, slot)) for new, body, gate in key["blocks"]]


def _search(key, probes=0):
    """Exact depth-first count over the inputs in order of first use, abandoning a prefix at its first failed gate.
    Returns (solutions in lexicographic order, T, [[passed, reached] per gate], probe inputs reaching each gate)."""
    blocks = _compiled(key)
    v, rr = key["v"], key["R"]
    vals = list(range(rr + 1))
    k = len(blocks)
    reach, passed = [0] * k, [0] * k
    sols, probe = [], [[] for _ in range(k)]
    tcount = [0]

    def rec(j, env):
        if j == k:
            sols.append(env[:v])
            return
        slots, run, gate = blocks[j]
        if not slots:
            run(env)
            reach[j] += 1
            if len(probe[j]) < probes:
                probe[j].append(env[:v])
            if not gate(env):
                passed[j] += 1
                rec(j + 1, env)
            return
        n = len(slots)
        tcount[0] += sum((rr + 1) ** (x + 1) for x in range(n))
        for combo in itertools.product(vals, repeat=n) if n > 1 else ((x,) for x in vals):
            e = env[:]
            for sl, x in zip(slots, combo):
                e[sl] = x
            run(e)
            reach[j] += 1
            if len(probe[j]) < probes:
                probe[j].append(e[:v])
            if not gate(e):
                passed[j] += 1
                rec(j + 1, e)

    rec(0, [0] * (v + 3))
    return sols, tcount[0], [[p, q] for p, q in zip(passed, reach)], probe


# ---------------------------------------------------------------- interpreter 2: recursive, bound-checked (check())
class _Bound(Exception):
    pass


def _ev(e, env):
    op = e[0]
    if op == "n":
        x = e[1]
    elif op == "v":
        x = env[e[1]]
    elif op == "+":
        x = 0
        for p in e[1:]:
            x += _ev(p, env)
    elif op == "-":
        x = _ev(e[1], env) - _ev(e[2], env)
    elif op == "*":
        x = _ev(e[1], env) * _ev(e[2], env)
    elif op == "abs":
        x = abs(_ev(e[1], env))
    elif op == "min":
        x = min(_ev(e[1], env), _ev(e[2], env))
    elif op == "max":
        x = max(_ev(e[1], env), _ev(e[2], env))
    else:
        y = _ev(e[1], env)
        if y < 0 or e[2] <= 0:
            raise _Bound("negative operand of %s" % op)
        x = y % e[2] if op == "%" else y // e[2]
    if not -LIMIT <= x <= LIMIT:
        raise _Bound("value out of bounds")
    return x


def _evc(c, env):
    if c[0] == "cmp":
        return _OPS[c[1]](_ev(c[2], env), _ev(c[3], env))
    if c[0] == "not":
        return not _evc(c[1], env)
    if c[0] == "and":
        return _evc(c[1], env) and _evc(c[2], env)
    return _evc(c[1], env) or _evc(c[2], env)


def _exs(stmts, env):
    for st in stmts:
        if st[0] == "set":
            env[st[1]] = _ev(st[2], env)
        elif st[0] == "if":
            _exs(st[2] if _evc(st[1], env) else st[3], env)
        else:
            for i in range(st[1]):
                env["i"] = i
                _exs(st[2], env)


def _truth(key, values):
    env = dict(zip(key["params"], values))
    for new, body, gate in key["blocks"]:
        _exs(body, env)
        if _evc(gate, env):
            return False
    return True


# ---------------------------------------------------------------- static analysis: value bounds and dependencies
def _iv(e, env, peak):
    op = e[0]
    if op == "n":
        r = (e[1], e[1])
    elif op == "v":
        r = env[e[1]]
    elif op == "+":
        ps = [_iv(p, env, peak) for p in e[1:]]
        r = (sum(p[0] for p in ps), sum(p[1] for p in ps))
    elif op == "-":
        a, b = _iv(e[1], env, peak), _iv(e[2], env, peak)
        r = (a[0] - b[1], a[1] - b[0])
    elif op == "*":
        a, b = _iv(e[1], env, peak), _iv(e[2], env, peak)
        cs = [a[0] * b[0], a[0] * b[1], a[1] * b[0], a[1] * b[1]]
        r = (min(cs), max(cs))
    elif op == "abs":
        a = _iv(e[1], env, peak)
        r = a if a[0] >= 0 else ((-a[1], -a[0]) if a[1] <= 0 else (0, max(-a[0], a[1])))
    elif op in ("min", "max"):
        a, b = _iv(e[1], env, peak), _iv(e[2], env, peak)
        f = min if op == "min" else max
        r = (f(a[0], b[0]), f(a[1], b[1]))
    else:
        a, m = _iv(e[1], env, peak), e[2]
        if a[0] < 0 or m <= 0:
            peak[1] = False
        if op == "%":
            r = a if 0 <= a[0] and a[1] < m else (0, m - 1)
        else:
            r = (a[0] // m, a[1] // m)
    peak[0] = max(peak[0], abs(r[0]), abs(r[1]))
    return r


def _ivc(c, env, peak):
    if c[0] == "cmp":
        _iv(c[2], env, peak)
        _iv(c[3], env, peak)
    else:
        for x in c[1:]:
            _ivc(x, env, peak)


def _ivs(stmts, env, peak):
    for st in stmts:
        if st[0] == "set":
            env[st[1]] = _iv(st[2], env, peak)
        elif st[0] == "if":
            _ivc(st[1], env, peak)
            e1, e2 = dict(env), dict(env)
            _ivs(st[2], e1, peak)
            _ivs(st[3], e2, peak)
            for name in sorted(set(e1) | set(e2)):
                a, b = e1[name], e2[name]   # KeyError if a branch assigns a name that is not set before
                env[name] = (min(a[0], b[0]), max(a[1], b[1]))
        else:
            env["i"] = (0, st[1] - 1)
            for _ in range(12):
                before = dict(env)
                _ivs(st[2], env, peak)
                for name in sorted(before):
                    a, b = before[name], env[name]
                    env[name] = (min(a[0], b[0]), max(a[1], b[1]))
                if env == before:
                    break


def _bounds(key):
    """(largest absolute value any intermediate can take for an in-range input, no negative operand of % or //)."""
    env = dict((p, (0, key["R"])) for p in key["params"])
    peak = [0, True]
    for new, body, gate in key["blocks"]:
        _ivs(body, env, peak)
        _ivc(gate, env, peak)
    return peak[0], peak[1]


def _dx(e, deps):
    if e[0] == "n":
        return frozenset()
    if e[0] == "v":
        return deps.get(e[1], frozenset())
    out = frozenset()
    for x in e[1:]:
        if isinstance(x, list):
            out = out | _dx(x, deps)
    return out


def _dc(c, deps):
    if c[0] == "cmp":
        return _dx(c[2], deps) | _dx(c[3], deps)
    out = frozenset()
    for x in c[1:]:
        out = out | _dc(x, deps)
    return out


def _ds(stmts, deps):
    for st in stmts:
        if st[0] == "set":
            deps[st[1]] = _dx(st[2], deps)
        elif st[0] == "if":
            c = _dc(st[1], deps)
            d1, d2 = dict(deps), dict(deps)
            _ds(st[2], d1)
            _ds(st[3], d2)
            for name in sorted(set(d1) | set(d2)):
                if d1.get(name) != deps.get(name) or d2.get(name) != deps.get(name):
                    deps[name] = d1.get(name, frozenset()) | d2.get(name, frozenset()) | c
        else:
            for _ in range(4):
                _ds(st[2], deps)


def _gate_deps(key):
    deps = dict((p, frozenset([p])) for p in key["params"])
    out = []
    for new, body, gate in key["blocks"]:
        _ds(body, deps)
        out.append(_dc(gate, deps))
    return out


def _structure(key):
    """Failure strings for the shape rules: every gate depends on >= 2 inputs and on its block's new inputs; every
    input feeds >= 2 gates; >= ceil(k/3) final blocks; program length; level features."""
    out = []
    gd = _gate_deps(key)
    for j, (new, body, gate) in enumerate(key["blocks"]):
        if len(gd[j]) < 2:
            out.append("gate %d depends on fewer than two inputs" % (j + 1))
        if any(x not in gd[j] for x in new):
            out.append("gate %d does not depend on its new inputs" % (j + 1))
    for p in key["params"]:
        if sum(1 for g in gd if p in g) < 2:
            out.append("input %s feeds fewer than two gates" % p)
    k = len(key["blocks"])
    if sum(1 for b in key["blocks"] if not b[0]) < (k + 2) // 3:
        out.append("fewer than a third of the gates are pure checks after the last new input")
    lines = _render(key["params"], key["blocks"]).count("\n") + 1
    if lines > 12 + 5 * k:
        out.append("program too long (%d lines)" % lines)
    return out


# ---------------------------------------------------------------- generator
def _iroot(x, n):
    if x < 2:
        return x
    lo, hi = 1, 1 << (x.bit_length() // n + 1)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if mid ** n <= x:
            lo = mid
        else:
            hi = mid - 1
    return lo


def _term(r, x, partners, prod):
    kinds = ["lin", "coef", "coef"]
    if partners:
        kinds += ["absd", "min", "max"]
        if prod:
            kinds += ["prod", "prod", "fdiv"]
    kind = r.choice(kinds)
    if kind == "lin":
        return V(x)
    if kind == "coef":
        return ["*", V(x), N(r.between(2, 9))]
    y = r.choice(partners)
    pair = [V(x), V(y)] if r.chance(1, 2) else [V(y), V(x)]
    if kind == "absd":
        return ["abs", ["-"] + pair]
    if kind in ("min", "max"):
        return [kind] + pair
    if kind == "prod":
        return ["*"] + pair
    return ["//", ["*"] + pair, r.between(2, 5)]


def _upd(r, x, m, news, olds, other, self_term, prod, force_prod=False, n_old=None, extra=None):
    terms = []
    if self_term:
        terms.append(["*", V(x), N(r.between(2, 9))])
    rest = list(news)
    if force_prod and len(rest) >= 2:
        terms.append(["*", V(rest[0]), V(rest[1])])
        rest = rest[2:]
    elif force_prod and rest and olds:
        terms.append(["*", V(r.choice(olds)), V(rest[0])])
        rest = rest[1:]
    for xn in rest:
        terms.append(_term(r, xn, [y for y in olds + list(news) if y != xn], prod))
    if other is not None:
        terms.append(V(other) if r.chance(1, 2) else ["*", V(other), N(r.between(2, 9))])
    if extra is not None:
        terms.append(extra)
    if n_old is None:
        n_old = 1 if (olds and r.chance(1, 3)) else 0
    for _ in range(n_old):
        y = r.choice(olds)
        terms.append(_term(r, y, [z for z in olds if z != y], prod))
    terms.append(N(r.between(1, 19)))
    return ["set", x, ["%", ["+"] + terms, m]]


def _body(r, ctx, j, new, old):
    """Statements of block j (front blocks bring in `new`; final blocks re-mix)."""
    two, prod, mods = ctx["two"], ctx["prod"], ctx["mods"]
    if j == 0:
        st = [_upd(r, "s", mods["s"], new, [], None, False, prod, force_prod=ctx["prod_at"] == 0)]
        if two:
            st.append(_upd(r, "t", mods["t"], [], list(new), "s", False, prod, n_old=1))
        return st
    if new:
        order = ["s", "t"] if (not two or r.chance(1, 2)) else ["t", "s"]
        x0 = order[0]
        st = [_upd(r, x0, mods[x0], new, old, order[1] if two else None, True, prod,
                   force_prod=ctx["prod_at"] == j)]
        if two:
            st.append(_upd(r, order[1], mods[order[1]], [], old + new, x0, True, prod))
        if ctx["if_at"] == j:
            st.append(_ifelse(r, ctx, new, old))
        return st
    allin = ctx["params"]
    if ctx["loop_at"] == j:
        return [_loop(r, ctx)]
    if not two:
        return [_upd(r, "s", mods["s"], [], allin, None, True, prod, n_old=r.between(1, 2))]
    order = ["s", "t"] if r.chance(1, 2) else ["t", "s"]
    st = [_upd(r, order[0], mods[order[0]], [], allin, order[1], True, prod, n_old=r.between(0, 1))]
    if r.chance(1, 2):
        st.append(_upd(r, order[1], mods[order[1]], [], allin, order[0], True, prod, n_old=r.between(0, 1)))
    return st


def _loop(r, ctx):
    mods, allin = ctx["mods"], ctx["params"]
    n = r.between(2, min(6, 1 + ctx["level"] // 2))
    order = ["s", "t"] if r.chance(1, 2) else ["t", "s"]
    ival = V("i") if r.chance(1, 2) else ["*", V("i"), N(r.between(2, 5))]
    body = [_upd(r, order[0], mods[order[0]], [], allin, order[1], True, ctx["prod"], n_old=0, extra=ival)]
    if ctx.get("short"):    # X regime: a one-statement loop body keeps the prompt within the length bound
        return ["for", n, body]
    body.append(_upd(r, order[1], mods[order[1]], [], allin, order[0], True, ctx["prod"], n_old=1))
    return ["for", n, body]


def _ifelse(r, ctx, new, old):
    mods = ctx["mods"]
    x = new[-1]
    pick = r.below(4)
    if pick == 0:
        cond = ["cmp", ">", V("s"), V("t")]
    elif pick == 1:
        cond = ["cmp", "<", ["+", V("s"), V(x)], V("t")]
    elif pick == 2:
        cond = ["cmp", "==", ["%", ["+", V("s"), V(x)], 2], N(r.below(2))]
    else:
        cond = ["cmp", ">", ["+", V("t"), V(x)], V("s")]
    y1, y2 = ("s", "t") if r.chance(1, 2) else ("t", "s")
    y3 = y1 if r.chance(1, 2) else y2
    if ctx.get("short"):    # X regime: two short branches (no extra input terms)
        a = _upd(r, y1, mods[y1], [], old + new, y2, True, ctx["prod"], n_old=0)
        b = _upd(r, y3, mods[y3], [], old + new, "s" if y3 == "t" else "t", True, ctx["prod"], n_old=0)
        return ["if", cond, [a], [b]]
    a = _upd(r, y1, mods[y1], [], old + new, y2, True, ctx["prod"], n_old=r.between(0, 1))
    b = _upd(r, y3, mods[y3], [], old + new, "s" if y3 == "t" else "t", True, ctx["prod"], n_old=1)
    return ["if", cond, [a], [b]]


def _xcands(two, used):
    xs = [V("s")] + [["+", V("s"), V(p)] for p in used]
    rel = [(V("s"), V(p)) for p in used]
    if two:
        xs += [V("t"), ["+", V("s"), V("t")], ["abs", ["-", V("s"), V("t")]], ["max", V("s"), V("t")],
               ["min", V("s"), V("t")]] + [["+", V("t"), V(p)] for p in used]
        rel += [(V("s"), V("t")), (V("t"), V("s"))] + [(V("t"), V(p)) for p in used]
    return xs, rel


def _in_bounds(keep, n):
    return 2 * keep <= n and 40 * keep >= n


def _expand(vals, cnt, p, side, tk, r):
    """Grow a window of distinct values around index p until it holds at least tk items. side: both/up/down."""
    i = j = p
    keep = cnt[vals[p]]
    if side == "up":
        j = len(vals) - 1
        keep = sum(cnt[x] for x in vals[p:])
    elif side == "down":
        i = 0
        keep = sum(cnt[x] for x in vals[:p + 1])
    while keep < tk:
        opts = []
        if i > 0 and side != "down":
            opts.append(-1)
        if j < len(vals) - 1 and side != "up":
            opts.append(1)
        if not opts:
            break
        if r.choice(opts) < 0:
            i -= 1
            keep += cnt[vals[i]]
        else:
            j += 1
            keep += cnt[vals[j]]
    return i, j, keep


def _tune(r, children, pe, slot, xs_c, rel_c, tk, last, lastmax=3, window=None, short=False):
    """A gate (fail condition) that the planted input passes, with an exact share in 1/40..1/2 of `children`,
    keeping close to tk of them (the last gate: 1 to 3)."""
    n = len(children)
    tpls = [("W", x) for x in xs_c] + [("NW", x) for x in xs_c] + [("LO", x) for x in xs_c] + \
           [("HI", x) for x in xs_c] + [("MOD", x) for x in xs_c] + [("REL", x) for x in rel_c] * 2
    if short:   # X4: compact gate conditions only (no `or` / `not (... and ...)`, except `!=` for the last gate)
        tpls = [t for t in tpls if t[0] not in ("NW",) and (last or t[0] != "W")]
    r.shuffle(tpls)
    cache, best = {}, None
    for kind, x in tpls[:14]:
        if kind == "REL":
            fx, fy = _ce(x[0], slot), _ce(x[1], slot)
            tag = "rel" + _rx(x[0]) + "|" + _rx(x[1])
            if tag not in cache:
                cache[tag] = [fx(e) - fy(e) for e in children]
            zs, zstar = cache[tag], fx(pe) - fy(pe)
        else:
            f = _ce(x, slot)
            tag = _rx(x)
            if tag not in cache:
                cache[tag] = [f(e) for e in children]
            zs, zstar = cache[tag], f(pe)
        cnt = {}
        for z in zs:
            cnt[z] = cnt.get(z, 0) + 1
        vals = sorted(cnt)
        p = vals.index(zstar)
        cond = None
        if kind == "MOD":
            bm = None
            ms = list(range(3, 14))
            r.shuffle(ms)
            for m in ms:
                keep = sum(c for z, c in cnt.items() if z % m == zstar % m)
                if not _in_bounds(keep, n) or (last and keep > lastmax):
                    continue
                hi, lo = max(keep, tk), min(keep, tk)
                if bm is None or hi * bm[2] < bm[1] * lo:
                    bm = (m, hi, lo, keep)
            if bm is not None:
                cond, keep = ["cmp", "!=", ["%", x, bm[0]], N(zstar % bm[0])], bm[3]
        else:
            side = {"W": "both", "NW": "both", "LO": "up", "HI": "down", "REL": r.choice(["up", "down"])}[kind]
            i, j, keep = _expand(vals, cnt, p, side, tk, r)
            if not _in_bounds(keep, n) or (last and keep > lastmax) or (i == 0 and j == len(vals) - 1):
                continue
            lo_c = ["cmp", "<", x, N(vals[i])] if kind != "REL" else None
            hi_c = ["cmp", ">", x, N(vals[j])] if kind != "REL" else None
            if kind == "REL":
                a, b = x
                if j == len(vals) - 1:      # pass iff a - b >= c  ->  fail if a < b + c
                    c, op = vals[i], "<"
                else:                       # pass iff a - b <= c  ->  fail if a > b + c
                    c, op = vals[j], ">"
                if i > 0 and j < len(vals) - 1:
                    continue
                if c > 0:
                    cond = ["cmp", op, a, ["+", b, N(c)]]
                elif c == 0:
                    cond = ["cmp", op, a, b]
                else:
                    cond = ["cmp", op, ["+", a, N(-c)], b]
            elif i == 0:
                cond = hi_c
            elif j == len(vals) - 1:
                cond = lo_c
            elif i == j:
                cond = ["cmp", "!=", x, N(vals[i])]
            elif kind == "NW":
                cond = ["not", ["and", ["cmp", ">=", x, N(vals[i])], ["cmp", "<=", x, N(vals[j])]]]
            else:
                cond = ["or", lo_c, hi_c]
        if cond is None or (window is not None and not window[0] <= keep <= window[1]):
            continue
        if last:
            return cond, keep
        hi, lo = max(keep, tk), min(keep, tk)
        if hi <= 2 * lo:
            return cond, keep
        if best is None or hi * best[3] < best[2] * lo:
            best = (cond, keep, hi, lo)
    if best is not None and best[2] <= 4 * best[3]:
        return best[0], best[1]
    return None, 0


def _target(r, num, den, w, wsum):
    """Fixed-point share (num/den)**(w/wsum) with jitter, clipped to 1/30..0.45."""
    if num >= den:
        p = SCALE
    else:
        p = _iroot(SCALE ** wsum * num ** w // den ** w, wsum)
    p = p * r.between(800, 1250) // 1000
    return max(SCALE // 30, min(SCALE * 45 // 100, p))


def _build(level, seed):
    kn = knobs(level)
    v, rr, k = kn["inputs"], kn["range"], kn["gates"]
    params = _NAMES[:v]
    groups, nfinal = _layout(v, k)
    nf = len(groups)
    slot = _slots(params)
    root = R("tier4", EPOCH, NAME, level, seed)
    two = level >= 3
    weights = [3 + j for j in range(nf)]
    for attempt in range(60):
        r = root.child("try", attempt)
        plant = [r.between(0, rr) for _ in range(v)]
        ms = r.sample(_PRIMES, 2)
        q = r.between(7, 12)
        ntarget = min(NCAP, 3 * q ** nfinal // 2)
        ctx = {"two": two, "prod": level >= 4, "mods": {"s": ms[0], "t": ms[1]}, "params": params, "level": level,
               "prod_at": r.below(nf) if level >= 4 else -1,
               "if_at": 1 + r.below(nf - 1) if level >= 5 else -1,
               "loop_at": nf + r.below(nfinal) if level >= 5 else -1}
        pop = [[0] * (v + 3)]
        penv = [0] * (v + 3)
        blocks, used, ok = [], [], True
        for j in range(k):
            new = groups[j] if j < nf else []
            later = sum(len(g) for g in groups[j + 1:])
            done = False
            for tries in range(10):
                rb = r.child("block", j, tries)
                body = _body(rb, ctx, j, new, used)
                run = _cs(body, slot)
                children = []
                sl = [slot[x] for x in new]
                if not sl:
                    for e0 in pop:
                        e = e0[:]
                        run(e)
                        children.append(e)
                else:
                    for e0 in pop:
                        for combo in itertools.product(range(rr + 1), repeat=len(sl)):
                            e = e0[:]
                            for s_, x in zip(sl, combo):
                                e[s_] = x
                            run(e)
                            children.append(e)
                pe = penv[:]
                for x in new:
                    pe[slot[x]] = plant[params.index(x)]
                run(pe)
                nc = len(children)
                if j < nf:
                    p = _target(rb, ntarget, nc * (rr + 1) ** later, weights[j], sum(weights[j:]))
                    tk = max(1, nc * p // SCALE)
                elif j < k - 1:
                    rem = k - j
                    p = _target(rb, 3, 2 * nc, 1, rem)
                    tk = max(1, nc * p // SCALE)
                else:
                    tk = rb.between(1, 2)
                deps = dict((x, frozenset([x])) for x in used + new)
                for blk in blocks:
                    _ds(blk[1], deps)
                _ds(body, deps)
                xs_all, rel_all = _xcands(two, used + new)
                xs_c = [x for x in xs_all if len(_dx(x, deps)) >= 2 and all(y in _dx(x, deps) for y in new)]
                rel_c = [x for x in rel_all if len(_dx(x[0], deps) | _dx(x[1], deps)) >= 2 and
                         all(y in (_dx(x[0], deps) | _dx(x[1], deps)) for y in new)]
                gate, keep = _tune(rb, children, pe, slot, xs_c, rel_c, tk, j == k - 1)
                if gate is None:
                    continue
                g = _cc(gate, slot)
                surv = [e for e in children if not g(e)]
                if g(pe) or len(surv) != keep:
                    raise AssertionError("unlock: gate tuning disagrees with the compiled gate")
                blocks.append([list(new), body, gate])
                pop, penv, done = surv, pe, True
                break
            if not done:
                ok = False
                break
            used = used + list(new)
            if j == nf - 1:
                nfront = len(pop)
        if not ok or not 1 <= len(pop) <= 3 or 4 * len(pop) > nfront:
            continue
        key = {"v": v, "R": rr, "params": params, "blocks": blocks}
        if _structure(key):
            continue
        peak, nonneg = _bounds(key)
        if peak > LIMIT or not nonneg:
            continue
        sols, tvis, shares, _ = _search(key)
        if sorted(sols) != sorted(e[:v] for e in pop) or plant not in sols:
            raise AssertionError("unlock: the exact search disagrees with the construction")
        return key, sols, tvis, shares, nfront, peak
    raise RuntimeError("unlock: no instance for level %s seed %s" % (level, seed))


def _reads_st(cond):
    text = _cx(cond)
    return re.search(r"\bs\b", text) is not None and re.search(r"\bt\b", text) is not None


def _build_x(level, seed):
    """The X regime (family levels 21-24): same size as family level 4, exactly one passing input, front blocks =
    min(k - ceil(k/2), v - 1), near-unlocks (inputs that reach the last gate and fail there) counted exactly, a flat
    front from X3, every gate reading both s and t, one loop and one if/else at X4. Up to 400 sub-seeds."""
    x = _XLEVEL[level]
    kn = knobs(level)
    v, rr, k = kn["inputs"], kn["range"], kn["gates"]
    params = _NAMES[:v]
    groups, nfinal = _layout(v, k, True)
    nf = len(groups)
    slot = _slots(params)
    root = R("tier4", EPOCH, NAME, level, seed)
    weights = [3 + j for j in range(nf)]
    tb = [sum((rr + 1) ** (y + 1) for y in range(len(g))) for g in groups]
    smax0 = (T_MAX_X - tb[0]) // tb[1]            # block-0 survivors allowed by the T bound (nf = 2)
    for attempt in range(400):
        r = root.child("try", attempt)
        plant = [r.between(0, rr) for _ in range(v)]
        ms = r.sample(_PRIMES, 2)
        q = r.between(7, 12)
        ntarget = min(NCAP, 3 * q ** nfinal // 2)
        etarget = r.between(*_NEAR_TK[x])
        ctx = {"two": True, "prod": True, "mods": {"s": ms[0], "t": ms[1]}, "params": params, "level": level,
               "prod_at": r.below(nf),
               "if_at": 1 + r.below(nf - 1) if x == 4 else -1,
               "loop_at": nf + r.below(nfinal) if x == 4 else -1, "short": x == 4}
        pop = [[0] * (v + 3)]
        penv = [0] * (v + 3)
        blocks, used, ok, nfront = [], [], True, 0
        for j in range(k):
            new = groups[j] if j < nf else []
            later = sum(len(g) for g in groups[j + 1:])
            done = False
            for tries in range(10):
                rb = r.child("block", j, tries)
                body = _body(rb, ctx, j, new, used)
                run = _cs(body, slot)
                children = []
                sl = [slot[xx] for xx in new]
                if not sl:
                    for e0 in pop:
                        e = e0[:]
                        run(e)
                        children.append(e)
                else:
                    for e0 in pop:
                        for combo in itertools.product(range(rr + 1), repeat=len(sl)):
                            e = e0[:]
                            for s_, xv in zip(sl, combo):
                                e[s_] = xv
                            run(e)
                            children.append(e)
                pe = penv[:]
                for xx in new:
                    pe[slot[xx]] = plant[params.index(xx)]
                run(pe)
                nc = len(children)
                window, lastmax = None, 3
                if j < nf:
                    if x >= 3:      # flat front: every front gate passes 1/5 to 1/3 of what reaches it
                        tk = max(1, nc * rb.between(22, 31) // 100)
                        window = ((nc + 4) // 5, nc // 3)
                    else:
                        p = _target(rb, ntarget, nc * (rr + 1) ** later, weights[j], sum(weights[j:]))
                        tk = max(1, nc * p // SCALE)
                elif j == k - 2:
                    tk = etarget
                    window = _NEAR_KEEP[x]
                elif j < k - 1:
                    tk = max(1, nc * _target(rb, etarget, nc, 1, k - 1 - j) // SCALE)
                else:
                    tk, lastmax = 1, 1
                deps = dict((xx, frozenset([xx])) for xx in used + new)
                for blk in blocks:
                    _ds(blk[1], deps)
                _ds(body, deps)
                xs_all, rel_all = _xcands(True, used + new)
                xs_c = [xe for xe in xs_all if len(_dx(xe, deps)) >= 2 and all(y in _dx(xe, deps) for y in new)]
                rel_c = [xe for xe in rel_all if len(_dx(xe[0], deps) | _dx(xe[1], deps)) >= 2 and
                         all(y in (_dx(xe[0], deps) | _dx(xe[1], deps)) for y in new)]
                if x == 4:          # every gate condition reads both s and t
                    xs_c = [xe for xe in xs_c if _reads_st(["cmp", "<", xe, N(0)])]
                    rel_c = [xe for xe in rel_c if _reads_st(["cmp", "<", xe[0], xe[1]])]
                gate, keep = _tune(rb, children, pe, slot, xs_c, rel_c, tk, j == k - 1, lastmax, window, x == 4)
                if gate is None:
                    continue
                g = _cc(gate, slot)
                surv = [e for e in children if not g(e)]
                if g(pe) or len(surv) != keep:
                    raise AssertionError("unlock: gate tuning disagrees with the compiled gate")
                if j == 0 and len(surv) > smax0:
                    continue
                blocks.append([list(new), body, gate])
                pop, penv, done = surv, pe, True
                break
            if not done:
                ok = False
                break
            used = used + list(new)
            if j == nf - 1:
                nfront = len(pop)
        if not ok or len(pop) != 1 or 4 * len(pop) > nfront:
            continue
        key = {"v": v, "R": rr, "params": params, "blocks": blocks}
        if _structure(key):
            continue
        if x == 4 and not all(_reads_st(b[2]) for b in blocks):
            continue
        peak, nonneg = _bounds(key)
        if peak > LIMIT or not nonneg:
            continue
        sols, tvis, shares, probe = _search(key, probes=64)
        if sorted(sols) != sorted(e[:v] for e in pop) or plant not in sols:
            raise AssertionError("unlock: the exact search disagrees with the construction")
        near = shares[-1][1] - shares[-1][0]
        if tvis > T_MAX_X or near < _NEAR_MIN[x] or (x == 1 and near > _NEAR_KEEP[1][1] - 1):
            continue
        key = dict(key, T=tvis)
        prompt = _prompt_x(level, seed, key)
        if _HEADER_CHARS + len(prompt.rstrip("\n")) + 1 > LEN_MAX_X:
            continue
        if x > 1 and len(prompt) > _x1_len(seed) + LEN_SLACK_X:
            continue
        if x == 1 and len(prompt) < LEN_MIN_X1:
            continue
        return key, sols, tvis, shares, nfront, peak, near, probe[-1], prompt
    raise RuntimeError("unlock: no instance for level %s seed %s" % (level, seed))


def _x1_len(seed):
    if seed not in _X1_LEN:
        _X1_LEN[seed] = len(generate(21, seed)["prompt"])
    return _X1_LEN[seed]


def _prompt_x(level, seed, key):
    v, rr = key["v"], key["R"]
    code = _render(key["params"], key["blocks"])
    ex = R("tier4", EPOCH, NAME, level, seed).child("example")
    example = [ex.between(0, rr) for _ in range(v + 1)]
    names = ", ".join(key["params"])
    ops = "`%` and `//` are" if "//" in code else "`%` is"
    loop = " `range(n)` gives i = 0, 1, ..., n - 1." if "range(" in code else ""
    return ("Find an input for which this Python 3 function returns True.\n\n```python\n%s\n```\n\n"
            "The function takes %d whole numbers %s, each from 0 to %d inclusive. Exactly one input in this range "
            "makes it return True; almost every other input makes it return False. It is plain "
            "Python 3 on whole numbers; %s only ever applied to numbers that are 0 or more.%s\n\n"
            "Give one input that makes the function return True, as a list of the %d numbers in the order of the "
            "parameters (%s). Any such input is accepted.\n"
            "Finish with one line in this form (the example has %d numbers, so it is only a format example): "
            "`ANSWER: %s`\n") % (code, v, names, rr, ops, loop, v, names, v + 1, _fmt(example))


def _wrongs_x(key, ref, nears):
    out = []
    v, rr = key["v"], key["R"]
    picks = [nears[0], nears[-1]] if len(nears) >= 2 else list(nears)
    for n_ in picks:
        out.append(["an input that passes every gate but the last", _fmt(n_)])
    alt = list(ref)
    alt[-1] = (alt[-1] + 1) % (rr + 1)
    out.append(["the passing input with one value moved by 1", _fmt(alt)])
    alt = list(ref)
    alt[0] = rr + 1
    out.append(["a value out of range", _fmt(alt)])
    return out


def _fmt(vals):
    return "[%s]" % ", ".join(str(x) for x in vals)


def _wrongs(key, ref):
    out = []
    v, rr = key["v"], key["R"]
    done = False
    for pos in range(v - 1, -1, -1):
        for delta in (1, -1, 2, -2, 3, -3):
            alt = list(ref)
            alt[pos] += delta
            if 0 <= alt[pos] <= rr and not _truth(key, alt):
                out.append(["a passing input with one value changed", _fmt(alt)])
                done = True
                break
        if done:
            break
    alt = list(ref)
    alt[0] = rr + 1
    out.append(["a value out of range", _fmt(alt)])
    out.append(["one value missing", _fmt(ref[:-1])])
    return out


def generate(level, seed):
    kn = knobs(level)
    if level in _XLEVEL:
        key, sols, tvis, shares, nfront, peak, near, reach, prompt = _build_x(level, seed)
        ref = sols[0]
        nears = [list(e) for e in reach if list(e) != list(ref)]
        key = dict(key, ref=ref, wrong=_wrongs_x(key, ref, nears))
        code = _render(key["params"], key["blocks"])
        meta = dict(kn, passing=1, T=tvis, front_survivors=nfront, shares=shares, peak=peak,
                    lines=code.count("\n") + 1, chars=len(prompt), x=_XLEVEL[level], near_unlocks=near)
        return {"prompt": prompt, "key": key, "meta": meta}
    key, sols, tvis, shares, nfront, peak = _build(level, seed)
    v, rr = key["v"], key["R"]
    code = _render(key["params"], key["blocks"])
    ex = R("tier4", EPOCH, NAME, level, seed).child("example")
    example = [ex.between(0, rr) for _ in range(v + 1)]
    names = ", ".join(key["params"])
    ops = "`%` and `//` are" if "//" in code else "`%` is"
    loop = " `range(n)` gives i = 0, 1, ..., n - 1." if "range(" in code else ""
    prompt = ("Find an input for which this Python 3 function returns True.\n\n```python\n%s\n```\n\n"
              "The function takes %d whole numbers %s, each from 0 to %d inclusive. At least one input in this range "
              "makes it return True (at most three do); almost every other input makes it return False. It is plain "
              "Python 3 on whole numbers; %s only ever applied to numbers that are 0 or more.%s\n\n"
              "Give one input that makes the function return True, as a list of the %d numbers in the order of the "
              "parameters (%s). Any such input is accepted.\n"
              "Finish with one line in this form (the example has %d numbers, so it is only a format example): "
              "`ANSWER: %s`\n") % (code, v, names, rr, ops, loop, v, names, v + 1, _fmt(example))
    ref = sols[0]
    key = dict(key, ref=ref, wrong=_wrongs(key, ref))
    meta = dict(kn, passing=len(sols), T=tvis, front_survivors=nfront, shares=shares, peak=peak,
                lines=code.count("\n") + 1, chars=len(prompt))
    return {"prompt": prompt, "key": key, "meta": meta}


def _parse(answer):
    text = str(answer).strip().strip("`'\"").strip()
    if len(text) >= 2 and text[0] + text[-1] in ("[]", "()"):
        text = text[1:-1]
    toks = [t for t in re.split(r"[\s,]+", text.strip()) if t]
    if not toks or not all(re.match(r"^[+-]?\d+$", t) for t in toks):
        return None
    return [int(t) for t in toks]


def check(key, answer):
    try:
        vals = _parse(answer)
        if vals is None:
            return False, "the answer must be a list of whole numbers, like [1, 2, 3]"
        if len(vals) != key["v"]:
            return False, "expected %d numbers, found %d" % (key["v"], len(vals))
        if any(x < 0 or x > key["R"] for x in vals):
            return False, "a value is outside 0..%d" % key["R"]
        if _truth(key, vals):
            return True, "ok"
        return False, "the function returns False for this input"
    except Exception as e:  # never raise
        return False, "unreadable answer (%s)" % type(e).__name__


def reference(key):
    return _fmt(key["ref"])


def wrong(key):
    return [(lab, ans) for lab, ans in key["wrong"]]


def _gates_passed(key, values):
    """How many gates the run passes before a `return False` (all of them: the function returns True)."""
    env = dict(zip(key["params"], values))
    for j, (new, body, gate) in enumerate(key["blocks"]):
        _exs(body, env)
        if _evc(gate, env):
            return j
    return len(key["blocks"])


def score(key, answer):
    """(right, Q, detail). Q = 1. detail: sub, parsed (the model's own input), wrong_kind (`near-unlock` = the run
    reaches the last gate and fails there, `early-fail`, `out-of-range`, `unreadable`), num, diag (gates_passed and
    gates of the model's own input). Never holds the expected input; never raises."""
    k = len(key["blocks"])
    out = {"sub": [0], "parsed": [], "wrong_kind": "unreadable", "num": [], "diag": {"gates_passed": None, "gates": k}}
    try:
        vals = _parse(answer)
        if vals is None or len(vals) != key["v"]:
            return 0, 1, out
        out["parsed"] = vals
        if any(x < 0 or x > key["R"] for x in vals):
            out["wrong_kind"] = "out-of-range"
            return 0, 1, out
        gp = _gates_passed(key, vals)
        out["diag"]["gates_passed"] = gp
        if gp == k:
            out["sub"], out["wrong_kind"] = [1], None
            return 1, 1, out
        out["wrong_kind"] = "near-unlock" if gp == k - 1 else "early-fail"
        return 0, 1, out
    except Exception:
        return 0, 1, out


def work(key):
    """Partial assignments visited by the exact depth-first count (meta T)."""
    return key["T"] if "T" in key else _search(key)[1]


def selfcheck(levels=(1, 2, 3, 4), seeds=(1, 2)):
    fails = []
    for level in levels:
        for seed in seeds:
            tag = "%s L%s s%s" % (NAME, level, seed)
            a, b = generate(level, seed), generate(level, seed)
            if a != b:
                fails.append(tag + ": not deterministic")
            key, prompt, meta = a["key"], a["prompt"], a["meta"]
            v, rr = key["v"], key["R"]
            kn = knobs(level)
            if (v, rr, len(key["blocks"])) != (kn["inputs"], kn["range"], kn["gates"]):
                fails.append(tag + ": size differs from the level table")
            m = re.search(r"```python\n(.*?)\n```", prompt, re.S)
            ns = {}
            try:
                exec(m.group(1), ns)  # second way: Python itself runs the rendered text
                fn = ns["check"]
            except Exception as e:
                fails.append(tag + ": the rendered function does not run (%s)" % type(e).__name__)
                continue
            sols, tvis, shares, probe = _search(key, probes=6)
            if len(sols) != meta["passing"] or tvis != meta["T"] or shares != meta["shares"]:
                fails.append(tag + ": the search disagrees with meta")
            xl = _XLEVEL.get(level)
            if not (len(sols) == 1 if xl else 1 <= len(sols) <= 3):
                fails.append(tag + ": %d passing inputs" % len(sols))
            rs = R("tier4", EPOCH, NAME, "selfcheck", level, seed)
            tests = [list(s) for s in sols] + [x for pr in probe for x in pr]
            for s in sols:
                for pos in range(v):
                    for x in range(rr + 1):
                        tests.append(s[:pos] + [x] + s[pos + 1:])
            tests += [[rs.between(0, rr) for _ in range(v)] for _ in range(300)]
            slot = _slots(key["params"])
            comp = _compiled(key)
            bad = 0
            for inp in tests:
                env = list(inp) + [0, 0, 0]
                via_c = True
                for sl, run, gate in comp:
                    run(env)
                    if gate(env):
                        via_c = False
                        break
                try:
                    via_r = _truth(key, inp)
                except _Bound:
                    fails.append(tag + ": checked run hit the value bound")
                    break
                if not (bool(fn(*inp)) == via_c == via_r == (inp in sols)):
                    bad += 1
            if bad:
                fails.append(tag + ": exec of the rendered function disagrees with the interpreters on %d inputs" % bad)
            if meta["D"] <= BRUTE_MAX:
                brute = [list(x) for x in itertools.product(range(rr + 1), repeat=v) if fn(*x)]
                if brute != sols:
                    fails.append(tag + ": brute force over the exec'd text disagrees with the count")
            if not check(key, reference(key))[0]:
                fails.append(tag + ": reference rejected")
            if key["ref"] != sols[0]:
                fails.append(tag + ": reference is not the smallest passing input")
            ws = wrong(key)
            if len(ws) < 2:
                fails.append(tag + ": fewer than 2 wrong answers")
            for lab, ans in ws:
                if check(key, ans)[0]:
                    fails.append(tag + ": wrong answer accepted (%s)" % lab)
            for s in sols:
                if _fmt(s) in prompt or " ".join(str(x) for x in s) in prompt:
                    fails.append(tag + ": a passing input occurs in the prompt")
            if any(ord(ch) > 126 or (ord(ch) < 32 and ch != "\n") for ch in prompt):
                fails.append(tag + ": non-ASCII or control character in the prompt")
            if any(line != line.rstrip() for line in prompt.split("\n")):
                fails.append(tag + ": trailing space")
            ex = re.findall(r"`ANSWER: \[([^\]]*)\]`", prompt)
            if len(ex) != 1 or len(ex[0].split(",")) == v or not prompt.rstrip().endswith("`"):
                fails.append(tag + ": the format example is missing or has the answer's length")
            for j, (ps, rc) in enumerate(shares):
                if not _in_bounds(ps, rc):
                    fails.append(tag + ": gate %d share %d/%d outside 1/40..1/2" % (j + 1, ps, rc))
            peak, nonneg = _bounds(key)
            if peak > LIMIT or not nonneg:
                fails.append(tag + ": value bound or a negative operand of % or //")
            for msg in _structure(key):
                fails.append(tag + ": " + msg)
            if 4 * len(sols) > meta["front_survivors"]:
                fails.append(tag + ": a one-pass forward solver would succeed too often")
            code = m.group(1)
            if level >= 4 and not re.search(r"\b[a-z] \* [a-z]\b", code.replace("i * ", "")):
                fails.append(tag + ": no product of two inputs")
            has_loop_if = "for i in range(" in code and "\n    else:" in code
            if xl:
                if has_loop_if != (xl == 4) or ("for i in range(" in code) != (xl == 4) or ("\n    else:" in code) != (xl == 4):
                    fails.append(tag + ": loop and if/else must be present exactly at X4")
            elif level >= 5 and not has_loop_if:
                fails.append(tag + ": loop or if/else missing")
            if xl:
                full = _HEADER_CHARS + len(prompt.rstrip("\n")) + 1
                try:
                    import ladder
                    if len(ladder.HEADER) != _HEADER_CHARS:
                        fails.append(tag + ": _HEADER_CHARS is stale")
                except Exception:
                    pass
                if full > LEN_MAX_X:
                    fails.append(tag + ": full prompt %d > %d" % (full, LEN_MAX_X))
                if xl > 1 and len(prompt) > _x1_len(seed) + LEN_SLACK_X:
                    fails.append(tag + ": prompt longer than X1 + %d" % LEN_SLACK_X)
                if tvis > T_MAX_X:
                    fails.append(tag + ": T %d > %d" % (tvis, T_MAX_X))
                if "Exactly one input in this range makes it return True" not in prompt:
                    fails.append(tag + ": the X sentence is missing")
                if len(_layout(v, len(key["blocks"]), True)[0]) != 2 or [len(g) for g in _layout(v, 5, True)[0]] != [2, 2]:
                    fails.append(tag + ": X layout is not 2 front blocks of 2 inputs")
                near = shares[-1][1] - shares[-1][0]
                if near != meta["near_unlocks"] or near < _NEAR_MIN[xl] or (xl == 1 and near > 3):
                    fails.append(tag + ": near-unlocks %d out of range for X%d" % (near, xl))
                nf_gates = len(_layout(v, len(key["blocks"]), True)[0])
                if xl >= 3:
                    for j in range(nf_gates):
                        ps, rc = shares[j]
                        if not (5 * ps >= rc and 3 * ps <= rc):
                            fails.append(tag + ": front gate %d share %d/%d outside 1/5..1/3" % (j + 1, ps, rc))
                if xl == 4 and not all(_reads_st(b[2]) for b in key["blocks"]):
                    fails.append(tag + ": a gate does not read both s and t")
                sc = score(key, reference(key))
                if sc[0] != 1 or sc[2]["wrong_kind"] is not None:
                    fails.append(tag + ": score of the reference is not 1")
                kinds = [score(key, ans)[2]["wrong_kind"] for _, ans in ws]
                if "near-unlock" not in kinds or "out-of-range" not in kinds:
                    fails.append(tag + ": wrong answers lack a near-unlock or an out-of-range one")
                nb = sum(1 for inp in itertools.product(range(rr + 1), repeat=v)
                         if _gates_passed(key, inp) == len(key["blocks"]) - 1)
                if nb != near:
                    fails.append(tag + ": brute-force near-unlock count %d differs from %d" % (nb, near))
                if work(key) != tvis:
                    fails.append(tag + ": work() differs from T")
    return fails


if __name__ == "__main__":
    f = selfcheck()
    print("selfcheck %s: %s" % (NAME, "OK" if not f else "; ".join(f)))
    raise SystemExit(1 if f else 0)
