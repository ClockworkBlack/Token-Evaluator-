"""SPEC: specification to code, with no way to run it. The model writes `transform(rec)` for K numbered rules.

Levels: K rules = 4, 7, 12, 20, 32, 50, 80, 128, then x1.6 per level (205, 328, 524, 839, ...). Hidden tests = 200, 200,
220, 250, 280, 320, 360, 400 records, 400 at level 9; from level 10 max(400, K // 2) records, more if the coverage
witnesses need it (at most max(400, K)): 400, 400, 419, 671, ... Compound conditions ("(A) and (B)", "(A) or (B)",
"not (A)") from level 3; control rules ("skip the next j rules", "stop", always behind a condition) from level 5.
A record has eight fields: qty, price, score (int), name, code (str), tags (list of str), vip (bool), region (str).
Each rule is an optional condition (14 forms) plus one action (about 30 forms); a fixed preamble defines every phrase once.
In the head: read K rules in English and turn each into exact Python without running anything; every phrase has an
edge case that matters (floor division of negatives, % of negatives, inclusive ranges, case-sensitive matching,
de-duplicating keeps the first, skip counts rules by position), and the rules interact through the shared record.
Coverage (asserted while generating, by simulation from the state each test has when it reaches the rule): every rule's
condition is true on some hidden test and false on another; deleting any rule changes some test's output; moving any
numeric threshold of a condition by one in either direction changes some test's output (for integers that includes
swapping "at least" with "more than" and "at most" with "less than"). A rule that cannot be covered is regenerated
from the values the tests actually hold at that point; the hidden tests are witnesses chosen from a seeded pool of
random records, filled up with further pool records.
Generation: levels 1-9 iterate a repair loop (re-simulate the whole pool, regenerate every uncovered rule, repeat),
which stops converging above about 200 rules. From level 10 rules are made in one left-to-right pass: the prefix state
of every pool record is kept, each coverage claim carries up to 3 witness records whose mutated state runs alongside,
and a candidate rule is redrawn unless it is coverable where it stands and leaves every earlier claim a live witness
(a stop rule may end at most 1/16 of the records reaching it, so enough records reach the end). The hidden tests are a
greedy small set of witnesses. Levels 1-9 are unchanged by this; level 12 builds in about 12 s.
check(): the model's code runs in a child process (`python3 -I`, 20 s limit), never in the grader's own process; every
returned value is compared exactly, types included (True is not 1, a tuple is not a list).
Reference: Python source emitted from the rule objects. Wrong: one rule dropped; one threshold off by one; two
neighbouring rules swapped (a pair whose swap changes an output).
Two-way key: the generator's own rule interpreter against exec() of the emitted source, on all hidden tests plus
2,000 further random records; selfcheck also re-verifies every coverage claim with exec() of mutated emitted sources.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

from rng import R, EPOCH

NAME = "spec"
TITLE = "Implement the specification"
SKILL = "specification to exact code without running it"
ANSWER_KIND = "code"

_SIZES = {1: 4, 2: 7, 3: 12, 4: 20, 5: 32, 6: 50, 7: 80, 8: 128}
_TESTS = {1: 200, 2: 200, 3: 220, 4: 250, 5: 280, 6: 320, 7: 360, 8: 400}
NUMS = ["qty", "price", "score"]
STRS = ["name", "code"]
KEYS = ["qty", "price", "score", "name", "code", "tags", "vip", "region"]
REGIONS = ["north", "south", "east", "west", "central"]
TAGS = ["red", "blue", "green", "new", "sale", "old", "gift", "bulk"]
TAGS_EXTRA = ["promo", "flash"]
_SYL = ["ka", "lo", "mi", "ra", "ne", "to", "su", "vi", "da", "pe", "bo", "ri"]
_CODE_CH = "ABCDEFGHJKabcdefgh0123456789-"
_ADD_CH = "abcxyzKQR019-"
_TIMEOUT = 20
_MARK = "@@T4SPEC-RESULT@@"
_FAST_FROM = 10    # first level built by the one-pass generator (levels below keep the repair loop)
_FAST_WIT = 3      # witnesses tracked per coverage claim
_FAST_TRIES = 80   # redraws per position before the attempt is abandoned
_FAST_STOP = 16    # a stop rule may end at most 1/16 of the records that reach it


def knobs(level):
    level = max(1, int(level))
    k = _SIZES.get(level)
    if k is None:
        k = int(round(_SIZES[8] * 1.6 ** (level - 8)))
    kn = {"rules": k, "tests": _TESTS.get(level, 400), "compound": level >= 3, "control": level >= 5,
          "pool": min(2600, 600 + 14 * k)}
    if level >= _FAST_FROM:
        kn["tests"] = max(400, k // 2)
        kn["tests_max"] = max(400, k)
    return kn


# ---------------------------------------------------------------- records
def _word(r):
    w = "".join(r.choice(_SYL) for _ in range(r.between(1, 3)))
    style = r.below(4)
    if style == 1:
        return w.capitalize()
    if style == 2:
        return w.upper()
    return w


def _record(r):
    if r.chance(1, 40):
        name = ""
    else:
        name = _word(r)
        for _ in range(r.below(3)):
            name += " " * r.between(1, 2) + _word(r)
        if r.chance(1, 4):
            name = " " * r.between(1, 2) + name
        if r.chance(1, 4):
            name += " " * r.between(1, 2)
    code = "" if r.chance(1, 40) else "".join(r.choice(_CODE_CH) for _ in range(r.between(2, 8)))
    if code and r.chance(1, 6):
        p = r.below(len(code) + 1)
        code = code[:p] + " " * r.between(1, 2) + code[p:]
    return {"qty": r.between(0, 60), "price": r.between(0, 1500), "score": r.between(-60, 60), "name": name,
            "code": code, "tags": [r.choice(TAGS) for _ in range(r.below(6))], "vip": r.chance(1, 2),
            "region": r.choice(REGIONS)}


def _copy(s):
    d = dict(s)
    d["tags"] = list(s["tags"])
    return d


# ---------------------------------------------------------------- rule language (all lists, so JSON-round-trip safe)
# condition atoms: ["cmp", F, op, N] ["between", F, A, B] ["parity", F, 0|1] ["divisible", F, D] ["starts", S, x]
#   ["contains", S, x] ["len", S, op, N] ["hastag", x] ["ntags", op, N] ["vip", bool] ["regionin", [..]]
# compound: ["and", A, B] ["or", A, B] ["not", A];  rule = [condition or None, action]
_OPS = [">=", "<=", ">", "<", "=="]
_OP_EN = {">=": "is at least", "<=": "is at most", ">": "is more than", "<": "is less than", "==": "is exactly"}


def _cmp(op, a, b):
    if op == ">=":
        return a >= b
    if op == "<=":
        return a <= b
    if op == ">":
        return a > b
    if op == "<":
        return a < b
    return a == b


def _cond(c, s):
    k = c[0]
    if k == "and":
        return _cond(c[1], s) and _cond(c[2], s)
    if k == "or":
        return _cond(c[1], s) or _cond(c[2], s)
    if k == "not":
        return not _cond(c[1], s)
    if k == "cmp":
        return _cmp(c[2], s[c[1]], c[3])
    if k == "between":
        return c[2] <= s[c[1]] and s[c[1]] <= c[3]
    if k == "parity":
        return s[c[1]] % 2 == c[2]
    if k == "divisible":
        return s[c[1]] % c[2] == 0
    if k == "starts":
        return s[c[1]][:len(c[2])] == c[2]
    if k == "contains":
        return s[c[1]].find(c[2]) >= 0
    if k == "len":
        return _cmp(c[2], len(s[c[1]]), c[3])
    if k == "hastag":
        return any(t == c[1] for t in s["tags"])
    if k == "ntags":
        return _cmp(c[1], len(s["tags"]), c[2])
    if k == "vip":
        return s["vip"] == c[1]
    if k == "regionin":
        return any(s["region"] == x for x in c[1])
    raise ValueError("unknown condition %r" % (k,))


def _replace(s, old, new):
    out, i = [], 0
    while i < len(s):
        if s[i:i + len(old)] == old:
            out.append(new)
            i += len(old)
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


def _act(a, s):
    """Apply action a to state s in place. Returns 0, a positive skip count, or -1 for stop."""
    k = a[0]
    if k == "add":
        s[a[1]] = s[a[1]] + a[2]
    elif k == "sub":
        s[a[1]] = s[a[1]] - a[2]
    elif k == "mul":
        s[a[1]] = s[a[1]] * a[2]
    elif k == "fdiv":
        s[a[1]] = s[a[1]] // a[2]
    elif k == "mod":
        s[a[1]] = s[a[1]] - a[2] * (s[a[1]] // a[2])
    elif k == "clamp":
        s[a[1]] = a[2] if s[a[1]] < a[2] else (a[3] if s[a[1]] > a[3] else s[a[1]])
    elif k == "setn":
        s[a[1]] = a[2]
    elif k == "swap":
        s[a[1]], s[a[2]] = s[a[2]], s[a[1]]
    elif k == "addf":
        s[a[1]] = s[a[1]] + s[a[2]]
    elif k == "addlen":
        s[a[1]] = s[a[1]] + len(s[a[2]])
    elif k == "addntags":
        s[a[1]] = s[a[1]] + len(s["tags"])
    elif k == "upper":
        s[a[1]] = s[a[1]].upper()
    elif k == "lower":
        s[a[1]] = s[a[1]].lower()
    elif k == "strip":
        v = s[a[1]]
        while v[:1] == " ":
            v = v[1:]
        while v[-1:] == " ":
            v = v[:-1]
        s[a[1]] = v
    elif k == "append":
        s[a[1]] = s[a[1]] + a[2]
    elif k == "prefix":
        s[a[1]] = a[2] + s[a[1]]
    elif k == "replace":
        s[a[1]] = _replace(s[a[1]], a[2], a[3])
    elif k == "nospace":
        s[a[1]] = "".join(ch for ch in s[a[1]] if ch != " ")
    elif k == "trunc":
        s[a[1]] = s[a[1]][:a[2]]
    elif k == "rev":
        s[a[1]] = "".join(reversed(s[a[1]]))
    elif k == "lpad":
        v = s[a[1]]
        while len(v) < a[3]:
            v = a[2] + v
        s[a[1]] = v
    elif k == "collapse":
        v = s[a[1]]
        while "  " in v:
            v = v.replace("  ", " ")
        s[a[1]] = v
    elif k == "addtag":
        if a[1] not in s["tags"]:
            s["tags"] = s["tags"] + [a[1]]
    elif k == "rmtag":
        s["tags"] = [t for t in s["tags"] if t != a[1]]
    elif k == "sorttags":
        s["tags"] = sorted(s["tags"])
    elif k == "revtags":
        s["tags"] = s["tags"][::-1]
    elif k == "keeptags":
        s["tags"] = s["tags"][:a[1]]
    elif k == "deduptags":
        seen = []
        for t in s["tags"]:
            if t not in seen:
                seen.append(t)
        s["tags"] = seen
    elif k == "setvip":
        s["vip"] = a[1]
    elif k == "togglevip":
        s["vip"] = s["vip"] is False
    elif k == "setregion":
        s["region"] = a[1]
    elif k == "skip":
        return a[1]
    elif k == "stop":
        return -1
    else:
        raise ValueError("unknown action %r" % (k,))
    return 0


def _run_from(rules, start, s, skip=0, trace=None):
    """Run rules[start:] on state s (modified in place) with `skip` rules still to skip; returns s."""
    for i in range(start, len(rules)):
        if skip:
            skip -= 1
            continue
        cond, act = rules[i]
        if cond is not None:
            v = _cond(cond, s)
            if trace is not None:
                trace[i].add(v)
            if not v:
                continue
        code = _act(act, s)
        if code < 0:
            break
        skip = code
    return s


def run_rules(rules, rec, trace=None):
    """The rule interpreter (first way): the output record for one input record."""
    return _run_from(rules, 0, _copy(rec), 0, trace)


# ---------------------------------------------------------------- English
def _q(x):
    return json.dumps(x)


def _cond_en(c):
    k = c[0]
    if k in ("and", "or"):
        return "(%s) %s (%s)" % (_cond_en(c[1]), k, _cond_en(c[2]))
    if k == "not":
        return "not (%s)" % _cond_en(c[1])
    if k == "cmp":
        return "%s %s %d" % (c[1], _OP_EN[c[2]], c[3])
    if k == "between":
        return "%s is between %d and %d (inclusive)" % (c[1], c[2], c[3])
    if k == "parity":
        return "%s is %s" % (c[1], "even" if c[2] == 0 else "odd")
    if k == "divisible":
        return "%s is divisible by %d" % (c[1], c[2])
    if k == "starts":
        return "%s starts with %s" % (c[1], _q(c[2]))
    if k == "contains":
        return "%s contains %s" % (c[1], _q(c[2]))
    if k == "len":
        return "the length of %s %s %d" % (c[1], _OP_EN[c[2]], c[3])
    if k == "hastag":
        return "tags include %s" % _q(c[1])
    if k == "ntags":
        return "the number of tags %s %d" % (_OP_EN[c[1]], c[2])
    if k == "vip":
        return "vip is %s" % ("true" if c[1] else "false")
    return "region is one of [%s]" % ", ".join(_q(x) for x in c[1])


def _act_en(a):
    k = a[0]
    t = {
        "add": lambda: "add %d to %s" % (a[2], a[1]),
        "sub": lambda: "subtract %d from %s" % (a[2], a[1]),
        "mul": lambda: "multiply %s by %d" % (a[1], a[2]),
        "fdiv": lambda: "floor-divide %s by %d" % (a[1], a[2]),
        "mod": lambda: "replace %s by %s modulo %d" % (a[1], a[1], a[2]),
        "clamp": lambda: "clamp %s to the range %d to %d" % (a[1], a[2], a[3]),
        "setn": lambda: "set %s to %d" % (a[1], a[2]),
        "swap": lambda: "swap the values of %s and %s" % (a[1], a[2]),
        "addf": lambda: "add the value of %s to %s" % (a[2], a[1]),
        "addlen": lambda: "add the length of %s to %s" % (a[2], a[1]),
        "addntags": lambda: "add the number of tags to %s" % a[1],
        "upper": lambda: "uppercase %s" % a[1],
        "lower": lambda: "lowercase %s" % a[1],
        "strip": lambda: "strip %s" % a[1],
        "append": lambda: "append %s to %s" % (_q(a[2]), a[1]),
        "prefix": lambda: "prefix %s with %s" % (a[1], _q(a[2])),
        "replace": lambda: ("in %s, delete every %s" % (a[1], _q(a[2])) if a[3] == ""
                            else "in %s, replace every %s with %s" % (a[1], _q(a[2]), _q(a[3]))),
        "nospace": lambda: "remove all spaces from %s" % a[1],
        "trunc": lambda: "truncate %s to %d characters" % (a[1], a[2]),
        "rev": lambda: "reverse %s" % a[1],
        "lpad": lambda: "left-pad %s with %s to %d characters" % (a[1], _q(a[2]), a[3]),
        "collapse": lambda: "collapse spaces in %s" % a[1],
        "addtag": lambda: "add the tag %s" % _q(a[1]),
        "rmtag": lambda: "remove the tag %s" % _q(a[1]),
        "sorttags": lambda: "sort tags",
        "revtags": lambda: "reverse tags",
        "keeptags": lambda: "keep the first %d tags" % a[1],
        "deduptags": lambda: "de-duplicate tags",
        "setvip": lambda: "set vip to %s" % ("true" if a[1] else "false"),
        "togglevip": lambda: "toggle vip",
        "setregion": lambda: "set region to %s" % _q(a[1]),
        "skip": lambda: "skip the next rule" if a[1] == 1 else "skip the next %d rules" % a[1],
        "stop": lambda: "stop",
    }
    return t[k]()


def _rule_en(n, rule):
    cond, act = rule
    if cond is None:
        return "Rule %d: always %s." % (n, _act_en(act))
    return "Rule %d: if %s then %s." % (n, _cond_en(cond), _act_en(act))


# ---------------------------------------------------------------- Python source (second way)
def _f(x):
    return 'r[%s]' % _q(x)


def _cond_src(c):
    k = c[0]
    if k in ("and", "or"):
        return "(%s) %s (%s)" % (_cond_src(c[1]), k, _cond_src(c[2]))
    if k == "not":
        return "not (%s)" % _cond_src(c[1])
    if k == "cmp":
        return "%s %s %d" % (_f(c[1]), c[2], c[3])
    if k == "between":
        return "%d <= %s <= %d" % (c[2], _f(c[1]), c[3])
    if k == "parity":
        return "%s %% 2 == %d" % (_f(c[1]), c[2])
    if k == "divisible":
        return "%s %% %d == 0" % (_f(c[1]), c[2])
    if k == "starts":
        return "%s.startswith(%s)" % (_f(c[1]), _q(c[2]))
    if k == "contains":
        return "%s in %s" % (_q(c[2]), _f(c[1]))
    if k == "len":
        return "len(%s) %s %d" % (_f(c[1]), c[2], c[3])
    if k == "hastag":
        return '%s in r["tags"]' % _q(c[1])
    if k == "ntags":
        return 'len(r["tags"]) %s %d' % (c[1], c[2])
    if k == "vip":
        return 'r["vip"]' if c[1] else 'not r["vip"]'
    return 'r["region"] in (%s,)' % ", ".join(_q(x) for x in c[1])


def _act_src(a):
    k = a[0]
    f = _f(a[1]) if len(a) > 1 and isinstance(a[1], str) else None
    if k == "add":
        return ["%s += %d" % (f, a[2])]
    if k == "sub":
        return ["%s -= %d" % (f, a[2])]
    if k == "mul":
        return ["%s *= %d" % (f, a[2])]
    if k == "fdiv":
        return ["%s //= %d" % (f, a[2])]
    if k == "mod":
        return ["%s %%= %d" % (f, a[2])]
    if k == "clamp":
        return ["%s = min(max(%s, %d), %d)" % (f, f, a[2], a[3])]
    if k == "setn":
        return ["%s = %d" % (f, a[2])]
    if k == "swap":
        g = _f(a[2])
        return ["%s, %s = %s, %s" % (f, g, g, f)]
    if k == "addf":
        return ["%s += %s" % (f, _f(a[2]))]
    if k == "addlen":
        return ["%s += len(%s)" % (f, _f(a[2]))]
    if k == "addntags":
        return ['%s += len(r["tags"])' % f]
    if k == "upper":
        return ["%s = %s.upper()" % (f, f)]
    if k == "lower":
        return ["%s = %s.lower()" % (f, f)]
    if k == "strip":
        return ['%s = %s.strip(" ")' % (f, f)]
    if k == "append":
        return ["%s = %s + %s" % (f, f, _q(a[2]))]
    if k == "prefix":
        return ["%s = %s + %s" % (f, _q(a[2]), f)]
    if k == "replace":
        return ["%s = %s.replace(%s, %s)" % (f, f, _q(a[2]), _q(a[3]))]
    if k == "nospace":
        return ['%s = %s.replace(" ", "")' % (f, f)]
    if k == "trunc":
        return ["%s = %s[:%d]" % (f, f, a[2])]
    if k == "rev":
        return ["%s = %s[::-1]" % (f, f)]
    if k == "lpad":
        return ["%s = %s.rjust(%d, %s)" % (f, f, a[3], _q(a[2]))]
    if k == "collapse":
        return ['%s = re.sub(" {2,}", " ", %s)' % (f, f)]
    if k == "addtag":
        return ['if %s not in r["tags"]:' % _q(a[1]), '    r["tags"].append(%s)' % _q(a[1])]
    if k == "rmtag":
        return ['r["tags"] = [t for t in r["tags"] if t != %s]' % _q(a[1])]
    if k == "sorttags":
        return ['r["tags"].sort()']
    if k == "revtags":
        return ['r["tags"].reverse()']
    if k == "keeptags":
        return ['del r["tags"][%d:]' % a[1]]
    if k == "deduptags":
        return ['r["tags"] = list(dict.fromkeys(r["tags"]))']
    if k == "setvip":
        return ['r["vip"] = %s' % ("True" if a[1] else "False")]
    if k == "togglevip":
        return ['r["vip"] = not r["vip"]']
    if k == "setregion":
        return ['r["region"] = %s' % _q(a[1])]
    if k == "skip":
        return ["skip = %d" % a[1]]
    if k == "stop":
        return ["return r"]
    raise ValueError("unknown action %r" % (k,))


def emit(rules):
    """Python source of transform(rec) for the rule list."""
    has_skip = any(rule[1][0] == "skip" for rule in rules)
    out = ["import re", "", "", "def transform(rec):", "    r = dict(rec)", '    r["tags"] = list(rec["tags"])']
    if has_skip:
        out.append("    skip = 0")
    for n, (cond, act) in enumerate(rules, 1):
        out.append("    # Rule %d" % n)
        body = _act_src(act)
        if has_skip:
            out += ["    if skip:", "        skip -= 1"]
            out.append("    else:" if cond is None else "    elif %s:" % _cond_src(cond))
            out += ["        " + b for b in body]
        elif cond is None:
            out += ["    " + b for b in body]
        else:
            out.append("    if %s:" % _cond_src(cond))
            out += ["        " + b for b in body]
    out.append("    return r")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- rule generation
def _counts(vals):
    d = {}
    for v in vals:
        d[v] = d.get(v, 0) + 1
    return d


def _pick_threshold(r, vals, op):
    """A threshold N for `value op N` such that both values next to the boundary occur, so N-1 and N+1 both matter."""
    cnt = _counts(vals)
    if len(cnt) < 2:
        return None
    if op in (">=", "<"):
        cands = [v for v in cnt if v - 1 in cnt]
    elif op in (">", "<="):
        cands = [v for v in cnt if v + 1 in cnt]
    else:
        cands = [v for v in cnt if cnt[v] < len(vals)]
    if not cands:
        return None
    srt = sorted(vals)
    lo, hi = srt[len(srt) // 10], srt[(9 * len(srt)) // 10]
    mid = sorted(v for v in cands if lo <= v <= hi)
    return r.choice(mid if mid else sorted(cands))


def _substr(r, vals, maxlen):
    for _ in range(20):
        v = r.choice(vals)
        if not v:
            continue
        a = r.below(len(v))
        sub = v[a:a + r.between(1, maxlen)]
        if sub and " " not in sub:
            return sub
    return None


def _atom(r, sts):
    kinds = ["cmp"] * 5 + ["between"] * 2 + ["len"] * 2 + ["ntags"] * 2 + ["parity", "divisible", "starts",
                                                                            "contains", "hastag", "vip", "regionin"]
    for _ in range(30):
        k = r.choice(kinds)
        if k == "cmp":
            f, op = r.choice(NUMS), r.choice(_OPS)
            n = _pick_threshold(r, [s[f] for s in sts], op)
            if n is not None:
                return ["cmp", f, op, n]
        elif k == "between":
            f = r.choice(NUMS)
            vals = [s[f] for s in sts]
            a = _pick_threshold(r, vals, ">=")
            b = _pick_threshold(r, vals, "<=")
            if a is not None and b is not None and b >= a + 1:
                return ["between", f, a, b]
        elif k == "len":
            f, op = r.choice(STRS), r.choice(_OPS)
            n = _pick_threshold(r, [len(s[f]) for s in sts], op)
            if n is not None:
                return ["len", f, op, n]
        elif k == "ntags":
            op = r.choice(_OPS)
            n = _pick_threshold(r, [len(s["tags"]) for s in sts], op)
            if n is not None:
                return ["ntags", op, n]
        elif k == "parity":
            return ["parity", r.choice(NUMS), r.below(2)]
        elif k == "divisible":
            return ["divisible", r.choice(NUMS), r.between(3, 6)]
        elif k == "starts":
            f = r.choice(STRS)
            v = r.choice(sts)[f]
            pre = v[:r.between(1, 3)]
            if pre and " " not in pre:
                return ["starts", f, pre]
        elif k == "contains":
            f = r.choice(STRS)
            sub = _substr(r, [s[f] for s in sts], 3)
            if sub:
                return ["contains", f, sub]
        elif k == "hastag":
            tg = r.choice(sts)["tags"]
            return ["hastag", r.choice(tg) if tg else r.choice(TAGS)]
        elif k == "vip":
            return ["vip", r.chance(1, 2)]
        else:
            pick = r.sample(REGIONS, r.between(1, 3))
            return ["regionin", [x for x in REGIONS if x in pick]]
    return ["parity", r.choice(NUMS), r.below(2)]


def _make_cond(r, sts, compound):
    if compound and r.chance(1, 4):
        k = r.choice(["and", "or", "not"])
        if k == "not":
            return ["not", _atom(r, sts)]
        a = _atom(r, sts)
        b = _atom(r, sts)
        return [k, a, b]
    return _atom(r, sts)


_ACTS = (["add"] * 4 + ["sub"] * 3 + ["mul", "mul", "fdiv", "fdiv", "mod", "clamp", "setn", "swap", "addf", "addlen",
                                       "addntags"] +
         ["upper", "lower", "strip", "append", "append", "prefix", "prefix", "replace", "replace", "nospace", "trunc",
          "rev", "lpad", "collapse", "swapstr"] +
         ["addtag", "addtag", "rmtag", "rmtag", "sorttags", "revtags", "keeptags", "deduptags"] +
         ["setvip", "togglevip", "setregion"])


def _short(r):
    return "".join(r.choice(_ADD_CH) for _ in range(r.between(1, 3)))


def _make_action(r, sts):
    k = r.choice(_ACTS)
    f, g = r.sample(NUMS, 2)
    sf = r.choice(STRS)
    one = r.choice(sts)
    if k in ("add", "sub"):
        return [k, f, r.between(1, 25)]
    if k == "mul":
        return [k, f, r.choice([2, 3])]
    if k == "fdiv":
        return [k, f, r.between(2, 5)]
    if k == "mod":
        return [k, f, r.between(3, 15)]
    if k == "clamp":
        lo, hi = sorted([r.choice(sts)[f], r.choice(sts)[f]])
        if hi - lo < 2:
            hi = lo + r.between(2, 10)
        return [k, f, lo, hi]
    if k == "setn":
        return [k, f, one[f] + r.between(-5, 5)]
    if k in ("swap", "addf"):
        return [k, f, g]
    if k == "addlen":
        return [k, f, sf]
    if k == "addntags":
        return [k, f]
    if k == "swapstr":
        a, b = r.sample(STRS, 2)
        return ["swap", a, b]
    if k in ("upper", "lower", "strip", "nospace", "rev", "collapse"):
        return [k, sf]
    if k in ("append", "prefix"):
        return [k, sf, _short(r)]
    if k == "replace":
        old = _substr(r, [s[sf] for s in sts], 2) or r.choice(_ADD_CH)
        return [k, sf, old, "" if r.chance(1, 3) else _short(r)[:2]]
    if k == "trunc":
        return [k, sf, max(1, len(one[sf]) - r.between(1, 3))]
    if k == "lpad":
        return [k, sf, r.choice(["0", "x", "-"]), len(one[sf]) + r.between(1, 3)]
    if k in ("addtag", "rmtag"):
        return [k, r.choice(TAGS + TAGS_EXTRA if k == "addtag" else TAGS)]
    if k == "keeptags":
        return [k, r.between(1, 3)]
    if k in ("sorttags", "revtags", "deduptags", "togglevip"):
        return [k]
    if k == "setvip":
        return [k, r.chance(1, 2)]
    return ["setregion", r.choice(REGIONS)]


def _make_rule(r, sts, kn, i, k_total):
    if not sts:
        sts = [_record(r)]
    if kn["control"] and i < k_total - 1 and r.chance(1, 10):
        act = ["stop"] if r.chance(1, 3) else ["skip", r.between(1, min(3, k_total - 1 - i))]
        return [_make_cond(r, sts, kn["compound"]), act]
    act = _make_action(r, sts)
    cond = None if r.chance(1, 4) else _make_cond(r, sts, kn["compound"])
    return [cond, act]


def _thresholds(c, path=()):
    """[(path to atom, parameter index)] of every numeric threshold in condition c."""
    if c is None:
        return []
    k = c[0]
    if k in ("and", "or"):
        return _thresholds(c[1], path + (1,)) + _thresholds(c[2], path + (2,))
    if k == "not":
        return _thresholds(c[1], path + (1,))
    if k in ("cmp", "len"):
        return [(list(path), 3)]
    if k == "between":
        return [(list(path), 2), (list(path), 3)]
    if k == "ntags":
        return [(list(path), 2)]
    return []


def _mut_cond(c, path, idx, delta):
    c = json.loads(json.dumps(c))
    node = c
    for p in path:
        node = node[p]
    node[idx] += delta
    return c


def _forward_fill(rules, bad, pool, r, kn):
    """Regenerate the rules at positions in `bad` from the values the pool holds there; returns the final states."""
    n = len(rules)
    states = [_copy(x) for x in pool]
    skip = [0] * len(pool)
    stopped = [False] * len(pool)
    for i in range(n):
        reached = [t for t in range(len(pool)) if not stopped[t] and skip[t] == 0]
        if i in bad:
            rules[i] = _make_rule(r, [states[t] for t in reached], kn, i, n)
        _advance(rules[i], states, skip, stopped, reached)
    return states


def _advance(rule, states, skip, stopped, reached, cvals=None):
    cond, act = rule
    rs = set(reached)
    for t in range(len(states)):
        if stopped[t]:
            continue
        if t not in rs:
            skip[t] -= 1
            continue
        v = cvals[t] if cvals is not None else (cond is None or _cond(cond, states[t]))
        if v:
            code = _act(act, states[t])
            if code < 0:
                stopped[t] = True
            else:
                skip[t] = code


_SIM_CAP = 150


def _coverage(rules, pool, finals):
    """Rules lacking a witness for some coverage requirement, and the witnesses chosen (pool indices, in order)."""
    n, P = len(rules), len(pool)
    states = [_copy(x) for x in pool]
    skip = [0] * P
    stopped = [False] * P
    sel, flag = [], [False] * P
    bad = []

    def take(t):
        if not flag[t]:
            flag[t] = True
            sel.append(t)

    def ordered(cands):
        return [t for t in cands if flag[t]] + [t for t in cands if not flag[t]]

    def witness(cands, sim):
        tries = 0
        for t in ordered(cands):
            if tries >= _SIM_CAP:
                break
            tries += 1
            if sim(t) != finals[t]:
                take(t)
                return True
        return False

    for i in range(n):
        cond, act = rules[i]
        reached = [t for t in range(P) if not stopped[t] and skip[t] == 0]
        ok = True
        if cond is None:
            cvals = dict((t, True) for t in reached)
        else:
            cvals = dict((t, _cond(cond, states[t])) for t in reached)
            for want in (True, False):
                hit = [t for t in reached if cvals[t] == want]
                if not hit:
                    ok = False
                else:
                    take(ordered(hit)[0])
        # deleting the rule
        fired = []
        for t in reached:
            if cvals[t]:
                s2 = _copy(states[t])
                if _act(act, s2) != 0 or s2 != states[t]:
                    fired.append(t)
        if ok:
            ok = witness(fired, lambda t: _run_from(rules, i + 1, _copy(states[t]), 0))
        # every threshold one up and one down
        for path, idx in (_thresholds(cond) if ok else []):
            for delta in (-1, 1):
                c2 = _mut_cond(cond, path, idx, delta)
                flips = [t for t in reached if _cond(c2, states[t]) != cvals[t]]

                def sim(t, c2=c2):
                    s2 = _copy(states[t])
                    if _cond(c2, s2):
                        code = _act(act, s2)
                        if code < 0:
                            return s2
                        return _run_from(rules, i + 1, s2, code)
                    return _run_from(rules, i + 1, s2, 0)
                if not witness(flips, sim):
                    ok = False
                    break
            if not ok:
                break
        if not ok:
            bad.append(i)
        _advance(rules[i], states, skip, stopped, reached, cvals)
    return bad, sel


def _build(level, seed):
    if level >= _FAST_FROM:
        return _build_fast(level, seed)
    kn = knobs(level)
    k = kn["rules"]
    root = R("tier4", EPOCH, NAME, level, seed)
    for attempt in range(12):
        ra = root.child("try", attempt)
        rp = ra.child("pool")
        pool = [_record(rp) for _ in range(kn["pool"])]
        rules = [None] * k
        bad = list(range(k))
        rr = ra.child("rules")
        for rnd in range(80):
            finals = _forward_fill(rules, set(bad), pool, rr, kn)
            bad, sel = _coverage(rules, pool, finals)
            if not bad and not any(_thresholds(c) for c, _a in rules):
                bad = [rr.below(k)]
            if not bad:
                break
        if bad or len(sel) > 400:
            continue
        want = max(kn["tests"], len(sel))
        chosen = set(sel)
        for t in range(len(pool)):
            if len(chosen) >= want:
                break
            chosen.add(t)
        tests = [pool[t] for t in sorted(chosen)]
        expect = [run_rules(rules, x) for x in tests]
        wrongs = _wrongs(rules, tests, expect, ra.child("wrong"))
        if len(wrongs) < 2:
            continue
        return rules, tests, expect, wrongs, rnd + 1, attempt
    raise RuntimeError("spec: no fully covered rule list for level %s seed %s" % (level, seed))


# ---------------------------------------------------------------- one-pass generation (levels >= _FAST_FROM)
# The repair loop above re-simulates every pool record through every rule in every round and regenerates rules in
# bulk, which stops converging somewhere above 200 rules. From level _FAST_FROM on, rules are generated once, left to
# right: the prefix state of every pool record is kept, and every coverage claim of an accepted rule ("deleting rule i
# changes an output", "threshold +-1 changes an output") carries a few witness records whose mutated state runs
# alongside the real one. A candidate rule is accepted only if it is coverable where it stands AND it does not erase
# the last live witness of any earlier claim; otherwise it is redrawn from the same values. Levels below _FAST_FROM
# keep the original generator byte for byte.


def _vnext(rule, vs, vk, vst):
    """One rule applied to a (record, skip, stopped) triple; returns the new triple (a changed record is a copy)."""
    if vst:
        return vs, 0, True
    if vk:
        return vs, vk - 1, False
    cond, act = rule
    if cond is not None and not _cond(cond, vs):
        return vs, 0, False
    s2 = _copy(vs)
    code = _act(act, s2)
    if code < 0:
        return s2, 0, True
    return s2, code, False


def _fast_try(rule, ctx, last):
    """Evaluate a candidate rule at the current position; None if it is rejected, else what to commit."""
    states, skip, stopped, reached, claims, flag = ctx
    cond, act = rule
    cvals = None
    if cond is not None:
        cvals = {}
        nt = 0
        for t in reached:
            v = _cond(cond, states[t])
            cvals[t] = v
            if v:
                nt += 1
        if nt == 0 or nt == len(reached):
            return None
        if act[0] == "stop" and nt > max(1, len(reached) // _FAST_STOP):
            return None
    nxt = {}
    for t in reached:
        if cvals is None or cvals[t]:
            s2 = _copy(states[t])
            code = _act(act, s2)
            nxt[t] = (s2, 0, True) if code < 0 else (s2, code, False)

    def main(t):
        if t in nxt:
            return nxt[t]
        if stopped[t]:
            return states[t], 0, True
        if skip[t]:
            return states[t], skip[t] - 1, False
        return states[t], 0, False

    def pick(cands):
        out = [c for c in cands if flag[c[0]]][:_FAST_WIT]
        if len(out) < _FAST_WIT:
            out += [c for c in cands if not flag[c[0]]][:_FAST_WIT - len(out)]
        return [[t, _copy(vs), vk, vst] for t, vs, vk, vst in out]

    new = []
    # deleting the rule
    cands = []
    for t in reached:
        if t in nxt:
            m = nxt[t]
            if m[1] or m[2] or m[0] != states[t]:
                cands.append((t, states[t], 0, False))
    if last:
        cands = [c for c in cands if c[1] != nxt[c[0]][0]]
    if not cands:
        return None
    new.append(pick(cands))
    # every threshold one up and one down
    for path, idx in _thresholds(cond):
        for delta in (-1, 1):
            c2 = _mut_cond(cond, path, idx, delta)
            cands = []
            for t in reached:
                v2 = _cond(c2, states[t])
                if v2 == cvals[t]:
                    continue
                var = _vnext([None, act], states[t], 0, False) if v2 else (states[t], 0, False)
                m = main(t)
                if var[0] != m[0] or (not last and (var[1] != m[1] or var[2] != m[2])):
                    cands.append((t,) + var)
            if not cands:
                return None
            new.append(pick(cands))
    # earlier claims must keep a live witness
    upd = []
    for wits in claims:
        keep, done = [], None
        for t, vs, vk, vst in wits:
            v = _vnext(rule, vs, vk, vst)
            m = main(t)
            if v[0] == m[0] and (last or (v[1] == m[1] and v[2] == m[2])):
                continue
            if v[2] and m[2]:
                done = t
                break
            keep.append([t, v[0], v[1], v[2]])
        if done is None and not keep:
            return None
        upd.append((done, keep))
    tw = []
    if cvals is not None:
        for want in (True, False):
            hit = [t for t in reached if cvals[t] == want]
            tw.append([t for t in hit if flag[t]][:_FAST_WIT] + [t for t in hit if not flag[t]][:_FAST_WIT])
    return nxt, new, upd, tw


def _fast_grow(kn, ra):
    """(rules, list of witness-candidate lists, one per coverage requirement) or None."""
    k = kn["rules"]
    rp = ra.child("pool")
    pool = [_record(rp) for _ in range(kn["pool"])]
    rr = ra.child("rules")
    P = len(pool)
    states = [_copy(x) for x in pool]
    skip = [0] * P
    stopped = [False] * P
    flag = [False] * P
    alive = list(range(P))
    claims, settled, needs, rules = [], [], [], []
    for i in range(k):
        reached = [t for t in alive if skip[t] == 0]
        sts = [states[t] for t in reached]
        res = None
        for _try in range(_FAST_TRIES):
            rule = _make_rule(rr, sts, kn, i, k)
            res = _fast_try(rule, (states, skip, stopped, reached, claims, flag), i == k - 1)
            if res is not None:
                break
        if res is None:
            return None
        nxt, new, upd, tw = res
        rules.append(rule)
        needs.extend(tw)
        claims2 = []
        for (done, keep) in upd:
            if done is not None:
                settled.append([done])
            else:
                claims2.append(keep)
        for wits in new:
            claims2.append(wits)
        claims = claims2
        for wits in claims:
            for w in wits:
                flag[w[0]] = True
        for ts in tw:
            for t in ts[:1]:
                flag[t] = True
        for t in alive:
            if t in nxt:
                states[t], skip[t], stopped[t] = nxt[t]
            elif skip[t]:
                skip[t] -= 1
        alive = [t for t in alive if not stopped[t]]
    for wits in claims:
        good = [w[0] for w in wits if w[1] != states[w[0]]]
        if not good:
            return None
        settled.append(good)
    return rules, pool, needs + settled


def _fast_select(pool, needs, want):
    """Hidden tests: one witness for every requirement (greedy, reusing chosen ones), filled up from the pool."""
    where = {}
    for j, ts in enumerate(needs):
        for t in ts:
            where.setdefault(t, []).append(j)
    left = dict((t, len(js)) for t, js in where.items())
    covered = [False] * len(needs)
    chosen = set()
    while left:
        best = max(sorted(left), key=lambda t: left[t])
        if left[best] == 0:
            break
        chosen.add(best)
        del left[best]
        for j in where[best]:
            if not covered[j]:
                covered[j] = True
                for t in needs[j]:
                    if t in left:
                        left[t] -= 1
    for t in range(len(pool)):
        if len(chosen) >= want:
            break
        chosen.add(t)
    return [pool[t] for t in sorted(chosen)]


def _build_fast(level, seed):
    kn = knobs(level)
    root = R("tier4", EPOCH, NAME, level, seed)
    for attempt in range(12):
        ra = root.child("fast", attempt)
        got = _fast_grow(kn, ra)
        if got is None:
            continue
        rules, pool, needs = got
        tests = _fast_select(pool, needs, kn["tests"])
        if len(tests) > kn["tests_max"]:
            continue
        expect = [run_rules(rules, x) for x in tests]
        wrongs = _wrongs(rules, tests, expect, ra.child("wrong"))
        if len(wrongs) < 2:
            continue
        return rules, tests, expect, wrongs, 1, attempt
    raise RuntimeError("spec: no fully covered rule list for level %s seed %s" % (level, seed))


def _apply_wrong(rules, w):
    rules = json.loads(json.dumps(rules))
    if w[0] == "drop":
        del rules[w[1]]
    elif w[0] == "thr":
        rules[w[1]][0] = _mut_cond(rules[w[1]][0], w[2], w[3], w[4])
    else:
        rules[w[1]], rules[w[1] + 1] = rules[w[1] + 1], rules[w[1]]
    return rules


def _differs(rules, tests, expect):
    return any(run_rules(rules, x) != e for x, e in zip(tests, expect))


def _wrongs(rules, tests, expect, r):
    out = []
    n = len(rules)
    for i in r.shuffle(list(range(n))):
        w = ["drop", i]
        if _differs(_apply_wrong(rules, w), tests, expect):
            out.append(["rule %d dropped" % (i + 1), w])
            break
    thr = [(i, p, ix) for i in range(n) for p, ix in _thresholds(rules[i][0])]
    for j in r.shuffle(list(range(len(thr)))):
        i, p, ix = thr[j]
        w = ["thr", i, p, ix, r.choice([-1, 1])]
        if _differs(_apply_wrong(rules, w), tests, expect):
            out.append(["threshold in rule %d off by one" % (i + 1), w])
            break
    tries = 0
    for i in r.shuffle(list(range(n - 1))):
        if tries >= 40:
            break
        tries += 1
        w = ["swap", i]
        if rules[i] != rules[i + 1] and _differs(_apply_wrong(rules, w), tests, expect):
            out.append(["rules %d and %d swapped" % (i + 1, i + 2), w])
            break
    return out


# ---------------------------------------------------------------- prompt
_EXAMPLE = '{"qty": 12, "price": 1999, "score": -4, "name": " Ada  LIN", "code": "kx-07", ' \
           '"tags": ["red", "new", "red"], "vip": False, "region": "north"}'

_PREAMBLE = """Write a Python 3 function `transform(rec)` that applies the numbered rules below, in order, to one record and returns the result. You cannot run code here. A grader runs your function on several hundred hidden records and compares every returned value exactly, so translate each rule with care.

The record is a dict with exactly these eight keys:
- `qty`, `price` (in cents) and `score`: int. `qty` and `price` start non-negative; `score` may be negative.
- `name` and `code`: str, only ASCII letters, digits, spaces and hyphens; may have leading, trailing or repeated spaces; may be empty.
- `tags`: list of str, lowercase words; may be empty; may hold the same word more than once.
- `vip`: bool.
- `region`: str, one of "north", "south", "east", "west", "central".
Example input: {EXAMPLE}

How the rules work:
- The rules are applied one after another in the order given. Each rule sees the values left by the rules before it.
- "Rule n: if C then A." does A when condition C is true for the current values and changes nothing when it is false. "Rule n: always A." does A.
- `transform` returns a dict with exactly the eight keys, each value of the same type as in the input: int stays int (never float, never bool), `vip` stays a bool, `tags` stays a list of str. It may change and return `rec` itself or build a new dict.
- Integers have no size limit; never round or cap a value unless a rule says so.
- In what follows F and G stand for the int fields (`qty`, `price`, `score`), S and T for the string fields (`name`, `code`); N, A, B, D, c, j, n are integers written in the rule; "x", "y" and "z" are strings written in the rule.

Conditions (all string comparisons are case-sensitive; a length counts characters, spaces included):
- `F is at least N`: F >= N. `F is at most N`: F <= N. `F is more than N`: F > N. `F is less than N`: F < N. `F is exactly N`: F == N.
- `F is between A and B (inclusive)`: A <= F and F <= B.
- `F is even` / `F is odd`: the remainder of F divided by 2 is 0 / is 1 (0 is even, -3 is odd).
- `F is divisible by D`: F divided by D leaves remainder 0 (0 and negative multiples of D count).
- `S starts with "x"`: the first characters of S are exactly "x". `S contains "x"`: "x" occurs in S as a contiguous piece.
- `the length of S is at least N` (and likewise with at most, more than, less than, exactly): compares the number of characters of S with N.
- `tags include "x"`: "x" is an element of tags.
- `the number of tags is at least N` (and likewise): compares the length of the list tags, repeats counted, with N.
- `vip is true` / `vip is false`.
- `region is one of ["x", "y"]`: region equals one of the listed strings.
- `(C1) and (C2)`, `(C1) or (C2)`, `not (C1)`: the usual logic; every part is judged on the same current values.

Actions:
- `add c to F`, `subtract c from F`, `multiply F by c`, `set F to c`.
- `add the value of G to F`: F becomes F + G (G is unchanged). `add the length of S to F`: F becomes F + the length of S. `add the number of tags to F`: F becomes F + the length of tags.
- `floor-divide F by c`: F becomes the largest integer that is at most F / c, so it rounds toward negative infinity (-7 floor-divided by 2 is -4).
- `replace F by F modulo c`: F becomes the remainder r of F divided by c with 0 <= r < c, also when F is negative (-7 modulo 3 is 2), as Python's % operator.
- `clamp F to the range A to B`: if F < A it becomes A; if F > B it becomes B; otherwise it is unchanged.
- `swap the values of F and G` (also used with the two string fields `name` and `code`): exchange the two values.
- `uppercase S` / `lowercase S`: every letter of S becomes upper case / lower case; other characters stay.
- `strip S`: remove all leading and all trailing spaces of S.
- `append "x" to S`: S becomes S followed by "x". `prefix S with "x"`: S becomes "x" followed by S.
- `in S, replace every "x" with "y"`: scan S from left to right and replace each occurrence of "x" by "y", without overlaps; inserted text is not scanned again (as Python's str.replace). `in S, delete every "x"`: the same with nothing as the replacement.
- `remove all spaces from S`.
- `collapse spaces in S`: every run of two or more consecutive spaces becomes a single space (a run at the start or end also becomes a single space; it is not removed).
- `truncate S to n characters`: keep only the first n characters of S (no change if S has n characters or fewer).
- `reverse S`: the characters of S in reverse order.
- `left-pad S with "z" to n characters`: put "z" in front of S, repeatedly, until S has n characters (no change if it already has n or more).
- `add the tag "x"`: append "x" to the end of tags, unless tags already include "x" (then no change).
- `remove the tag "x"`: remove every occurrence of "x" from tags (no change if there is none).
- `sort tags`: put tags in ascending alphabetical order (as Python's sorted on strings). `reverse tags`: reverse the order of the list.
- `keep the first c tags`: drop every element after the c-th (no change if there are c or fewer).
- `de-duplicate tags`: keep only the first occurrence of each tag, in their order.
- `set vip to true` / `set vip to false`. `toggle vip`: true becomes false and false becomes true.
- `set region to "x"`.
- `skip the next rule` / `skip the next j rules`: the next 1 / j rules of the list (counting from the rule right after this one) are not applied at all, whatever their conditions; a skipped rule that would skip or stop does nothing. If the list ends sooner, the remaining rules are skipped.
- `stop`: no later rule is applied; `transform` returns the record as it is at that moment.

The rules:
"""


def _render(rules):
    lines = [_PREAMBLE.replace("{EXAMPLE}", _EXAMPLE)]
    lines.extend(_rule_en(n, rule) for n, rule in enumerate(rules, 1))
    lines.append("")
    lines.append("Finish with one ```python code block that defines `transform(rec)` (standard library only; helper "
                 "functions are fine). The grader runs only the last ```python block in your reply.")
    return "\n".join(lines) + "\n"


def generate(level, seed):
    rules, tests, expect, wrongs, rounds, attempt = _build(level, seed)
    prompt = _render(rules)
    key = {"rules": rules, "tests": tests, "expect": expect, "wrong": wrongs}
    meta = dict(knobs(level), chars=len(prompt), hidden_tests=len(tests), rounds=rounds, attempt=attempt,
                control_rules=sum(1 for _c, a in rules if a[0] in ("skip", "stop")),
                compound_rules=sum(1 for c, _a in rules if c is not None and c[0] in ("and", "or", "not")),
                thresholds=sum(len(_thresholds(c)) for c, _a in rules))
    return {"prompt": prompt, "key": key, "meta": meta}


# ---------------------------------------------------------------- checking (child process)
def _enc(v, depth=0):
    """Exact, type-tagged form of a value (True is not 1, a tuple is not a list)."""
    t = type(v)
    if depth > 40:
        return ["x", "too deep"]
    if t is bool:
        return ["b", v]
    if t is int:
        return ["i", hex(v)]
    if t is str:
        return ["s", v]
    if t is list:
        return ["l", [_enc(x, depth + 1) for x in v]]
    if t is dict:
        items = [[_enc(a, depth + 1), _enc(b, depth + 1)] for a, b in v.items()]
        items.sort(key=lambda p: json.dumps(p[0]))
        return ["d", items]
    return ["x", t.__name__]


_ENC_SRC = '''
def _enc(v, depth=0):
    t = type(v)
    if depth > 40:
        return ["x", "too deep"]
    if t is bool:
        return ["b", v]
    if t is int:
        return ["i", hex(v)]
    if t is str:
        return ["s", v]
    if t is list:
        return ["l", [_enc(x, depth + 1) for x in v]]
    if t is dict:
        items = [[_enc(a, depth + 1), _enc(b, depth + 1)] for a, b in v.items()]
        items.sort(key=lambda p: json.dumps(p[0]))
        return ["d", items]
    return ["x", t.__name__]
'''

_HARNESS = '''
import io, json, sys
''' + _ENC_SRC + '''
def _main():
    real = sys.stdout
    data = json.loads(sys.stdin.read())
    sys.stdin = io.StringIO("")
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (3 << 30, 3 << 30))
    except Exception:
        pass
    res = {"status": "ok", "outs": []}
    ns = {"__name__": "answer"}
    sys.stdout = io.StringIO()
    try:
        exec(compile(data["code"], "answer.py", "exec"), ns)
    except SyntaxError as e:
        res = {"status": "syntax", "line": e.lineno or 0}
    except BaseException as e:
        res = {"status": "load", "err": type(e).__name__}
    fn = ns.get("transform")
    if res["status"] == "ok" and not callable(fn):
        res = {"status": "nofunc"}
    if res["status"] == "ok":
        for raw in data["tests"]:
            sys.stdout = io.StringIO()
            try:
                out = _enc(fn(json.loads(raw)))
            except BaseException as e:
                try:
                    out = ["E", type(e).__name__]
                except BaseException:
                    out = ["E", "?"]
            res["outs"].append(out)
    sys.stdout = real
    try:
        text = json.dumps(res)
    except BaseException:
        text = json.dumps({"status": "unencodable"})
    real.write("\\n" + MARK + text + "\\n")
    real.flush()

_main()
'''.replace("MARK", repr(_MARK))


def _run_child(code, tests, timeout=_TIMEOUT):
    """(status dict or None, reason). Runs `code` in a fresh isolated interpreter; never raises."""
    try:
        payload = json.dumps({"code": code, "tests": [json.dumps(x) for x in tests]})
        tmp = tempfile.mkdtemp(prefix="t4spec-")
        try:
            kw = {}
            if os.name == "posix":
                kw["start_new_session"] = True
            p = subprocess.Popen([sys.executable, "-I", "-c", _HARNESS], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=tmp, **kw)
            try:
                out, _err = p.communicate(payload.encode("utf-8"), timeout=timeout)
            except subprocess.TimeoutExpired:
                try:
                    if os.name == "posix":
                        os.killpg(p.pid, 9)
                    else:
                        p.kill()
                except Exception:
                    pass
                try:
                    p.communicate(timeout=5)
                except Exception:
                    pass
                return None, "timed out after %d s (the code ran too long or never finished)" % timeout
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        text = out.decode("utf-8", "replace")
        pos = text.rfind("\n" + _MARK)
        if pos < 0:
            return None, "the code ended the process before the tests finished"
        line = text[pos + 1 + len(_MARK):].split("\n", 1)[0]
        return json.loads(line), ""
    except Exception as e:
        return None, "could not run the code (%s)" % type(e).__name__


def check(key, answer):
    try:
        code = answer if isinstance(answer, str) else str(answer)
        if "transform" not in code:
            return False, "the python block defines no function named transform"
        res, why = _run_child(code, key["tests"])
        if res is None:
            return False, why
        st = res.get("status")
        if st == "syntax":
            return False, "syntax error in the python block (line %s)" % res.get("line")
        if st == "load":
            return False, "the python block raised %s when it was loaded" % res.get("err")
        if st == "nofunc":
            return False, "the python block defines no function named transform"
        if st != "ok":
            return False, "the results of transform could not be read"
        outs = res.get("outs")
        n = len(key["tests"])
        if not isinstance(outs, list) or len(outs) != n:
            return False, "transform did not return a result for every hidden test"
        bad, raised, first, errs = 0, 0, None, {}
        for i, (got, exp) in enumerate(zip(outs, key["expect"])):
            if got != _enc(exp):
                bad += 1
                if first is None:
                    first = i + 1
                if isinstance(got, list) and got and got[0] == "E":
                    raised += 1
                    nm = str(got[1])[:40]
                    errs[nm] = errs.get(nm, 0) + 1
        if not bad:
            return True, "ok: all %d hidden tests pass" % n
        msg = "%d of %d hidden tests give a wrong result (first: test %d)" % (bad, n, first)
        if raised:
            msg += "; transform raised an exception on %d of them (%s)" % (
                raised, ", ".join(sorted(errs)[:3]))
        return False, msg
    except Exception as e:  # never raise
        return False, "unreadable answer (%s)" % type(e).__name__


def reference(key):
    return emit(key["rules"])


def wrong(key):
    return [(lab, emit(_apply_wrong(key["rules"], w))) for lab, w in key["wrong"]]


# ---------------------------------------------------------------- selfcheck
def _compiled(src):
    ns = {}
    exec(compile(src, "<emitted>", "exec"), ns)
    return ns["transform"]


def _robustness(key):
    """check() on answers that loop, raise, print, lack transform, or return the wrong types."""
    fails = []
    good = reference(key)
    cases = [
        ("raises", "def transform(rec):\n    raise ValueError('x')\n", False),
        ("prints", good.replace("def transform(rec):\n", "def transform(rec):\n    print('ANSWER: 1')\n"), True),
        ("prints at load", "print('hello')\n" + good, True),
        ("no transform", "def transfrom(rec):\n    return rec\n", False),
        ("syntax error", "def transform(rec)\n    return rec\n", False),
        ("exits", "import sys\ndef transform(rec):\n    sys.exit(0)\n", False),
        ("kills process", "import os\ndef transform(rec):\n    os._exit(0)\n", False),
        ("vip as int", good.replace("    return r\n", "    r['vip'] = int(r['vip'])\n    return r\n"), False),
        ("tags as tuple", good.replace("    return r\n", "    r['tags'] = tuple(r['tags'])\n    return r\n"), False),
        ("extra key", good.replace("    return r\n", "    r['x'] = 1\n    return r\n"), False),
        ("not a string", None, False),
    ]
    for label, code, want in cases:
        try:
            ok, detail = check(key, code)
        except Exception as e:
            fails.append("check raised on %s answer (%s)" % (label, type(e).__name__))
            continue
        if ok != want:
            fails.append("robustness: %s answer %s (%s)" % (label, "accepted" if ok else "rejected", detail))
    res, why = _run_child("def transform(rec):\n    while True:\n        pass\n", key["tests"][:2], timeout=2)
    if res is not None or "timed out" not in why:
        fails.append("robustness: a looping answer was not stopped")
    return fails


def _verify_coverage(key, tag):
    """Independent re-check of every coverage claim: exec() of mutated emitted sources on the hidden tests."""
    fails = []
    rules, tests = key["rules"], key["tests"]
    exp = [_enc(e) for e in key["expect"]]
    trace = [set() for _ in rules]
    for x in tests:
        run_rules(rules, x, trace)

    def differs(mrules):
        fn = _compiled(emit(mrules))
        return any(_enc(fn(_copy(x))) != e for x, e in zip(tests, exp))
    for i, (cond, _act_) in enumerate(rules):
        if cond is not None and trace[i] != {True, False}:
            fails.append(tag + ": rule %d condition not both true and false on the hidden tests" % (i + 1))
        if not differs(_apply_wrong(rules, ["drop", i])):
            fails.append(tag + ": deleting rule %d changes no output" % (i + 1))
        for p, ix in _thresholds(cond):
            for d in (-1, 1):
                if not differs(_apply_wrong(rules, ["thr", i, p, ix, d])):
                    fails.append(tag + ": threshold of rule %d moved by %d changes no output" % (i + 1, d))
    return fails


def selfcheck(levels=(1, 2, 3, 4), seeds=(1, 2)):
    fails = []
    robust_done = False
    for level in levels:
        for seed in seeds:
            tag = "%s L%s s%s" % (NAME, level, seed)
            try:
                a = generate(level, seed)
                b = generate(level, seed)
            except Exception as e:
                fails.append(tag + ": generate failed (%s: %s)" % (type(e).__name__, e))
                continue
            if a != b:
                fails.append(tag + ": not deterministic")
            key = json.loads(json.dumps(a["key"]))
            if key != a["key"]:
                fails.append(tag + ": key changes in a JSON round trip")
            rules, tests, prompt = key["rules"], key["tests"], a["prompt"]
            kn = knobs(level)
            if len(rules) != kn["rules"]:
                fails.append(tag + ": wrong number of rules")
            if not 200 <= len(tests) <= kn.get("tests_max", 400):
                fails.append(tag + ": %d hidden tests (outside 200..%d)" % (len(tests), kn.get("tests_max", 400)))
            # two-way: interpreter against exec() of the emitted source
            fn = _compiled(reference(key))
            extra = R("tier4", EPOCH, NAME, level, seed).child("selfcheck-random")
            recs = list(tests) + [_record(extra) for _ in range(2000)]
            for j, x in enumerate(recs):
                if _enc(run_rules(rules, x)) != _enc(fn(_copy(x))):
                    fails.append(tag + ": interpreter and emitted source disagree on record %d" % j)
                    break
            if any(_enc(run_rules(rules, x)) != _enc(e) for x, e in zip(tests, key["expect"])):
                fails.append(tag + ": stored expectations differ from the interpreter")
            fails.extend(_verify_coverage(key, tag))
            ok, detail = check(key, reference(key))
            if not ok:
                fails.append(tag + ": reference rejected (%s)" % detail)
            ws = wrong(key)
            if len(ws) < 2:
                fails.append(tag + ": fewer than 2 wrong answers")
            for lab, ans in ws:
                if check(key, ans)[0]:
                    fails.append(tag + ": wrong answer accepted (%s)" % lab)
            if reference(key) in prompt:
                fails.append(tag + ": the answer occurs in the prompt")
            try:
                prompt.encode("ascii")
            except UnicodeEncodeError:
                fails.append(tag + ": prompt is not ASCII")
            if any(ln != ln.rstrip() for ln in prompt.split("\n")):
                fails.append(tag + ": trailing spaces in the prompt")
            for n, rule in enumerate(rules, 1):
                if _rule_en(n, rule) not in prompt:
                    fails.append(tag + ": rule %d missing from the prompt" % n)
                    break
            if not robust_done:
                robust_done = True
                fails.extend(tag + ": " + f for f in _robustness(key))
    return fails


if __name__ == "__main__":
    f = selfcheck()
    print("selfcheck %s: %s" % (NAME, "OK" if not f else "; ".join(f)))
    raise SystemExit(1 if f else 0)
