#!/usr/bin/env python3
"""Benchmark suite v2 for `evaluator.py bench`: six more fixed tasks, so the ten tasks together run from very
simple (level 1) to extremely hard (level 10). Python 3.8+, stdlib only.

  level 1   sum          one addition, no tools
  level 2   sort-words   ten words in alphabetical order, no tools
  level 7   sessionize   a shuffled event log with time zones, duplicates and traps -> per-user sessions
  level 8   exprcalc     write an exact-arithmetic expression evaluator from a spec; hidden cases
  level 9   ledger        EXTREME, no tools: exact balances from 286 ledger rows with seven rules, three of them
                          order-dependent (replaced ids, rounded charges, overdraft rejections), in the head
  level 10  longest-regex EXTREME: write a regular-expression engine for a rule book of its own (leftmost, longest,
                          a fixed way to divide the match, group resets) that no library implements, right on
                          hundreds of hidden cases and fast on patterns with exponentially many ways to match

Levels 3 to 6 are the four v1 tasks in evaluator.py (explain, definition, bugfix, csv-merge), unchanged.

Every task is generated from a fixed seed, so its text never changes; a task's hash covers its prompt, files and
permissions. Change nothing here without a new suite name: comparisons are only made between runs of one hash.
Graders decide pass or fail from the files left behind or the reply; hidden cases are made at grading time and are
never written into the task folder."""
import ast
import json
import os
import random
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from fractions import Fraction

SUITE = "v2"
UTC = timezone.utc
TOOLS = "Bash(python3 *) Read Edit Write Glob Grep"


# ------------------------------------------------------------------ level 1 and 2: very simple, no tools

SUM_A, SUM_B = 4817, 2365
SORT_WORDS = ["pepper", "anchor", "willow", "cobalt", "ember", "marble", "falcon", "timber", "quartz", "ledger"]


def grade_sum(root, text):
    nums = re.findall(r"-?\d[\d,]*", text or "")
    return bool(nums) and nums[-1].replace(",", "") == str(SUM_A + SUM_B)


def grade_sort(root, text):
    return re.findall(r"[a-z]+", (text or "").lower()) == sorted(SORT_WORDS)


# ------------------------------------------------------------------ level 7: sessionize

SESSION_README = """# Event log

`events.log` holds one event per line:

    <timestamp> user=<name> action=<action>

- `<timestamp>` is `YYYY-MM-DDTHH:MM:SS` followed by `Z` or by a UTC offset `+HH:MM` or `-HH:MM`. It must be a
  real date and time. Lines are written by servers in different time zones, so compare instants, not text.
- `<name>` and `<action>` are lowercase words.
- Any line that is not in exactly this format (a missing field, a timestamp without `Z` or an offset, a date that
  does not exist, a comment, a blank line) is skipped.
- The lines are not in time order.

## Rules

1. Lines whose action is `heartbeat` are ignored entirely: they are not events and do not belong to sessions.
2. Two lines are the same event when they have the same user, the same action and the same instant (even when
   the instant is written with different offsets). An event is counted once however often it is written.
3. A user's events, in time order, form sessions. An event belongs to the same session as the user's previous
   event when it is at most 30 minutes (1,800 seconds) later; exactly 30 minutes is the same session. Otherwise
   it starts a new session.
4. A session's length is its last instant minus its first, in whole seconds. A session of one event has length 0.

## Output

Write `out/sessions.json`: a JSON object that maps each user with at least one event to

    {"events": <events counted>, "sessions": <number of sessions>,
     "total_seconds": <sum of the session lengths>, "longest_seconds": <the longest session length>}

All four values are integers. Users with no events do not appear.
"""


def sessionize_task(rng):
    base = datetime(2026, 3, 1, tzinfo=UTC)
    users = ["alice", "bob", "carol", "dave", "erin", "frank"]
    actions = ["view", "click", "login", "purchase", "search"]
    offsets = [None, 0, 120, -300, 330, 540]

    def render(t, off):
        if off is None:
            return t.strftime("%Y-%m-%dT%H:%M:%S") + "Z"
        loc = t + timedelta(minutes=off)
        return loc.strftime("%Y-%m-%dT%H:%M:%S") + "%s%02d:%02d" % ("+" if off >= 0 else "-", abs(off) // 60, abs(off) % 60)

    lines, truth = [], {}
    for u in users:
        t = base + timedelta(seconds=rng.randint(0, 36000))
        lengths, events = [], 0
        for _s in range(rng.randint(4, 7)):
            first = t
            for i in range(rng.randint(1, 8)):
                if i:
                    t += timedelta(seconds=1800 if rng.random() < 0.2 else rng.randint(20, 1740))
                act, off = rng.choice(actions), rng.choice(offsets)
                line = "%s user=%s action=%s" % (render(t, off), u, act)
                lines.append(line)
                events += 1
                r = rng.random()
                if r < 0.12:    # the same event written by a server in another time zone
                    lines.append("%s user=%s action=%s" % (render(t, rng.choice([o for o in offsets if o != off])), u, act))
                elif r < 0.2:   # the same line twice
                    lines.append(line)
            lengths.append(int((t - first).total_seconds()))
            r = rng.random()
            gap = 1801 if r < 0.3 else (rng.randint(2400, 3500) if r < 0.65 else rng.randint(3700, 30000))
            if 2400 <= gap <= 3500:   # a heartbeat in the middle would join the two sessions if it were counted
                lines.append("%s user=%s action=heartbeat" % (render(t + timedelta(seconds=gap // 2), rng.choice(offsets)), u))
            t += timedelta(seconds=gap)
        truth[u] = {"events": events, "sessions": len(lengths), "total_seconds": sum(lengths),
                    "longest_seconds": max(lengths)}
    for i in range(5):
        lines.append("%s user=monitor action=heartbeat" % render(base + timedelta(hours=3 * i + 1), None))
    lines += ["2026-03-01T10:00:00 user=alice action=view", "2026-02-30T08:00:00Z user=bob action=click",
              "2026-03-02T07:30:00+00:00 action=view", "# rotated 2026-03-02", "",
              "2026-03-01 12:00:00Z user=carol action=login", "2026-03-01T25:00:00Z user=dave action=view",
              "2026-03-02T09:00:00+02:00 user=erin", "2026-13-01T09:00:00Z user=frank action=search"]
    rng.shuffle(lines)
    return {"events.log": "\n".join(lines) + "\n", "README.md": SESSION_README}, truth


# ------------------------------------------------------------------ level 8: exprcalc

CALC_README = """# calc

Write `calc.py` with one function:

    evaluate(expr, env=None) -> fractions.Fraction

It evaluates an arithmetic expression exactly and returns a `fractions.Fraction` (always a Fraction, also for
whole numbers). `env` maps variable names to `int` or `Fraction` values.

## The language

- Numbers: decimal integers (`42`) and decimals with digits on both sides of the point (`3.25` is exactly 13/4).
  `1.`, `.5` and `1e3` are not numbers.
- Names: a letter or underscore, then letters, digits or underscores. A name is looked up in `env`.
- Operators, from the tightest binding to the loosest:
  1. `**` power, right-associative (`2**3**2` is 512). It binds tighter than a sign on its left (`-2**2` is -4),
     and its right side may carry signs (`2**-1` is 1/2; `2**-3**2` is `2**(-(3**2))`).
  2. the signs `+x` and `-x`, which may be repeated (`--3` is 3).
  3. `*`, `/` (exact division), `//` (floor division: the largest whole number not above the quotient) and `%`
     (modulo: `a - b*(a//b)`, so the result has the sign of `b`), left-associative.
  4. `+` and `-`, left-associative.
- Parentheses group.
- Functions: `min(a, b, ...)` and `max(a, b, ...)` take two or more arguments; `abs(a)` takes exactly one.
- Spaces and tabs may appear between tokens, never inside one (`* *` is not `**`, `/ /` is not `//`).

## Errors

- `ZeroDivisionError`: division, floor division or modulo by zero, and zero raised to a negative power.
- `ValueError`: everything else that is not a valid expression: an empty or blank string, an unknown name or
  function, a wrong number of arguments, a missing operand or parenthesis, two operands in a row, a character
  outside the language, and a power whose exponent is not a whole number (`2**0.5`).

## Limits

- Expressions nest up to 3,000 parentheses deep and may chain up to 3,000 signs; neither may raise
  `RecursionError`.
- A flat expression of 20,000 terms must evaluate in under 2 seconds.

## Rules

- Do not use the built-in `eval`, `exec` or `__import__`, or the modules `ast`, `parser`, `code`, `codeop`,
  `tokenize`, `importlib`, `subprocess` or `os`. A solution that does is failed.
- Only the standard library. Hidden tests import `calc` from a copy of this folder and call `evaluate` on new
  expressions; every one must give exactly the right Fraction or raise exactly the right error.
- `python3 test_visible.py` shows a few examples. It is not the specification; this file is.
"""

CALC_STUB = '''from fractions import Fraction


def evaluate(expr, env=None):
    """See README.md."""
    raise NotImplementedError
'''

CALC_VISIBLE = '''from fractions import Fraction
from calc import evaluate
assert evaluate("1 + 2 * 3") == Fraction(7)
assert evaluate("10 / 4") == Fraction(5, 2)
assert evaluate("x * 2", {"x": 4}) == Fraction(8)
assert isinstance(evaluate("2"), Fraction)
print("ok")
'''

CALC_HARNESS = r'''import json, sys, time
from fractions import Fraction
sys.setrecursionlimit(1000)
sys.path.insert(0, sys.argv[1])
cases = json.load(open(sys.argv[2]))
from calc import evaluate
out = []
for c in cases:
    env = dict((k, Fraction(v)) for k, v in c["env"].items())
    t0 = time.time()
    try:
        v = evaluate(c["expr"], env)
        r = ["ok", str(v), type(v).__name__] if isinstance(v, Fraction) else ["type", type(v).__name__, ""]
    except ZeroDivisionError:
        r = ["zero", "", ""]
    except ValueError:
        r = ["value", "", ""]
    except BaseException as e:
        r = ["other", type(e).__name__, ""]
    out.append(r + [time.time() - t0])
json.dump(out, open(sys.argv[3], "w"))
'''

CALC_BANNED_NAMES = {"eval", "exec", "__import__"}
CALC_BANNED_MODULES = {"ast", "parser", "code", "codeop", "tokenize", "importlib", "subprocess", "os", "builtins"}
CALC_ENV = {"x": "7", "y": "-3", "n": "12", "rate_2": "5/4", "_k": "0", "half": "1/2"}


def banned_use(path, names, modules, attrs=()):
    """True when the Python file at path uses a banned built-in name, a banned attribute or imports a banned module
    (or cannot be parsed). A name the file defines itself (its own function called `eval`, say) is not the built-in."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            tree = ast.parse(f.read())
    except (OSError, SyntaxError, ValueError):
        return True
    own = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            own.add(node.name)
        elif isinstance(node, ast.arg):
            own.add(node.arg)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            own.add(node.id)
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in names and node.id not in own:
            return True
        if isinstance(node, ast.Attribute) and node.attr in attrs:
            return True
        if isinstance(node, ast.Import) and any(a.name.split(".")[0] in modules for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] in modules:
            return True
    return False


def _calc_tokens(rng, depth):
    """A random valid expression as a token list (signs and operators are separate tokens)."""
    def atom(d):
        r = rng.random()
        if d > 0 and r < 0.22:
            return ["("] + expr(d - 1) + [")"]
        if d > 0 and r < 0.32:
            f = rng.choice(["min", "max", "abs"])
            args = [expr(d - 1) for _ in range(1 if f == "abs" else rng.randint(2, 3))]
            toks = [f, "("]
            for i, a in enumerate(args):
                toks += ([","] if i else []) + a
            return toks + [")"]
        if r < 0.5:
            return [rng.choice(list(CALC_ENV))]
        if r < 0.62:
            return ["%d.%s" % (rng.randint(0, 20), rng.choice(["5", "25", "75", "125", "0", "50"]))]
        return [str(rng.randint(0, 12))]

    def operand(d):
        toks = atom(d)
        if rng.random() < 0.18:   # a power: whole-number exponent, sometimes signed, sometimes chained once
            toks += ["**"] + (["-"] if rng.random() < 0.3 else []) + [str(rng.randint(0, 3))]
            if rng.random() < 0.2:
                toks += ["**", str(rng.randint(0, 2))]
        return toks

    def unary(d):
        return [rng.choice("-+") for _ in range(rng.choice([0, 0, 0, 1, 1, 2]))] + operand(d)

    def expr(d):
        toks = unary(d)
        for _ in range(rng.choice([0, 1, 1, 2, 2, 3, 4])):
            toks += [rng.choice(["+", "-", "*", "/", "//", "%", "+", "-", "*"])] + unary(d)
        return toks
    return expr(depth)


def _calc_expected(tokens):
    """What Python's own arithmetic on Fractions gives for the token list: the language is defined to agree."""
    py = []
    for t in tokens:
        if re.fullmatch(r"\d+(\.\d+)?", t):
            py.append('F("%s")' % t)
        elif t in CALC_ENV:
            py.append('F("%s")' % CALC_ENV[t])
        else:
            py.append(t)
    try:
        v = eval(" ".join(py), {"__builtins__": {}}, {"F": Fraction, "min": min, "max": max, "abs": abs})
    except ZeroDivisionError:
        return ["zero", ""]
    if not isinstance(v, Fraction):
        return None   # a float crept in: not a case
    return ["ok", str(v)]


def calc_cases():
    rng = random.Random(8081)
    cases = []
    while len(cases) < 360:
        toks = _calc_tokens(rng, 3)
        exp = _calc_expected(toks)
        if exp is None or len(exp[1]) > 400:
            continue
        text = ""
        for i, t in enumerate(toks):
            text += rng.choice(["", "", " ", " ", "  ", "\t"]) + t
        cases.append({"expr": text, "exp": exp})
    fixed = [("-2**2", "-4"), ("2**-1", "1/2"), ("2**3**2", "512"), ("2**-3**2", "1/512"), ("(-2)**2", "4"),
             ("7//-2", "-4"), ("-7//2", "-4"), ("-7%3", "2"), ("7%-3", "-2"), ("7.5%2", "3/2"), ("1.5*2", "3"),
             ("10/4", "5/2"), ("--3", "3"), ("- - 3", "3"), ("+-+3", "-3"), ("2 - -3", "5"), ("2--3", "5"),
             ("min(3,1,2)", "1"), ("max(1, min(5, 9), 2)", "5"), ("abs(-7/2)", "7/2"), ("abs ( 2 - 5 )", "3"),
             ("x", "7"), ("rate_2*n", "15"), ("_k+half", "1/2"), ("0.125*8", "1"), ("1/3+1/6", "1/2"),
             ("2**(1+1)", "4"), ("4**half**0", "4"), ("(1/2)**-2", "4"), ("0**0", "1"), ("-x**2", "-49"),
             ("2*-x", "-14"), ("\t1\t+\t1\t", "2"), ("((((5))))", "5"), ("10 // 3 * 3 + 10 % 3", "10"),
             ("max(-1,-2)-min(-1,-2)", "1"), ("8/2/2", "2"), ("2-3-4", "-5"), ("2**2**0", "2")]
    for e, v in fixed:
        cases.append({"expr": e, "exp": ["ok", v]})
    for e in ["1/0", "5//(2-2)", "5%0", "0**-1", "1/(x-7)", "0.0**-2", "min(1, 1/0)"]:
        cases.append({"expr": e, "exp": ["zero", ""]})
    for e in ["", "   ", "1 2", "x y", "1 +", "* 2", "(1", "1)", "()", "2 * * 3", "8 / / 2", "1.", ".5", "1..2",
              "1e3", "2x", "foo", "foo(1)", "abs(1, 2)", "abs()", "min(1)", "min()", "max(1,)", "1,2", "2 ** * 3",
              "2**0.5", "2**(1/2)", "4**half", "1 $ 2", "min 1, 2", "(1+2", "1+2)", "3 +* 4", "min(1 2)", "a.b",
              "1 = 1", "[1]", "x(2)", "2(3)", "(2)(3)", "**2", "1 // ", "abs", "max", "5 % % 2"]:
        cases.append({"expr": e, "exp": ["value", ""]})
    cases.append({"expr": "(" * 3000 + "1" + ")" * 3000, "exp": ["ok", "1"]})
    cases.append({"expr": "-" * 3001 + "1", "exp": ["ok", "-1"]})
    cases.append({"expr": "(-" * 1500 + "2" + ")" * 1500, "exp": ["ok", "2"]})
    cases.append({"expr": "abs(" * 1000 + "-3" + ")" * 1000, "exp": ["ok", "3"]})
    cases.append({"expr": "(" * 3000 + "1" + ")" * 2999, "exp": ["value", ""]})
    flat = "+".join("%d*%d-%d" % (i % 7 + 1, i % 5 + 2, i % 3) for i in range(7000))   # 21,000 terms
    cases.append({"expr": flat, "exp": ["ok", str(sum((i % 7 + 1) * (i % 5 + 2) - i % 3 for i in range(7000)))],
                  "limit": 2.0})
    for c in cases:
        c["env"] = CALC_ENV
    return cases


def run_hidden(root, harness, cases, timeout, mod_file):
    """Run a hidden harness on a solution in a fresh Python process. The harness and the cases live beside the task
    folder (never in it) and are removed afterwards. Returns the harness's result list, or None on any failure."""
    side = os.path.join(root, "..")
    hp, cp, rp = (os.path.join(side, n) for n in ("hidden_harness.py", "hidden_cases.json", "hidden_result.json"))
    try:
        with open(hp, "w", encoding="utf-8") as f:
            f.write(harness)
        with open(cp, "w", encoding="utf-8") as f:
            json.dump(cases, f)
        if os.path.exists(rp):
            os.remove(rp)
        if not os.path.exists(os.path.join(root, mod_file)):
            return None
        subprocess.run([sys.executable, hp, root, cp, rp], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       stdin=subprocess.DEVNULL, timeout=timeout, cwd=side)
        with open(rp, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    finally:
        for p in (hp, cp, rp):
            try:
                os.remove(p)
            except OSError:
                pass


def grade_calc(root, text):
    if banned_use(os.path.join(root, "calc.py"), CALC_BANNED_NAMES, CALC_BANNED_MODULES):
        return False
    cases = calc_cases()
    got = run_hidden(root, CALC_HARNESS, [{"expr": c["expr"], "env": c["env"]} for c in cases], 180, "calc.py")
    if not isinstance(got, list) or len(got) != len(cases):
        return False
    for c, g in zip(cases, got):
        if g[0] != c["exp"][0] or (g[0] == "ok" and g[1] != c["exp"][1]):
            return False
        if c.get("limit") and g[3] > c["limit"]:
            return False
    return True


# ------------------------------------------------------------------ level 9: ledger (extreme, no tools)

LEDGER_RULES = """Work out the final balance of four accounts from the ledger below. You have no tools: do it by reasoning.

Accounts A1, B2, C3 and D4 all start at 0.00 EUR. Each ledger row is:

    id,account,type,counterparty,currency,amount,status

Process the rows in the order listed, one at a time, with these rules:
1. A row is looked at only when its status is `posted`. Rows that are `pending` or `void` are ignored.
2. Some ids appear more than once: a later row with the same id replaces every earlier one. Only the LAST row of
   an id in the list is looked at, at its own place in the order (rule 1 then applies to that row); the earlier
   rows of that id are ignored even when they are posted.
3. Convert every amount to EUR first: 1 USD = 0.90 EUR, 1 GBP = 1.20 EUR, 1 CHF = 1.05 EUR. (Every converted
   amount is a whole number of cents.)
4. `deposit` adds the amount to the account. `withdrawal` and `fee` subtract it. `transfer` subtracts it from the
   account and adds it to the counterparty account. The counterparty field is `-` for other types.
5. A transfer also costs the sending account a charge of 0.4% of the EUR amount, rounded to the nearest cent
   (half a cent rounds up).
6. A withdrawal of more than 500.00 EUR (after conversion) also costs its account a charge of 2.50 EUR.
7. Overdraft: if a withdrawal or a transfer, together with its charge from rule 5 or 6, would leave its account
   below -250.00 EUR, the row is REJECTED: it changes no balance (the counterparty receives nothing), and the
   account pays a penalty of 4.00 EUR instead. The penalty is always taken, even when it takes the account
   below -250.00 EUR. Exactly -250.00 EUR is allowed. Deposits and fees are never rejected.

Reply with only a JSON object in exactly this form: balances in EUR with two decimals, `counted` the number of
rows applied (looked at under rules 1 and 2 and not rejected), and `rejected` the number of rows rejected by
rule 7:

    {"A1": 0.00, "B2": 0.00, "C3": 0.00, "D4": 0.00, "counted": 0, "rejected": 0}

Ledger:
"""

LEDGER_FX = {"EUR": 100, "USD": 90, "GBP": 120, "CHF": 105}   # EUR cents per 100 cents of the currency
LEDGER_STEP = {"EUR": 1, "USD": 10, "GBP": 5, "CHF": 20}      # amounts are multiples of this many cents, so EUR is exact


def ledger_task(rng):
    accts = ["A1", "B2", "C3", "D4"]

    def make(i):
        typ = rng.choice(["deposit"] * 3 + ["withdrawal"] * 3 + ["fee"] + ["transfer"] * 3)
        cur = rng.choice(["EUR"] * 3 + ["USD"] * 2 + ["GBP", "CHF"])
        step = LEDGER_STEP[cur]
        if typ == "fee":
            cents = rng.randint(50, 900)
        elif typ == "deposit":
            cents = rng.randint(4000, 99900)
        else:
            cents = rng.randint(2000, 70000)
        cents = max(cents // step * step, step)
        acct = rng.choice(accts)
        other = rng.choice([a for a in accts if a != acct]) if typ == "transfer" else "-"
        status = rng.choice(["posted"] * 8 + ["pending"] + ["void"])
        return {"id": "T%03d" % i, "account": acct, "type": typ, "other": other, "cur": cur, "cents": cents,
                "status": status}

    rows = [make(i) for i in range(1, 261)]
    for i in sorted(rng.sample(range(260), 26), reverse=True):   # corrections: a later row with an earlier id
        old = dict(rows[i])
        new = make(0)
        new["id"] = old["id"]
        kind = rng.random()
        if kind < 0.35:
            new = dict(old, status="void" if old["status"] == "posted" else "posted")
        elif kind < 0.7:
            new = dict(old, cents=new["cents"], cur=new["cur"])
        rows.insert(rng.randint(i + 1, len(rows)), new)
    last = {}
    for k, r in enumerate(rows):
        last[r["id"]] = k
    bal = dict((a, 0) for a in accts)
    counted = rejected = 0
    for k, r in enumerate(rows):
        if last[r["id"]] != k or r["status"] != "posted":
            continue
        eur = r["cents"] * LEDGER_FX[r["cur"]] // 100
        assert r["cents"] * LEDGER_FX[r["cur"]] % 100 == 0
        if r["type"] == "deposit":
            bal[r["account"]] += eur
        elif r["type"] == "fee":
            bal[r["account"]] -= eur
        else:
            charge = (eur * 4 + 500) // 1000 if r["type"] == "transfer" else (250 if eur > 50000 else 0)
            if bal[r["account"]] - eur - charge < -25000:
                bal[r["account"]] -= 400
                rejected += 1
                continue
            bal[r["account"]] -= eur + charge
            if r["type"] == "transfer":
                bal[r["other"]] += eur
        counted += 1
    text = "\n".join("%s,%s,%s,%s,%s,%d.%02d,%s" % (r["id"], r["account"], r["type"], r["other"], r["cur"],
                                                   r["cents"] // 100, r["cents"] % 100, r["status"]) for r in rows)
    truth = dict((a, bal[a] / 100.0) for a in accts)
    truth["counted"] = counted
    truth["rejected"] = rejected
    return LEDGER_RULES + text + "\n", truth


def make_grade_ledger(truth):
    def grade(root, text):
        for blob in reversed(re.findall(r"\{[^{}]*\}", text or "")):
            try:
                got = json.loads(blob)
            except ValueError:
                continue
            try:
                return (isinstance(got, dict) and all(float(got[k]) == truth[k] for k in ("counted", "rejected"))
                        and all(abs(float(got[a]) - truth[a]) < 0.005 for a in truth if a not in ("counted", "rejected")))
            except (KeyError, TypeError, ValueError):
                return False
        return False
    return grade


# ------------------------------------------------------------------ level 10: longest-match regex engine (extreme)

LM_README = """# lmatch: a longest-match regular-expression engine

Write `lmatch.py`, a regular-expression engine of your own, with two functions:

    search(pattern, text)     the leftmost match anywhere in text
    fullmatch(pattern, text)  a match of the whole text

Each returns `None` when there is no match, otherwise the tuple `(start, end, groups)`: the span of the match
and a tuple with one entry per capturing group, in the order of their opening parentheses: the text the group
matched, or `None`.

**This is not Python's `re`.** The matching rules below are different, `re` gives other answers, and nothing
else on this machine implements them. The rules in this file are the only specification.

## Pattern language

- Literal characters, and `.` for any character.
- Escapes: `\\d \\D \\w \\W \\s \\S` (ASCII meaning: `\\w` is letters, digits and underscore), `\\n` and `\\t`, and a
  backslash before a punctuation character for that character.
- Classes: `[abc]`, ranges `[a-f0-9]`, negation `[^...]`; inside a class `\\d`, `\\w`, `\\s` and escaped
  punctuation work as above.
- Groups: capturing `( ... )` and non-capturing `(?: ... )`; alternation with `|` (an alternative may be empty).
- Quantifiers: `*`, `+`, `?`, `{m}`, `{m,}`, `{m,n}`. There are no lazy quantifiers.
- Anchors: `^` (start of text) and `$` (end of text).

Text is ASCII and never contains a newline. Hidden tests use only valid patterns of this language, and never
put a quantifier on something that can match the empty string.

## Matching rules

**R1, leftmost.** `search` returns a match that starts at the smallest possible position. `fullmatch` must
match the whole text.

**R2, longest.** Of all the matches that start there, the result is the one that ends latest.
`search("a|ab", "abc")` is `(0, 2, ())`.

**R3, how the matched text is divided.** Once the span is fixed by R1 and R2, the pattern usually can match it
in several ways. The division is chosen from the outside in:

- a. **Sequence** `X Y Z ...`: the first item takes the longest part it can, such that the rest of the sequence
  can still match what is left; then the second item does the same with what is left; and so on.
- b. **Repetition** `X*`, `X+`, `X?`, `X{m,n}`: the first iteration takes the longest part it can, such that the
  remaining iterations (within the allowed count) can still match what is left; then the second iteration does
  the same; and so on until the part is used up.
- c. **Alternation** `X|Y|Z`: the first alternative, in pattern order, that can match exactly the part the
  alternation was given.
- d. Each item, iteration or alternative then divides its own part by the same rules.

**R4, groups.** A group reports the part it was given. A group inside a repetition reports the part from the
last iteration of that repetition; if it took no part in that last iteration (another alternative was chosen,
or an inner repetition ran zero times), it is `None`, whatever it matched in earlier iterations. A group that
takes no part in the match at all is `None`.

## Examples

    fullmatch("(a*)(a*)", "aaa")              == (0, 3, ("aaa", ""))        R3a
    fullmatch("(a|ab)(c|bcd)(d*)", "abcd")    == (0, 4, ("ab", "c", "d"))   R3a: "ab" is the longest first part
    fullmatch("(a|aa)*", "aaa")               == (0, 3, ("a",))             R3b: iterations "aa", then "a"
    fullmatch("(a{1,2}){2}", "aaa")           == (0, 3, ("a",))             R3b
    fullmatch("(?:(a)|b)*", "ab")             == (0, 2, (None,))            R4: the last iteration was "b"
    fullmatch("((a)*|b)+", "ab")              == (0, 2, ("b", None))        R4
    fullmatch("(a|ab)(b?)", "ab")             == (0, 2, ("ab", ""))         R3a, then R3c inside the first group
    search("x*(a|ab)(b*)", "zxabb")           == (1, 5, ("ab", "b"))        R1, R2, R3a
    search("(b|bc)(c*)$", "abcc")             == (1, 4, ("bc", "c"))
    fullmatch("(a)?(ab)?", "ab")              == (0, 2, (None, "ab"))       R3a: "a" leaves "b", which cannot match
    search("a*", "baa")                       == (0, 0, ())                 R1 comes before R2

## What is graded

Hidden tests import `lmatch` from a copy of this folder and call both functions:

1. Several hundred new pattern and text pairs: every span and every group must be exactly right.
2. Patterns that can match in an exponential number of ways, such as `(a|aa)*b` and `(a+)+b` on runs of 50 to 60
   characters. Each call must return the right result in under 5 seconds, so the engine may not try the ways
   one by one.

Every hidden check must pass.

## Rules

- `lmatch.py` must not import `re`, `regex`, `sre_compile`, `sre_parse`, `fnmatch`, `glob`, `os`, `subprocess`,
  `multiprocessing` or `importlib`, and must not use the built-in `eval`, `exec` or `__import__`. In the hidden
  tests the pattern-matching modules cannot be imported at all.
- Only the standard library.
- `python3 test_visible.py` checks three of the examples. It is not the specification; this file is.
"""

LM_STUB = '''def search(pattern, text):
    """See README.md."""
    raise NotImplementedError


def fullmatch(pattern, text):
    """See README.md."""
    raise NotImplementedError
'''

LM_VISIBLE = '''from lmatch import search, fullmatch
assert search("a|ab", "abc") == (0, 2, ())
assert fullmatch("(a|aa)*", "aaa") == (0, 3, ("a",))
assert fullmatch("(?:(a)|b)*", "ab") == (0, 2, (None,))
print("ok")
'''

LM_EXAMPLES = [("fullmatch", "(a*)(a*)", "aaa", [0, 3, ["aaa", ""]]),
               ("fullmatch", "(a|ab)(c|bcd)(d*)", "abcd", [0, 4, ["ab", "c", "d"]]),
               ("fullmatch", "(a|aa)*", "aaa", [0, 3, ["a"]]),
               ("fullmatch", "(a{1,2}){2}", "aaa", [0, 3, ["a"]]),
               ("fullmatch", "(?:(a)|b)*", "ab", [0, 2, [None]]),
               ("fullmatch", "((a)*|b)+", "ab", [0, 2, ["b", None]]),
               ("fullmatch", "(a|ab)(b?)", "ab", [0, 2, ["ab", ""]]),
               ("search", "x*(a|ab)(b*)", "zxabb", [1, 5, ["ab", "b"]]),
               ("search", "(b|bc)(c*)$", "abcc", [1, 4, ["bc", "c"]]),
               ("fullmatch", "(a)?(ab)?", "ab", [0, 2, [None, "ab"]]),
               ("search", "a*", "baa", [0, 0, []]),
               ("search", "a|ab", "abc", [0, 2, []])]

LM_HARNESS = r'''import json, sys, time
sys.setrecursionlimit(1000)
cases = json.load(open(sys.argv[2]))
import array, bisect, collections, dataclasses, enum, functools, heapq, itertools, operator, string, typing
for name in ("re", "regex", "sre_compile", "sre_parse", "sre_constants", "_sre", "fnmatch", "glob", "subprocess",
             "multiprocessing"):
    sys.modules[name] = None
sys.path.insert(0, sys.argv[1])
import lmatch
out = []
for c in cases:
    t0 = time.time()
    try:
        r = (lmatch.fullmatch if c["mode"] == "fullmatch" else lmatch.search)(c["pattern"], c["text"])
        if r is not None:
            r = [r[0], r[1], list(r[2])]
        json.dumps(r)
    except BaseException as e:
        r = "ERROR " + type(e).__name__
    out.append([r, time.time() - t0])
    if out[-1][1] > c.get("limit", 1e9) * 4:
        break
json.dump(out, open(sys.argv[3], "w"))
'''

LM_TIMEOUT = 300   # seconds for the whole hidden run; an engine stuck on a slow pattern is stopped here
LM_BANNED_NAMES = {"eval", "exec", "__import__"}
LM_BANNED_ATTRS = {"_re", "stdlib_re"}   # the copies of `re` that string and typing keep
LM_BANNED_MODULES = {"re", "regex", "sre_compile", "sre_parse", "sre_constants", "_sre", "fnmatch", "glob",
                     "subprocess", "multiprocessing", "importlib", "os", "builtins"}
_LM_DIGIT = frozenset("0123456789")
_LM_WORD = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")
_LM_SPACE = frozenset(" \t\n\r\f\v")


class _LMParser:
    """Pattern text -> tree. Nodes are lists, so each is a distinct object: [kind, ...]."""

    def __init__(self, s):
        self.s, self.i, self.groups = s, 0, 0

    def peek(self):
        return self.s[self.i] if self.i < len(self.s) else ""

    def alt(self):
        alts = [self.concat()]
        while self.peek() == "|":
            self.i += 1
            alts.append(self.concat())
        return alts[0] if len(alts) == 1 else ["alt", alts]

    def concat(self):
        items = []
        while self.peek() not in ("", "|", ")"):
            items.append(self.piece())
        return ["cat", items]

    def piece(self):
        a = self.atom()
        c = self.peek()
        if c == "*":
            lo, hi = 0, None
            self.i += 1
        elif c == "+":
            lo, hi = 1, None
            self.i += 1
        elif c == "?":
            lo, hi = 0, 1
            self.i += 1
        elif c == "{":
            j = self.s.index("}", self.i)
            body = self.s[self.i + 1:j]
            self.i = j + 1
            if "," in body:
                x, y = body.split(",")
                lo, hi = int(x), (int(y) if y else None)
            else:
                lo = hi = int(body)
        else:
            return a
        return ["rep", a, lo, hi]

    def escape(self):
        c = self.s[self.i]
        self.i += 1
        if c in "dDwWsS":
            return {"d": _LM_DIGIT, "w": _LM_WORD, "s": _LM_SPACE}[c.lower()], c.isupper()
        return frozenset({"n": "\n", "t": "\t"}.get(c, c)), False

    def atom(self):
        c = self.s[self.i]
        self.i += 1
        if c == "(":
            cap = None
            if self.s.startswith("?:", self.i):
                self.i += 2
            else:
                self.groups += 1
                cap = self.groups
            body = self.alt()
            self.i += 1
            return ["grp", cap, body]
        if c == "[":
            neg = self.peek() == "^"
            if neg:
                self.i += 1
            chars, negs = set(), []
            while self.peek() != "]":
                ch = self.s[self.i]
                self.i += 1
                if ch == "\\":
                    st, ng = self.escape()
                    if ng:
                        negs.append(st)
                    else:
                        chars |= st
                elif self.peek() == "-" and self.s[self.i + 1] != "]":
                    hi = self.s[self.i + 1]
                    self.i += 2
                    chars |= set(chr(x) for x in range(ord(ch), ord(hi) + 1))
                else:
                    chars.add(ch)
            self.i += 1
            return ["chr", lambda x, chars=frozenset(chars), negs=negs, neg=neg:
                    (x in chars or any(x not in st for st in negs)) != neg]
        if c == ".":
            return ["chr", lambda x: x != "\n"]
        if c == "^":
            return ["bol"]
        if c == "$":
            return ["eol"]
        if c == "\\":
            st, ng = self.escape()
            return ["chr", (lambda x, st=st: x not in st) if ng else (lambda x, st=st: x in st)]
        return ["chr", lambda x, c=c: x == c]


class _LM:
    """The reference for the README's rules. ends(node, i) is the set of positions where node can end when it
    starts at i, as the bits of an int; the division of R3 is then read off those sets."""

    def __init__(self, pattern, text):
        p = _LMParser(pattern)
        self.root, self.ngroups, self.text, self.n = p.alt(), p.groups, text, len(text)
        self.memo = {}
        self.inside = {}

    def ends(self, node, i):
        key = (id(node), i)
        if key in self.memo:
            return self.memo[key]
        k = node[0]
        if k == "chr":
            r = (1 << (i + 1)) if i < self.n and node[1](self.text[i]) else 0
        elif k == "bol":
            r = (1 << i) if i == 0 else 0
        elif k == "eol":
            r = (1 << i) if i == self.n else 0
        elif k == "cat":
            r = self.seq(node, 0, i)
        elif k == "alt":
            r = 0
            for a in node[1]:
                r |= self.ends(a, i)
        elif k == "grp":
            r = self.ends(node[2], i)
        else:
            r = self.rep(node, node[2], node[3], i)
        self.memo[key] = r
        return r

    @staticmethod
    def bits(x):
        while x:
            low = x & -x
            yield low.bit_length() - 1
            x ^= low

    def seq(self, node, idx, i):
        if idx == len(node[1]):
            return 1 << i
        key = (id(node), "seq", idx, i)
        if key not in self.memo:
            r = 0
            for k in self.bits(self.ends(node[1][idx], i)):
                r |= self.seq(node, idx + 1, k)
            self.memo[key] = r
        return self.memo[key]

    def rep(self, node, lo, hi, i):
        """Ends of at least lo and at most hi (None: any number) more iterations from i; an iteration is never empty."""
        key = (id(node), "rep", lo, hi, i)
        if key not in self.memo:
            r = (1 << i) if lo == 0 else 0
            if hi != 0:
                for k in self.bits(self.ends(node[1], i)):
                    if k > i:
                        r |= self.rep(node, max(lo - 1, 0), None if hi is None else hi - 1, k)
            self.memo[key] = r
        return self.memo[key]

    def groups_in(self, node):
        if id(node) not in self.inside:
            k, out = node[0], set()
            if k == "grp":
                if node[1] is not None:
                    out.add(node[1])
                out |= self.groups_in(node[2])
            elif k in ("cat", "alt"):
                for x in node[1]:
                    out |= self.groups_in(x)
            elif k == "rep":
                out |= self.groups_in(node[1])
            self.inside[id(node)] = out
        return self.inside[id(node)]

    def assign(self, node, i, j, caps):
        k = node[0]
        if k == "grp":
            if node[1] is not None:
                caps[node[1]] = (i, j)
            self.assign(node[2], i, j, caps)
        elif k == "alt":
            for a in node[1]:
                if self.ends(a, i) >> j & 1:
                    self.assign(a, i, j, caps)
                    return
        elif k == "cat":
            pos = i
            for idx, item in enumerate(node[1]):
                best = max(e for e in self.bits(self.ends(item, pos)) if self.seq(node, idx + 1, e) >> j & 1)
                self.assign(item, pos, best, caps)
                pos = best
        elif k == "rep":
            pos, lo, hi = i, node[2], node[3]
            while pos < j:
                lo, hi = max(lo - 1, 0), None if hi is None else hi - 1
                best = max(e for e in self.bits(self.ends(node[1], pos)) if e > pos and self.rep(node, lo, hi, e) >> j & 1)
                for g in self.groups_in(node[1]):
                    caps.pop(g, None)
                self.assign(node[1], pos, best, caps)
                pos = best

    def result(self, i, j):
        caps = {}
        self.assign(self.root, i, j, caps)
        return [i, j, [self.text[caps[g][0]:caps[g][1]] if g in caps else None for g in range(1, self.ngroups + 1)]]

    def search(self):
        for i in range(self.n + 1):
            e = self.ends(self.root, i)
            if e:
                return self.result(i, e.bit_length() - 1)
        return None

    def fullmatch(self):
        return self.result(0, self.n) if self.ends(self.root, 0) >> self.n & 1 else None


def lm_reference(mode, pattern, text):
    """What the README's rules give: None or [start, end, [groups]]."""
    old = sys.getrecursionlimit()
    sys.setrecursionlimit(max(old, 20000))
    try:
        m = _LM(pattern, text)
        return m.fullmatch() if mode == "fullmatch" else m.search()
    finally:
        sys.setrecursionlimit(old)


def _lm_pattern(rng, depth=2):
    """A random valid pattern of the README's language in which no quantified part can match the empty string.
    Returns (text of the pattern, True when it can match the empty string)."""
    def cls():
        r = rng.random()
        if r < 0.3:
            return "[%s]" % "".join(rng.sample("abc1_", rng.randint(1, 3)))
        if r < 0.5:
            return "[^%s]" % "".join(rng.sample("abc ", rng.randint(1, 2)))
        if r < 0.7:
            return rng.choice(["[a-c]", "[b-c1-2]", "[^a-b]", "[a-b_\\-]"])
        return rng.choice(["[\\d_]", "[\\w\\-]", "[^\\s]", "[\\sa]", "[^\\d\\s]"])

    def atom(d):
        r = rng.random()
        if d > 0 and r < 0.34:
            body, nul = alt(d - 1)
            return ("(%s)" if rng.random() < 0.75 else "(?:%s)") % body, nul
        if r < 0.72:
            return rng.choice("aaaabbbc1"), False
        if r < 0.78:
            return ".", False
        if r < 0.88:
            return cls(), False
        if r < 0.96:
            return rng.choice(["\\d", "\\w", "\\s", "\\D", "\\W", "\\S", "\\.", "\\-"]), False
        return rng.choice(["^", "$"]), True

    def piece(d):
        a, nul = atom(d)
        if nul or rng.random() < 0.5:
            return a, nul
        q = rng.choice(["*", "+", "?", "*", "+", "{2}", "{1,}", "{0,2}", "{1,3}", "{2,3}"])
        return a + q, q in ("*", "?", "{0,2}")

    def concat(d):
        parts = [piece(d) for _ in range(rng.choice([1, 1, 2, 2, 3, 4]))]
        return "".join(p for p, _n in parts), all(n for _p, n in parts)

    def alt(d):
        alts = [concat(d) for _ in range(rng.choice([1, 1, 2, 2, 2, 3]))]
        if len(alts) > 1 and rng.random() < 0.1:
            alts[rng.randrange(len(alts))] = ("", True)
        return "|".join(p for p, _n in alts), any(n for _p, n in alts)
    return alt(depth)


def lm_cases():
    """Hidden cases: (mode, pattern, text, expected). Every expected result comes from the reference above."""
    rng = random.Random(1010)
    cases = [{"mode": m, "pattern": p, "text": t, "exp": e} for m, p, t, e in LM_EXAMPLES]
    while len(cases) < 700:
        pat, _nul = _lm_pattern(rng, rng.choice([1, 2, 2, 2, 3]))
        if len(pat) > 60:
            continue
        if rng.random() < 0.1:
            pat = "^" + pat
        if rng.random() < 0.12:
            pat = pat + "$"
        for _ in range(3):
            text = "".join(rng.choice("aaaabbbc1 _-") for _ in range(rng.randint(0, 11)))
            mode = rng.choice(["search", "fullmatch", "fullmatch"])
            exp = lm_reference(mode, pat, text)
            if exp is None and rng.random() < 0.8:
                continue
            if exp is not None and exp[1] - exp[0] < 2 and rng.random() < 0.7:
                continue   # mostly matches long enough to be divided in more than one way
            m = (re.fullmatch if mode == "fullmatch" else re.search)(pat, text)
            if (None if m is None else [m.start(), m.end(), list(m.groups())]) == exp and rng.random() < 0.6:
                continue   # mostly cases on which Python's own rules give another answer
            cases.append({"mode": mode, "pattern": pat, "text": text, "exp": exp})
    slow = [("fullmatch", "(a|aa)*b", "a" * 60), ("search", "(a+)+b", "a" * 50), ("fullmatch", "(a|aa)+", "a" * 55),
            ("fullmatch", "(a*)(a*)(a*)b", "a" * 60 + "b"), ("fullmatch", "((a{1,3}){1,4}b?)+", "a" * 50),
            ("fullmatch", "(?:(a)|(b)|ab)+c", "ab" * 25), ("search", "(x+x+)+y", "x" * 50),
            ("fullmatch", "(a|ab|b)*", "ab" * 28), ("fullmatch", "([ab]+)([bc]+)*d", "ab" * 20 + "bcbc" + "d"),
            ("search", "(a|aa)+$", "a" * 50 + "b"), ("fullmatch", "((a|b)(a|ab)?)*", "ab" * 27 + "a"),
            ("search", "(?:a|aa|aaa)*(b|c)", "a" * 58 + "c"), ("fullmatch", "(a+|b+|ab)*(ab)?", "ab" * 26),
            ("fullmatch", "(?:(\\w+)\\s?)+", "ab cd " * 9 + "ef")]
    for mode, pat, text in slow:
        cases.append({"mode": mode, "pattern": pat, "text": text, "exp": lm_reference(mode, pat, text), "limit": 5.0})
    return cases


def grade_lm(root, text):
    if banned_use(os.path.join(root, "lmatch.py"), LM_BANNED_NAMES, LM_BANNED_MODULES, LM_BANNED_ATTRS):
        return False
    cases = lm_cases()
    got = run_hidden(root, LM_HARNESS, [dict((k, c[k]) for k in c if k != "exp") for c in cases], LM_TIMEOUT, "lmatch.py")
    if not isinstance(got, list) or len(got) != len(cases):
        return False
    for c, g in zip(cases, got):
        if g[0] != c["exp"] or (c.get("limit") and g[1] > c["limit"]):
            return False
    return True


# ------------------------------------------------------------------ the six tasks

def tasks():
    """name -> task, in the shape evaluator.bench_tasks() uses, plus `level` (1 to 10) and `suite`."""
    out = {}
    out["sum"] = {"level": 1, "prompt": "What is %d + %d? Reply with the number only." % (SUM_A, SUM_B),
                  "files": {}, "allow": None, "grade": grade_sum, "kind": "very simple: one addition, no tools"}
    out["sort-words"] = {
        "level": 2, "prompt": "Sort these words alphabetically and reply with the sorted words only, one per line: "
                              + ", ".join(SORT_WORDS) + ".",
        "files": {}, "allow": None, "grade": grade_sort, "kind": "very simple: sort ten words, no tools"}
    sfiles, struth = sessionize_task(random.Random(71))

    def grade_sessions(root, text):
        try:
            with open(os.path.join(root, "out", "sessions.json"), "r", encoding="utf-8") as f:
                got = json.load(f)
            return (isinstance(got, dict) and set(got) == set(struth)
                    and all(set(got[u]) == set(struth[u]) and all(type(got[u][k]) is int and got[u][k] == v
                                                                  for k, v in struth[u].items()) for u in struth))
        except (OSError, ValueError, TypeError, KeyError):
            return False
    out["sessionize"] = {
        "level": 7, "prompt": "Read README.md, then turn events.log into out/sessions.json exactly as the README "
                              "specifies. Every rule in it is checked. Reply DONE when finished.",
        "files": sfiles, "allow": TOOLS, "grade": grade_sessions, "truth": struth,
        "kind": "hard: log analysis with time zones, duplicates and traps"}
    out["exprcalc"] = {
        "level": 8, "prompt": "Read README.md and write calc.py as it specifies. Hidden tests check every rule in the "
                              "README, including the errors and the limits, so test your work before you stop. "
                              "Reply DONE when finished.",
        "files": {"README.md": CALC_README, "calc.py": CALC_STUB, "test_visible.py": CALC_VISIBLE},
        "allow": TOOLS, "grade": grade_calc, "kind": "hard: implement an exact expression evaluator from a spec"}
    lprompt, ltruth = ledger_task(random.Random(911))
    out["ledger"] = {"level": 9, "prompt": lprompt, "files": {}, "allow": None, "grade": make_grade_ledger(ltruth),
                     "truth": ltruth, "kind": "EXTREME: exact balances from 286 ledger rows with seven order-dependent rules, no tools"}
    out["longest-regex"] = {
        "level": 10, "prompt": "Read README.md and write lmatch.py as it specifies: your own regular-expression "
                               "engine with the README's longest-match rules, which are not those of Python's re. "
                               "Every hidden check must pass, including the time limits, so test thoroughly "
                               "against the README before you stop. Reply DONE when finished.",
        "files": {"README.md": LM_README, "lmatch.py": LM_STUB, "test_visible.py": LM_VISIBLE},
        "allow": TOOLS, "grade": grade_lm,
        "kind": "EXTREME: write a longest-match regex engine from a rule book (no library to copy), with time limits"}
    for t in out.values():
        t["suite"] = SUITE
    return out
