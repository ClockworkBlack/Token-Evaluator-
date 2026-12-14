"""Independent verifier (solver) for the tier4 SPEC2 family.

Written only from the exported SPEC2 prompt text and the SPEC verifier's
interface (verify_spec.py).  ``solve(prompt_text)`` works like this:

1. The fixed text (header, record description, "How the rules work",
   condition and action definitions, counter/original/expression section,
   tag loops, groups and repeats) must be exactly ``PREAMBLE`` below, the
   text whose definitions the emitted interpreter implements.
2. Every line after "The rules:" is one of three sentence forms:
   ``Rule n: if C then A.`` / ``Rule n: always A.`` /
   ``Rule n: For each tag, in order: if TC, TA.``,
   ``Rules a to b form a group: ...`` or
   ``Repeat rules a to b, in order, while C, at most r rounds.``.
   Each condition, action, TC and TA is matched (``re.fullmatch``) against
   a table holding one regular expression per form defined in the
   preamble; a piece must match exactly one form, and a rule must split
   into condition/action in exactly one way.  Composite conditions
   ``(C1) and (C2)``, ``(C1) or (C2)``, ``not (C1)`` are parsed
   recursively with a quote-aware parenthesis matcher.  ``the original X``
   becomes an "original" flag on the atom.
3. Group and repeat lines are checked against the stated structure (each
   stands right before rule a, a <= b <= last rule, groups/repeats do not
   overlap, a group lies wholly inside or wholly outside a repeat, no
   repeat inside a group or repeat) and turned into a program tree.
4. The reply holds one ```python block: a small interpreter (``RUNTIME``)
   plus the program tree as a data literal.

Anything that does not match a known form raises ``SpecParseError``
(nothing is skipped silently).  Constants that would make a definition
ill-defined (modulo by c <= 0, division by 0, clamp with A > B,
multi-character left-pad, non-single-character "letter", non-ASCII text)
also raise.

CLI: ``python3 verify_spec2.py DIR`` prints, per prompt file, the file
name, the length of the emitted code and the seconds taken.
"""
import os
import re
import sys
import time

INT_FIELDS = ("qty", "price", "score")
STR_FIELDS = ("name", "code")


class SpecParseError(ValueError):
    pass


# --- runtime emitted into the reply (Python 3.8, stdlib only) -------------
RUNTIME = r'''
import re as _re

def _val(st, e):
    r, o, ctr = st
    k = e[0]
    if k == "f":
        return (o if e[2] else r)[e[1]]
    if k == "len":
        return len((o if e[2] else r)[e[1]])
    if k == "ntags":
        return len((o if e[1] else r)["tags"])
    if k == "counter":
        return ctr[0]
    raise ValueError(e)

def _cmp(v, op, n):
    if op == "ge":
        return v >= n
    if op == "le":
        return v <= n
    if op == "gt":
        return v > n
    if op == "lt":
        return v < n
    if op == "eq":
        return v == n
    raise ValueError(op)

def _cond(st, c):
    k = c[0]
    if k == "always":
        return True
    if k == "cmp":
        return _cmp(_val(st, c[1]), c[2], c[3])
    if k == "between":
        v = _val(st, c[1])
        return c[2] <= v and v <= c[3]
    if k == "even":
        return _val(st, c[1]) % 2 == 0
    if k == "odd":
        return _val(st, c[1]) % 2 == 1
    if k == "div":
        return _val(st, c[1]) % c[2] == 0
    if k == "starts":
        return _val(st, c[1]).startswith(c[2])
    if k == "contains":
        return c[2] in _val(st, c[1])
    r, o, ctr = st
    if k == "tag":
        return c[2] in (o if c[1] else r)["tags"]
    if k == "vip":
        return (o if c[1] else r)["vip"] == c[2]
    if k == "region":
        return (o if c[1] else r)["region"] in c[2]
    if k == "and":
        a = _cond(st, c[1])
        b = _cond(st, c[2])
        return a and b
    if k == "or":
        a = _cond(st, c[1])
        b = _cond(st, c[2])
        return a or b
    if k == "not":
        return not _cond(st, c[1])
    raise ValueError(k)

def _act(st, a):
    rec, o, ctr = st
    k = a[0]
    if k == "add":
        rec[a[1]] = rec[a[1]] + a[2]
    elif k == "sub":
        rec[a[1]] = rec[a[1]] - a[2]
    elif k == "mul":
        rec[a[1]] = rec[a[1]] * a[2]
    elif k == "setint":
        rec[a[1]] = a[2]
    elif k == "addval":
        rec[a[1]] = rec[a[1]] + rec[a[2]]
    elif k == "addlen":
        rec[a[1]] = rec[a[1]] + len(rec[a[2]])
    elif k == "addntags":
        rec[a[1]] = rec[a[1]] + len(rec["tags"])
    elif k == "floordiv":
        rec[a[1]] = rec[a[1]] // a[2]
    elif k == "mod":
        rec[a[1]] = rec[a[1]] % a[2]
    elif k == "clamp":
        v = rec[a[1]]
        if v < a[2]:
            v = a[2]
        elif v > a[3]:
            v = a[3]
        rec[a[1]] = v
    elif k == "swap":
        rec[a[1]], rec[a[2]] = rec[a[2]], rec[a[1]]
    elif k == "upper":
        rec[a[1]] = rec[a[1]].upper()
    elif k == "lower":
        rec[a[1]] = rec[a[1]].lower()
    elif k == "strip":
        rec[a[1]] = rec[a[1]].strip(" ")
    elif k == "append":
        rec[a[1]] = rec[a[1]] + a[2]
    elif k == "prefix":
        rec[a[1]] = a[2] + rec[a[1]]
    elif k == "replace":
        rec[a[1]] = rec[a[1]].replace(a[2], a[3])
    elif k == "nospace":
        rec[a[1]] = rec[a[1]].replace(" ", "")
    elif k == "collapse":
        rec[a[1]] = _re.sub(" {2,}", " ", rec[a[1]])
    elif k == "truncate":
        rec[a[1]] = rec[a[1]][:a[2]]
    elif k == "revstr":
        rec[a[1]] = rec[a[1]][::-1]
    elif k == "lpad":
        s = rec[a[1]]
        while len(s) < a[3]:
            s = a[2] + s
        rec[a[1]] = s
    elif k == "addtag":
        if a[1] not in rec["tags"]:
            rec["tags"] = rec["tags"] + [a[1]]
    elif k == "rmtag":
        rec["tags"] = [t for t in rec["tags"] if t != a[1]]
    elif k == "sorttags":
        rec["tags"] = sorted(rec["tags"])
    elif k == "revtags":
        rec["tags"] = rec["tags"][::-1]
    elif k == "keeptags":
        rec["tags"] = rec["tags"][:a[1]]
    elif k == "deduptags":
        out = []
        for t in rec["tags"]:
            if t not in out:
                out.append(t)
        rec["tags"] = out
    elif k == "setvip":
        rec["vip"] = a[1]
    elif k == "togglevip":
        rec["vip"] = not rec["vip"]
    elif k == "setregion":
        rec["region"] = a[1]
    elif k == "addcounter":
        ctr[0] = ctr[0] + a[1]
    elif k == "setcounter":
        rec[a[1]] = ctr[0]
    elif k == "expr":
        # F := G * a + H // b - c, all fields read before F changes
        rec[a[1]] = rec[a[2]] * a[3] + rec[a[4]] // a[5] - a[6]
    elif k == "codefrom":
        rec["code"] = rec["name"][:a[1]] + str(abs(rec["qty"]) % 10)
    else:
        raise ValueError(k)

def _tcond(t, c):
    k = c[0]
    if k == "tstarts":
        return t.startswith(c[1])
    if k == "tends":
        return t.endswith(c[1])
    if k == "tlenge":
        return len(t) >= c[1]
    if k == "tlenle":
        return len(t) <= c[1]
    if k == "tletter":
        return c[1] in t
    if k == "tin":
        return t in c[1]
    raise ValueError(k)

def _each(st, tc, ta):
    rec = st[0]
    new = []
    for t in list(rec["tags"]):
        if not _tcond(t, tc):
            new.append(t)
            continue
        k = ta[0]
        if k == "tupper":
            new.append(t.upper())
        elif k == "trepl":
            new.append(ta[1])
        elif k == "tremove":
            pass
        elif k == "tappend":
            new.append(t + ta[1])
        elif k == "tonce":
            if t not in new:
                new.append(t)
        else:
            raise ValueError(k)
    rec["tags"] = new

def _run(st, items):
    for it in items:
        k = it[0]
        if k == "rule":
            if _cond(st, it[1]):
                _act(st, it[2])
        elif k == "each":
            _each(st, it[1], it[2])
        elif k == "group":
            for cond, act in it[1]:
                if _cond(st, cond):
                    _act(st, act)
                    break
        elif k == "repeat":
            rounds = 0
            while rounds < it[2] and _cond(st, it[1]):
                _run(st, it[3])
                rounds += 1
        else:
            raise ValueError(k)

def transform(rec):
    keys = ("qty", "price", "score", "name", "code", "tags", "vip", "region")
    r = {}
    o = {}
    for key in keys:
        v = rec[key]
        r[key] = list(v) if key == "tags" else v
        o[key] = list(v) if key == "tags" else v
    _run((r, o, [0]), PROGRAM)
    return r
'''


# --- parsing ---------------------------------------------------------------
Q = r'"([^"]*)"'
IF = r"(qty|price|score)"
SF = r"(name|code)"
NUM = r"(-?\d+)"
OPS = {"at least": "ge", "at most": "le", "more than": "gt",
       "less than": "lt", "exactly": "eq"}
OP = r"(at least|at most|more than|less than|exactly)"
ORIG = r"(the original )?"


def _err(msg, text):
    raise SpecParseError("%s: %r" % (msg, text))


def _str(s, text):
    for ch in s:
        if ord(ch) < 32 or ord(ch) > 126 or ch in "`\\":
            _err("non-ASCII, control, backtick or backslash character in a rule string", text)
    return s


def _close(text, start):
    """Index of the ')' matching the '(' at text[start]; quote-aware."""
    depth = 0
    inq = False
    for i in range(start, len(text)):
        ch = text[i]
        if ch == '"':
            inq = not inq
        elif inq:
            continue
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i
    return -1


def _o(g):
    return g is not None


def _qlist(body, t):
    if not re.fullmatch(r'"[^"]*"(, "[^"]*")*', body):
        _err("cannot parse list", t)
    return tuple(_str(s, t) for s in re.findall(Q, body))


def _div(m, t):
    d = int(m.group(3))
    if d == 0:
        _err("divisible by 0 is undefined", t)
    return ("div", ("f", m.group(2), _o(m.group(1))), d)


ATOMS = [
    (r"%s%s is %s %s" % (ORIG, IF, OP, NUM),
     lambda m, t: ("cmp", ("f", m.group(2), _o(m.group(1))), OPS[m.group(3)], int(m.group(4)))),
    (r"%s%s is between %s and %s \(inclusive\)" % (ORIG, IF, NUM, NUM),
     lambda m, t: ("between", ("f", m.group(2), _o(m.group(1))), int(m.group(3)), int(m.group(4)))),
    (r"%s%s is (even|odd)" % (ORIG, IF),
     lambda m, t: (m.group(3), ("f", m.group(2), _o(m.group(1))))),
    (r"%s%s is divisible by %s" % (ORIG, IF, NUM), _div),
    (r"%s%s starts with %s" % (ORIG, SF, Q),
     lambda m, t: ("starts", ("f", m.group(2), _o(m.group(1))), _str(m.group(3), t))),
    (r"%s%s contains %s" % (ORIG, SF, Q),
     lambda m, t: ("contains", ("f", m.group(2), _o(m.group(1))), _str(m.group(3), t))),
    (r"the length of %s%s is %s %s" % (ORIG, SF, OP, NUM),
     lambda m, t: ("cmp", ("len", m.group(2), _o(m.group(1))), OPS[m.group(3)], int(m.group(4)))),
    (r"%stags include %s" % (ORIG, Q),
     lambda m, t: ("tag", _o(m.group(1)), _str(m.group(2), t))),
    (r"the number of %stags is %s %s" % (ORIG, OP, NUM),
     lambda m, t: ("cmp", ("ntags", _o(m.group(1))), OPS[m.group(2)], int(m.group(3)))),
    (r"%svip is (true|false)" % ORIG,
     lambda m, t: ("vip", _o(m.group(1)), m.group(2) == "true")),
    (r"%sregion is one of \[(.*)\]" % ORIG,
     lambda m, t: ("region", _o(m.group(1)), _qlist(m.group(2), t))),
    (r"the counter is at least %s" % NUM,
     lambda m, t: ("cmp", ("counter",), "ge", int(m.group(1)))),
]


def parse_cond(text):
    if text.startswith("not ("):
        j = _close(text, 4)
        if j == len(text) - 1:
            return ("not", parse_cond(text[5:j]))
        _err("unbalanced 'not (...)'", text)
    if text.startswith("("):
        j = _close(text, 0)
        if j < 0:
            _err("unbalanced parenthesis", text)
        m = re.match(r" (and|or) \(", text[j + 1:])
        if not m:
            _err("expected ' and (' or ' or (' after the first part", text)
        k = j + 1 + m.end() - 1
        e = _close(text, k)
        if e != len(text) - 1:
            _err("unbalanced second part", text)
        return (m.group(1), parse_cond(text[1:j]), parse_cond(text[k + 1:e]))
    hits = []
    for pat, build in ATOMS:
        m = re.fullmatch(pat, text)
        if m:
            hits.append(build(m, text))
    if len(hits) != 1:
        _err("condition matches %d known forms" % len(hits), text)
    return hits[0]


def _nonneg(v, t, what):
    if v < 0:
        _err("negative %s is not defined by the preamble" % what, t)
    return v


def _modc(m, t):
    if m.group(1) != m.group(2):
        _err("'replace F by G modulo c' with F != G is not a defined form", t)
    c = int(m.group(3))
    if c <= 0:
        _err("modulo by c <= 0 contradicts '0 <= r < c'", t)
    return ("mod", m.group(1), c)


def _fdiv(m, t):
    c = int(m.group(2))
    if c == 0:
        _err("floor-divide by 0", t)
    return ("floordiv", m.group(1), c)


def _clamp(m, t):
    a, b = int(m.group(2)), int(m.group(3))
    if a > b:
        _err("clamp with A > B is ambiguous", t)
    return ("clamp", m.group(1), a, b)


def _swap(m, t):
    x, y = m.group(1), m.group(2)
    if x == y or not ((x in INT_FIELDS and y in INT_FIELDS) or
                      (x in STR_FIELDS and y in STR_FIELDS)):
        _err("swap of fields of different types or of a field with itself", t)
    return ("swap", x, y)


def _lpad(m, t):
    z = _str(m.group(2), t)
    if len(z) != 1:
        _err("left-pad with a string that is not one character", t)
    return ("lpad", m.group(1), z, _nonneg(int(m.group(3)), t, "length"))


def _repl(m, t):
    x = _str(m.group(2), t)
    if x == "":
        _err("replace of the empty string", t)
    return ("replace", m.group(1), x, _str(m.group(3), t))


def _dele(m, t):
    x = _str(m.group(2), t)
    if x == "":
        _err("delete of the empty string", t)
    return ("replace", m.group(1), x, "")


def _expr(m, t):
    b = int(m.group(5))
    if b == 0:
        _err("H // 0 is undefined", t)
    return ("expr", m.group(1), m.group(2), int(m.group(3)), m.group(4), b, int(m.group(6)))


ACTIONS = [
    (r"add %s to %s" % (NUM, IF), lambda m, t: ("add", m.group(2), int(m.group(1)))),
    (r"subtract %s from %s" % (NUM, IF), lambda m, t: ("sub", m.group(2), int(m.group(1)))),
    (r"multiply %s by %s" % (IF, NUM), lambda m, t: ("mul", m.group(1), int(m.group(2)))),
    (r"set %s to %s" % (IF, NUM), lambda m, t: ("setint", m.group(1), int(m.group(2)))),
    (r"add the value of %s to %s" % (IF, IF), lambda m, t: ("addval", m.group(2), m.group(1))),
    (r"add the length of %s to %s" % (SF, IF), lambda m, t: ("addlen", m.group(2), m.group(1))),
    (r"add the number of tags to %s" % IF, lambda m, t: ("addntags", m.group(1))),
    (r"floor-divide %s by %s" % (IF, NUM), _fdiv),
    (r"replace %s by %s modulo %s" % (IF, IF, NUM), _modc),
    (r"clamp %s to the range %s to %s" % (IF, NUM, NUM), _clamp),
    (r"swap the values of (qty|price|score|name|code) and (qty|price|score|name|code)", _swap),
    (r"uppercase %s" % SF, lambda m, t: ("upper", m.group(1))),
    (r"lowercase %s" % SF, lambda m, t: ("lower", m.group(1))),
    (r"strip %s" % SF, lambda m, t: ("strip", m.group(1))),
    (r"append %s to %s" % (Q, SF), lambda m, t: ("append", m.group(2), _str(m.group(1), t))),
    (r"prefix %s with %s" % (SF, Q), lambda m, t: ("prefix", m.group(1), _str(m.group(2), t))),
    (r"in %s, replace every %s with %s" % (SF, Q, Q), _repl),
    (r"in %s, delete every %s" % (SF, Q), _dele),
    (r"remove all spaces from %s" % SF, lambda m, t: ("nospace", m.group(1))),
    (r"collapse spaces in %s" % SF, lambda m, t: ("collapse", m.group(1))),
    (r"truncate %s to (\d+) characters" % SF,
     lambda m, t: ("truncate", m.group(1), int(m.group(2)))),
    (r"reverse %s" % SF, lambda m, t: ("revstr", m.group(1))),
    (r"left-pad %s with %s to (\d+) characters" % (SF, Q), _lpad),
    (r"add the tag %s" % Q, lambda m, t: ("addtag", _str(m.group(1), t))),
    (r"remove the tag %s" % Q, lambda m, t: ("rmtag", _str(m.group(1), t))),
    (r"sort tags", lambda m, t: ("sorttags",)),
    (r"reverse tags", lambda m, t: ("revtags",)),
    (r"keep the first (\d+) tags", lambda m, t: ("keeptags", int(m.group(1)))),
    (r"de-duplicate tags", lambda m, t: ("deduptags",)),
    (r"set vip to (true|false)", lambda m, t: ("setvip", m.group(1) == "true")),
    (r"toggle vip", lambda m, t: ("togglevip",)),
    (r"set region to %s" % Q, lambda m, t: ("setregion", _str(m.group(1), t))),
    # counter, expressions (section "The counter, original values and expressions")
    (r"add %s to the counter" % NUM, lambda m, t: ("addcounter", int(m.group(1)))),
    (r"set %s to the counter" % IF, lambda m, t: ("setcounter", m.group(1))),
    (r"set %s to %s \* %s \+ %s // %s - %s" % (IF, IF, NUM, IF, NUM, NUM), _expr),
    (r"set code to the first (\d+) characters of name followed by the last digit of qty",
     lambda m, t: ("codefrom", int(m.group(1)))),
]


def parse_action(text):
    hits = []
    for pat, build in ACTIONS:
        m = re.fullmatch(pat, text)
        if m:
            hits.append(build(m, text))
    if len(hits) != 1:
        _err("action matches %d known forms" % len(hits), text)
    return hits[0]


def _letter(m, t):
    x = _str(m.group(1), t)
    if len(x) != 1:
        _err("'contains the letter' with a string that is not one character", t)
    return ("tletter", x)


TCONDS = [
    (r"the tag starts with %s" % Q, lambda m, t: ("tstarts", _str(m.group(1), t))),
    (r"the tag ends with %s" % Q, lambda m, t: ("tends", _str(m.group(1), t))),
    (r"the tag has at least (\d+) characters", lambda m, t: ("tlenge", int(m.group(1)))),
    (r"the tag has at most (\d+) characters", lambda m, t: ("tlenle", int(m.group(1)))),
    (r"the tag contains the letter %s" % Q, _letter),
    (r"the tag is one of \[(.*)\]", lambda m, t: ("tin", _qlist(m.group(1), t))),
]

TACTS = [
    (r"uppercase it", lambda m, t: ("tupper",)),
    (r"replace it by %s" % Q, lambda m, t: ("trepl", _str(m.group(1), t))),
    (r"remove it", lambda m, t: ("tremove",)),
    (r"append %s to it" % Q, lambda m, t: ("tappend", _str(m.group(1), t))),
    (r"keep it once", lambda m, t: ("tonce",)),
]


def _match1(table, text, what):
    hits = []
    for pat, build in table:
        m = re.fullmatch(pat, text)
        if m:
            hits.append(build(m, text))
    if len(hits) != 1:
        _err("%s matches %d known forms" % (what, len(hits)), text)
    return hits[0]


def _try(fn, text):
    try:
        return fn(text)
    except SpecParseError:
        return None


EACH = "For each tag, in order: if "


def parse_rule_body(body):
    """body is the text after 'Rule n: ' without the final period.

    Returns ("rule", cond, act) or ("each", tc, ta)."""
    if body.startswith(EACH):
        rest = body[len(EACH):]
        found = []
        for m in re.finditer(", ", rest):
            c = _try(lambda s: _match1(TCONDS, s, "tag condition"), rest[:m.start()])
            a = _try(lambda s: _match1(TACTS, s, "tag action"), rest[m.end():])
            if c is not None and a is not None:
                found.append(("each", c, a))
        if len(found) != 1:
            _err("tag loop splits into TC/TA in %d ways" % len(found), body)
        return found[0]
    if body.startswith("always "):
        return ("rule", ("always",), parse_action(body[len("always "):]))
    if not body.startswith("if "):
        _err("rule is neither 'if C then A', 'always A' nor a tag loop", body)
    rest = body[3:]
    found = []
    for m in re.finditer(" then ", rest):
        c = _try(parse_cond, rest[:m.start()])
        a = _try(parse_action, rest[m.end():])
        if c is not None and a is not None:
            found.append(("rule", c, a))
    if len(found) != 1:
        if not found and rest.count(" then ") == 1:
            c, a = rest.split(" then ")
            parse_cond(c)
            parse_action(a)
        _err("rule splits into condition/action in %d ways" % len(found), body)
    return found[0]


TAIL = ("Finish with one ```python code block that defines `transform(rec)` "
        "(standard library only; helper functions are fine). The grader runs "
        "only the last ```python block in your reply.")
GROUP_RE = (r"Rules (\d+) to (\d+) form a group: only the first rule of the group "
            r"whose condition is true is applied\.")
REPEAT_RE = r"Repeat rules (\d+) to (\d+), in order, while (.*), at most (\d+) rounds\."


def parse_prompt(prompt_text):
    """Return (rules, groups, repeats): rules[i] is rule i+1's tuple,
    groups is a list of (a, b), repeats a list of (a, b, cond, r)."""
    text = prompt_text.replace("\r\n", "\n")
    if not text.startswith(PREAMBLE):
        a = PREAMBLE.split("\n")
        b = text.split("\n")
        for i, line in enumerate(a):
            if i >= len(b) or b[i] != line:
                got = b[i] if i < len(b) else "<end of prompt>"
                raise SpecParseError(
                    "preamble line %d differs from the definitions this "
                    "verifier implements: expected %r, got %r" % (i + 1, line, got))
        raise SpecParseError("preamble mismatch")
    lines = text[len(PREAMBLE):].strip("\n").split("\n")
    while lines and lines[-1].strip() == "":
        lines.pop()
    if not lines or lines[-1] != TAIL:
        raise SpecParseError("unexpected final instruction line: %r"
                             % (lines[-1] if lines else ""))
    lines = lines[:-1]
    while lines and lines[-1] == "":
        lines.pop()
    rules, groups, repeats = [], [], []
    pending = []  # heading lines waiting for their rule a, in order
    for line in lines:
        m = re.fullmatch(GROUP_RE, line)
        if m:
            pending.append(("group", int(m.group(1)), int(m.group(2)), line))
            continue
        m = re.fullmatch(REPEAT_RE, line)
        if m:
            try:
                cond = parse_cond(m.group(3))
            except SpecParseError as e:
                raise SpecParseError("repeat line: %s" % e)
            r = int(m.group(4))
            pending.append(("repeat", int(m.group(1)), int(m.group(2)), line, cond, r))
            continue
        m = re.fullmatch(r"Rule (\d+): (.*)\.", line)
        if not m:
            _err("line is not a rule, group or repeat sentence", line)
        n = int(m.group(1))
        if n != len(rules) + 1:
            _err("rules are not numbered 1, 2, 3, ...", line)
        kinds = [p[0] for p in pending]
        if kinds not in ([], ["group"], ["repeat"], ["repeat", "group"]):
            _err("heading lines before this rule are %r (a repeat inside a group, "
                 "or two groups/repeats starting at one rule)" % kinds, line)
        for p in pending:
            if p[1] != n:
                _err("heading does not stand right before rule a", p[3])
            if p[2] < p[1]:
                _err("range with b < a", p[3])
            if p[0] == "group":
                groups.append((p[1], p[2]))
            else:
                repeats.append((p[1], p[2], p[4], p[5]))
        pending = []
        try:
            rules.append(parse_rule_body(m.group(2)))
        except SpecParseError as e:
            raise SpecParseError("Rule %s: %s" % (m.group(1), e))
    if pending:
        _err("heading after the last rule", pending[0][3])
    if not rules:
        raise SpecParseError("no rules found")
    n = len(rules)
    for a, b in groups + [(x[0], x[1]) for x in repeats]:
        if b > n:
            raise SpecParseError("range %d to %d ends after the last rule %d" % (a, b, n))
    # no overlaps among groups, among repeats; a group inside or outside a repeat
    def overlap(p, q):
        return not (p[1] < q[0] or q[1] < p[0])
    rr = [(x[0], x[1]) for x in repeats]
    for lst, what in ((groups, "groups"), (rr, "repeats")):
        for i in range(len(lst)):
            for j in range(i + 1, len(lst)):
                if overlap(lst[i], lst[j]):
                    raise SpecParseError("%s %r and %r overlap" % (what, lst[i], lst[j]))
    for g in groups:
        for r in rr:
            if overlap(g, r) and not (r[0] <= g[0] and g[1] <= r[1]):
                raise SpecParseError("group %r crosses repeat %r" % (g, r))
    for a, b in groups:
        for i in range(a, b + 1):
            if rules[i - 1][0] != "rule":
                raise SpecParseError(
                    "group %d to %d holds rule %d, a tag loop, which has no condition "
                    "for 'the first rule whose condition is true'" % (a, b, i))
    return rules, groups, repeats


def build_program(rules, groups, repeats):
    """Program tree: list of items, each with its rule numbers."""
    gstart = {a: b for a, b in groups}
    rstart = {x[0]: x for x in repeats}

    def seq(lo, hi):
        items = []
        i = lo
        while i <= hi:
            if i in gstart:
                b = gstart[i]
                items.append((("group", [(rules[k - 1][1], rules[k - 1][2])
                                         for k in range(i, b + 1)]), i, b))
                i = b + 1
            else:
                items.append((rules[i - 1], i, i))
                i += 1
        return items

    out = []
    i = 1
    n = len(rules)
    while i <= n:
        if i in rstart:
            a, b, cond, r = rstart[i]
            out.append((("repeat", cond, r, seq(a, b)), a, b))
            i = b + 1
        else:
            b = gstart.get(i, i)
            out.extend(seq(i, b))
            i = b + 1
    return out


def _emit_items(items, ind):
    out = []
    pad = " " * ind
    for item, a, b in items:
        label = "rule %d" % a if a == b else "rules %d-%d" % (a, b)
        if item[0] == "repeat":
            out.append("%s(\"repeat\", %r, %r, [  # %s" % (pad, item[1], item[2], label))
            out.extend(_emit_items(item[3], ind + 4))
            out.append("%s]),  # end %s" % (pad, label))
        elif item[0] == "group":
            out.append("%s(\"group\", [  # %s" % (pad, label))
            for k, (c, act) in enumerate(item[1], a):
                out.append("%s    (%r, %r),  # rule %d" % (pad, c, act, k))
            out.append("%s]),  # end %s" % (pad, label))
        else:
            out.append("%s%r,  # %s" % (pad, item, label))
    return out


def emit(program):
    out = ["```python", RUNTIME.strip("\n"), "", "PROGRAM = ["]
    out.extend(_emit_items(program, 4))
    out.append("]")
    out.append("```")
    return "\n".join(out)


def solve(prompt_text):
    rules, groups, repeats = parse_prompt(prompt_text)
    program = build_program(rules, groups, repeats)
    block = emit(program)
    compile(block[len("```python\n"):-len("\n```")], "<transform>", "exec")
    return ("Parsed %d rules, %d groups and %d repeats; the function below "
            "interprets them as a table.\n\n" % (len(rules), len(groups), len(repeats))
            + block + "\n")


def code_of(reply):
    """The python source inside the reply's last ```python block."""
    i = reply.rindex("```python\n")
    j = reply.index("\n```", i + 1)
    return reply[i + len("```python\n"):j]


def main(argv):
    if len(argv) != 2:
        print("usage: python3 verify_spec2.py DIR", file=sys.stderr)
        return 2
    d = argv[1]
    bad = 0
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".txt"):
            continue
        with open(os.path.join(d, fn)) as fh:
            text = fh.read()
        t0 = time.time()
        try:
            reply = solve(text)
            print("%s\t%d\t%.3f" % (fn, len(code_of(reply)), time.time() - t0))
        except SpecParseError as e:
            bad += 1
            print("%s\tERROR\t%.3f\t%s" % (fn, time.time() - t0, e))
    return 1 if bad else 0


# Fixed text of every SPEC2 prompt up to and including "The rules:" (from the
# exported prompts).  The interpreter above implements these definitions.
PREAMBLE = """You have no tools in this conversation and cannot run code: work everything out yourself, as carefully as the task needs.
A script grades the reply. It reads only the LAST line that starts with `ANSWER:` (for a coding task: the last ```python block instead). Everything else is ignored, and an answer in any other place or form counts as wrong.

# Task

Write a Python 3 function `transform(rec)` that applies the numbered rules below, in order, to one record and returns the result. You cannot run code here. A grader runs your function on several hundred hidden records and compares every returned value exactly, so translate each rule with care.

The record is a dict with exactly these eight keys:
- `qty`, `price` (in cents) and `score`: int. `qty` and `price` start non-negative; `score` may be negative.
- `name` and `code`: str, only ASCII letters, digits, spaces and hyphens; may have leading, trailing or repeated spaces; may be empty.
- `tags`: list of str, lowercase words; may be empty; may hold the same word more than once.
- `vip`: bool.
- `region`: str, one of "north", "south", "east", "west", "central".
Example input: {"qty": 12, "price": 1999, "score": -4, "name": " Ada  LIN", "code": "kx-07", "tags": ["red", "new", "red"], "vip": False, "region": "north"}

How the rules work:
- The rules are applied in the order given, one after another, except where a group or a repeat (below) says otherwise. Each rule sees the values left by the rules before it.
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


The counter, original values and expressions:
- The counter is one integer. It is 0 when `transform` is called, is kept across all rules and all repeat rounds of that one call, is not part of the record and is not returned. A new call starts again from 0.
- `add j to the counter`: the counter becomes the counter plus j. `set F to the counter`: F becomes the current value of the counter. `the counter is at least c` (a condition): the counter >= c.
- Inside a condition, `the original F` (likewise `the original S`, `the length of the original S`, `the original tags`, `the number of the original tags`, `the original vip`, `the original region`) means the value that field had when `transform` was called, before any rule ran. The rest of the condition is read as usual with that value.
- `set F to G * a + H // b - c` (F, G, H are int fields, G and H may be F itself; a, b, c are integers): first G * a is computed, then H // b (floor division as above, rounding toward negative infinity), the two are added and c is subtracted; every field is read BEFORE F changes; then F becomes the result.
- `set code to the first c characters of name followed by the last digit of qty`: code becomes the first c characters of name (spaces count as characters; all of name if it is shorter) followed by one decimal digit character, the last digit of qty, which is abs(qty) modulo 10.

Tag loops:
- `For each tag, in order: if TC, TA.` is a rule of its own. It builds a NEW list, empty at the start, from the list tags as it is when the rule starts, reading that list from its first tag to its last. For each tag t: if TC is true for t, TA is applied to t; otherwise t is appended to the new list unchanged. After the last tag the new list becomes tags.
- TC is one of: `the tag starts with "x"`, `the tag ends with "x"`, `the tag has at least n characters`, `the tag has at most n characters`, `the tag contains the letter "x"`, `the tag is one of ["x", "y"]` (case-sensitive; "contains the letter" means the character occurs in the tag).
- TA is one of: `uppercase it` (the upper-cased t is appended), `replace it by "w"` (the string "w" is appended instead of t), `remove it` (nothing is appended), `append "s" to it` (t followed by "s" is appended), `keep it once` (t is appended only if the new list does not yet contain an equal tag at that moment; otherwise nothing is appended).

Groups and repeats:
- A line `Rules a to b form a group: only the first rule of the group whose condition is true is applied.` stands once, right before rule a. The rules a to b are looked at in order; the first one whose condition is true for the current values (a rule written with "always" counts as true) is applied; no other rule of the group is applied. If no condition is true, nothing happens. Only the rule that is applied changes the values; later members are not applied even if their conditions are true.
- A line `Repeat rules a to b, in order, while C, at most r rounds.` stands once, right before rule a. Rules a to b are applied ONLY by the repeat, at the position of rule a (the rules after rule b come next), and not again afterwards. One round applies rules a to b in order. Before each round the condition C is checked on the current values and the current counter; if it is false the repeat ends (so it may run 0 rounds). The repeat also ends after r rounds even if C is still true. A group may stand inside the rules of a repeat, and then it is applied inside every round; a repeat never stands inside a group or inside another repeat.

The rules:

"""


if __name__ == "__main__":
    sys.exit(main(sys.argv))
