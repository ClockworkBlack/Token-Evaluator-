"""Independent verifier for the tier4 SPEC family.

Written only from prompt text (``ladder.py show`` / ``ladder.py tasks``).
``solve(prompt_text)`` checks that the fixed text (header, record
description, "How the rules work", condition and action definitions) is
exactly the text whose definitions this module implements, parses every
numbered rule into a data table, and returns a reply whose single
```python block holds a small interpreter plus that table.

Any sentence that does not match a known form raises ``SpecParseError``
(nothing is ever skipped silently).  Rule constants that would make a
preamble definition contradictory or ill-defined (modulo by c <= 0,
division by 0, clamp with A > B, multi-character left-pad, negative
lengths, non-ASCII text) also raise.
"""
import re

INT_FIELDS = ("qty", "price", "score")
STR_FIELDS = ("name", "code")


class SpecParseError(ValueError):
    pass


# --- runtime emitted into the reply (Python 3.8, stdlib only) -------------
RUNTIME = r'''
import re as _re

def _num(rec, e):
    if e[0] == "f":
        return rec[e[1]]
    if e[0] == "len":
        return len(rec[e[1]])
    if e[0] == "ntags":
        return len(rec["tags"])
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

def _cond(rec, c):
    k = c[0]
    if k == "always":
        return True
    if k == "cmp":
        return _cmp(_num(rec, c[1]), c[2], c[3])
    if k == "between":
        v = rec[c[1]]
        return c[2] <= v and v <= c[3]
    if k == "even":
        return rec[c[1]] % 2 == 0
    if k == "odd":
        return rec[c[1]] % 2 == 1
    if k == "div":
        return rec[c[1]] % c[2] == 0
    if k == "starts":
        return rec[c[1]].startswith(c[2])
    if k == "contains":
        return c[2] in rec[c[1]]
    if k == "tag":
        return c[1] in rec["tags"]
    if k == "vip":
        return rec["vip"] == c[1]
    if k == "region":
        return rec["region"] in c[1]
    if k == "and":
        a = _cond(rec, c[1])
        b = _cond(rec, c[2])
        return a and b
    if k == "or":
        a = _cond(rec, c[1])
        b = _cond(rec, c[2])
        return a or b
    if k == "not":
        return not _cond(rec, c[1])
    raise ValueError(k)

def _act(rec, a):
    """Apply action a; return ("skip", j), ("stop",) or None."""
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
    elif k == "skip":
        return ("skip", a[1])
    elif k == "stop":
        return ("stop",)
    else:
        raise ValueError(k)
    return None

def transform(rec):
    r = {
        "qty": rec["qty"], "price": rec["price"], "score": rec["score"],
        "name": rec["name"], "code": rec["code"], "tags": list(rec["tags"]),
        "vip": rec["vip"], "region": rec["region"],
    }
    i = 0
    n = len(RULES)
    while i < n:
        cond, act = RULES[i]
        i += 1
        if not _cond(r, cond):
            continue
        res = _act(r, act)
        if res is None:
            continue
        if res[0] == "stop":
            break
        i += res[1]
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


def _err(msg, text):
    raise SpecParseError("%s: %r" % (msg, text))


def _str(s, text):
    for ch in s:
        if ord(ch) < 32 or ord(ch) > 126:
            _err("non-ASCII or control character in a rule string", text)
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


ATOMS = [
    (r"%s is %s %s" % (IF, OP, NUM),
     lambda m, t: ("cmp", ("f", m.group(1)), OPS[m.group(2)], int(m.group(3)))),
    (r"%s is between %s and %s \(inclusive\)" % (IF, NUM, NUM),
     lambda m, t: ("between", m.group(1), int(m.group(2)), int(m.group(3)))),
    (r"%s is (even|odd)" % IF, lambda m, t: (m.group(2), m.group(1))),
    (r"%s is divisible by %s" % (IF, NUM), lambda m, t: _div(m, t)),
    (r"%s starts with %s" % (SF, Q),
     lambda m, t: ("starts", m.group(1), _str(m.group(2), t))),
    (r"%s contains %s" % (SF, Q),
     lambda m, t: ("contains", m.group(1), _str(m.group(2), t))),
    (r"the length of %s is %s %s" % (SF, OP, NUM),
     lambda m, t: ("cmp", ("len", m.group(1)), OPS[m.group(2)], int(m.group(3)))),
    (r"tags include %s" % Q, lambda m, t: ("tag", _str(m.group(1), t))),
    (r"the number of tags is %s %s" % (OP, NUM),
     lambda m, t: ("cmp", ("ntags",), OPS[m.group(1)], int(m.group(2)))),
    (r"vip is (true|false)", lambda m, t: ("vip", m.group(1) == "true")),
    (r"region is one of \[(.*)\]", lambda m, t: ("region", _qlist(m.group(1), t))),
]


def _div(m, t):
    d = int(m.group(2))
    if d == 0:
        _err("divisible by 0 is undefined", t)
    return ("div", m.group(1), d)


def _qlist(body, t):
    if not re.fullmatch(r'"[^"]*"(, "[^"]*")*', body):
        _err("cannot parse region list", t)
    return tuple(_str(s, t) for s in re.findall(Q, body))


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
    (r"skip the next rule", lambda m, t: ("skip", 1)),
    (r"skip the next (\d+) rules", lambda m, t: ("skip", int(m.group(1)))),
    (r"stop", lambda m, t: ("stop",)),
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


def _try(fn, text):
    try:
        return fn(text)
    except SpecParseError:
        return None


def parse_rule_body(body):
    """body is the text after 'Rule n: ' without the final period."""
    if body.startswith("always "):
        return (("always",), parse_action(body[len("always "):]))
    if not body.startswith("if "):
        _err("rule is neither 'if C then A' nor 'always A'", body)
    rest = body[3:]
    found = []
    for m in re.finditer(" then ", rest):
        c = _try(parse_cond, rest[:m.start()])
        a = _try(parse_action, rest[m.end():])
        if c is not None and a is not None:
            found.append((c, a))
    if len(found) != 1:
        # Re-raise the most informative error for a single split.
        if not found and rest.count(" then ") == 1:
            c, a = rest.split(" then ")
            parse_cond(c)
            parse_action(a)
        _err("rule splits into condition/action in %d ways" % len(found), body)
    return found[0]


TAIL = ("Finish with one ```python code block that defines `transform(rec)` "
        "(standard library only; helper functions are fine). The grader runs "
        "only the last ```python block in your reply.")


def parse_prompt(prompt_text):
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
    rules = []
    for line in lines:
        m = re.fullmatch(r"Rule (\d+): (.*)\.", line)
        if not m:
            _err("line is not a rule sentence", line)
        if int(m.group(1)) != len(rules) + 1:
            _err("rules are not numbered 1, 2, 3, ...", line)
        try:
            rules.append(parse_rule_body(m.group(2)))
        except SpecParseError as e:
            raise SpecParseError("Rule %s: %s" % (m.group(1), e))
    if not rules:
        raise SpecParseError("no rules found")
    return rules


def emit(rules):
    out = ["```python", RUNTIME.strip("\n"), "", "RULES = ["]
    for i, (c, a) in enumerate(rules, 1):
        out.append("    (%r, %r),  # rule %d" % (c, a, i))
    out.append("]")
    out.append("```")
    return "\n".join(out)


def solve(prompt_text):
    rules = parse_prompt(prompt_text)
    block = emit(rules)
    compile(block[len("```python\n"):-len("\n```")], "<transform>", "exec")
    return ("Parsed %d rules; the function below interprets them as a table.\n\n"
            % len(rules)) + block + "\n"


# Fixed text of every SPEC prompt up to and including "The rules:" (from
# ladder.py tasks).  The interpreter above implements these definitions.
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
