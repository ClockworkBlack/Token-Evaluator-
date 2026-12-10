#!/usr/bin/env python3
"""Benchmark suite v2 for `evaluator.py bench`: six more fixed tasks, so the ten tasks together run from very
simple (level 1) to extremely hard (level 10). Python 3.8+, stdlib only.

  level 1   sum           one addition, no tools
  level 2   sort-words    ten words in alphabetical order, no tools
  level 7   ledger        hard, no tools: exact balances from 286 ledger rows with seven rules, three of them
                          order-dependent (replaced ids, rounded charges, overdraft rejections)
  level 8   longest-regex hard: write a regular-expression engine for a rule book of its own (leftmost, longest,
                          a fixed way to divide the match, group resets) that no library implements, right on
                          700 hidden cases and fast on patterns with exponentially many ways to match
  level 9   inventory     EXTREME, no tools: FIFO stock in lots, partial lots, returns, scrapping, repricing with
                          rounding and profit with fees over 480 events, every figure exact
  level 10  sql-engine    EXTREME: write an in-memory SQL query engine (joins, grouping, three-valued NULL logic,
                          ordering) that gives what SQLite gives on 520 hidden queries, without SQLite

Levels 3 to 6 are the four v1 tasks in evaluator.py (explain, definition, bugfix, csv-merge), unchanged.
Two spare tasks, sessionize and exprcalc, are run only when named (`--tasks sessionize,exprcalc`).

The levels are measured, not guessed: an earlier level 9 and 10 (a 134-row ledger and a regex engine matching
Python's re) were passed by Haiku at low effort on the first try, and the present level 7 and 8 were passed by
Sonnet at medium effort, so harder tasks took their places at the top (RESULTS.md section 14).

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
        found = [o for o in _flat_objects(text) if "counted" in o]
        if not found:
            return False
        got = found[-1]   # the last complete answer in the reply
        try:
            return (all(float(got[k]) == truth[k] for k in ("counted", "rejected"))
                    and all(abs(float(got[a]) - truth[a]) < 0.005 for a in truth if a not in ("counted", "rejected")))
        except (KeyError, TypeError, ValueError):
            return False
    return grade


def _flat_objects(text):
    out = []
    for blob in re.findall(r"\{[^{}]*\}", text or ""):
        try:
            obj = json.loads(blob)
        except ValueError:
            continue
        if isinstance(obj, dict):
            out.append(obj)
    return out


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


# ------------------------------------------------------------------ level 9: inventory (extreme, no tools)

INV_RULES = """Work out the final stock and the profit of a warehouse from the event list below. You have no tools: do it by reasoning.

The warehouse holds four products: P1, P2, P3 and P4. The stock of a product is a queue of lots. A lot is a number
of units that all have the same unit cost. Every queue starts empty and the profit starts at 0.00.

Each event is one line, `n,type,product,quantity,amount`, and the events are processed in order:

- `BUY`: a new lot of `quantity` units with unit cost `amount` joins the BACK of the product's queue.
- `SELL`: `quantity` units are sold at unit price `amount`.
  - If the product holds fewer than `quantity` units in all its lots together, the sale is REJECTED: nothing
    changes, and it is counted as rejected.
  - Otherwise the units are taken from the FRONT of the queue, oldest lot first. A lot can be used in part; what
    is left of it stays at the front. For each lot used, the profit rises by (unit price - that lot's unit cost)
    x the units taken from it.
  - Then a selling fee of 1.5% of the sale value (quantity x unit price), rounded to the nearest cent (half a
    cent rounds up), is taken off the profit.
- `SCRAP`: `quantity` units are thrown away, from the FRONT of the queue. If the product holds fewer, all of
  them go; this is not a rejection. The profit falls by the cost of the units thrown away. `amount` is `-`.
- `RETURN`: `quantity` units come back from a customer. They join the FRONT of the queue as one lot with unit
  cost `amount` (so they are the next to be sold), and the profit falls by a handling charge of 0.25 per unit.
- `REPRICE`: `amount` is a whole percentage, which can be negative. Every lot of the product gets a new unit
  cost: its old unit cost x (100 + amount) / 100, rounded to the nearest cent (half a cent rounds up), lot by
  lot. The profit does not change. `quantity` is `-`.

Reply with only a JSON object in exactly this form: for each product the units left and the value of its stock
(the sum over its lots of units x unit cost), then the profit and the number of rejected sales. Money has two
decimals.

    {"P1": {"units": 0, "value": 0.00}, "P2": {"units": 0, "value": 0.00}, "P3": {"units": 0, "value": 0.00},
     "P4": {"units": 0, "value": 0.00}, "profit": 0.00, "rejected": 0}

Events:
"""


def inventory_task(rng, n_events=220):
    prods = ["P1", "P2", "P3", "P4"]
    base = dict((p, rng.randint(300, 4500)) for p in prods)      # a typical unit cost in cents
    stock = dict((p, []) for p in prods)                         # lots: [units, unit cost in cents], front first
    profit = rejected = 0
    lines = []
    for n in range(1, n_events + 1):
        p = rng.choice(prods)
        have = sum(q for q, _c in stock[p])
        r = rng.random()
        if have == 0 or r < 0.36:
            typ, qty, amt = "BUY", rng.randint(3, 30), max(50, base[p] + rng.randint(-base[p] // 5, base[p] // 5))
        elif r < 0.78:
            typ = "SELL"
            qty = rng.randint(have + 1, have + 9) if rng.random() < 0.09 else rng.randint(1, max(1, min(have, 28)))
            amt = base[p] * rng.randint(105, 165) // 100 + rng.randint(0, 99)
        elif r < 0.86:
            typ, qty, amt = "SCRAP", rng.randint(1, 9), None
        elif r < 0.93:
            typ, qty, amt = "RETURN", rng.randint(1, 6), base[p] * rng.randint(105, 150) // 100 + rng.randint(0, 99)
        else:
            typ, qty, amt = "REPRICE", None, rng.choice([-15, -10, -8, -5, -3, 3, 4, 5, 7, 10, 12])
        q = stock[p]
        if typ == "BUY":
            q.append([qty, amt])
        elif typ == "SELL":
            if have < qty:
                rejected += 1
            else:
                need = qty
                while need:
                    take = min(need, q[0][0])
                    profit += (amt - q[0][1]) * take
                    q[0][0] -= take
                    need -= take
                    if not q[0][0]:
                        q.pop(0)
                profit -= (qty * amt * 15 + 500) // 1000
        elif typ == "SCRAP":
            need = min(qty, have)
            while need:
                take = min(need, q[0][0])
                profit -= q[0][1] * take
                q[0][0] -= take
                need -= take
                if not q[0][0]:
                    q.pop(0)
        elif typ == "RETURN":
            q.insert(0, [qty, amt])
            profit -= 25 * qty
        else:
            for lot in q:
                lot[1] = (lot[1] * (100 + amt) + 50) // 100
        money = "-" if amt is None else (str(amt) if typ == "REPRICE" else "%d.%02d" % (amt // 100, amt % 100))
        lines.append("%d,%s,%s,%s,%s" % (n, typ, p, "-" if qty is None else qty, money))
    truth = dict((p, {"units": sum(q for q, _c in stock[p]), "value": sum(q * c for q, c in stock[p]) / 100.0}) for p in prods)
    truth["profit"] = profit / 100.0
    truth["rejected"] = rejected
    return INV_RULES + "\n".join(lines) + "\n", truth


def json_objects(text):
    """Every balanced {...} block in the text that parses as a JSON object, in order (nested ones are not listed)."""
    out, depth, start = [], 0, None
    for i, ch in enumerate(text or ""):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth:
            depth -= 1
            if depth == 0:
                try:
                    obj = json.loads(text[start:i + 1])
                except ValueError:
                    continue
                if isinstance(obj, dict):
                    out.append(obj)
    return out


def make_grade_inventory(truth):
    def grade(root, text):
        found = [o for o in json_objects(text) if "P1" in o and "profit" in o]
        if not found:
            return False
        got = found[-1]   # the last complete answer in the reply
        try:
            for k, v in truth.items():
                if isinstance(v, dict):
                    if float(got[k]["units"]) != v["units"] or abs(float(got[k]["value"]) - v["value"]) >= 0.005:
                        return False
                elif k == "rejected":
                    if float(got[k]) != v:
                        return False
                elif abs(float(got[k]) - v) >= 0.005:
                    return False
            return True
        except (ValueError, KeyError, TypeError, IndexError):
            return False
    return grade


# ------------------------------------------------------------------ level 10: SQL engine (extreme)

SQL_README = """# minisql: a SQL query engine

Write `minisql.py`, an in-memory SQL query engine of your own, with one class:

    db = Database()
    db.create_table(name, columns, rows)   # columns: [(column name, "INTEGER" | "REAL" | "TEXT"), ...]
                                           # rows: a list of tuples; None is NULL; values match the column type
    db.query(sql) -> list of tuples        # the result rows of one SELECT statement

Results are Python values: `int` for INTEGER, `float` for REAL, `str` for TEXT and `None` for NULL.

**The engine must give exactly what SQLite gives** for the SELECT language below, **but it must not use SQLite**
(or any other database library). Where this file says nothing, SQLite's behaviour is the rule. You may use the
`sqlite3` module in tests of your own, in other files, to check your engine; `minisql.py` itself may not import it.

## The language

    SELECT [DISTINCT] select_list
    FROM table [alias] { [INNER | LEFT] JOIN table [alias] ON condition }
    [WHERE condition]
    [GROUP BY expression, ...  [HAVING condition]]
    [ORDER BY expression [ASC | DESC], ...]
    [LIMIT n [OFFSET m]]

- `select_list` is `*` (every column of every table in the FROM clause, in order) or a list of expressions, each
  with an optional `AS name`. ORDER BY may use such a name.
- A column is written `column` or `alias.column` (or `table.column` when the table has no alias).
- Keywords, function names, table names and column names are case-insensitive. Any amount of white space,
  including new lines, may separate tokens.
- Literals: integers (`42`), decimals (`3.25`), strings in single quotes (`'it''s'` holds one quote), `NULL`.
- Operators, tightest first:
  1. `||` (text concatenation)
  2. `*` `/` `%`
  3. `+` `-`
  4. `<` `<=` `>` `>=`
  5. `=` `==` `!=` `<>` `IS NULL` `IS NOT NULL` `[NOT] IN (value, ...)` `[NOT] BETWEEN a AND b` `[NOT] LIKE pattern`
  6. `NOT`
  7. `AND`
  8. `OR`
  A sign (`-x`) binds tighter than all of them. Parentheses group.
- `CASE WHEN condition THEN value [WHEN ... THEN ...] [ELSE value] END`.
- Functions: `ABS(x)`, `LENGTH(text)`, `UPPER(text)`, `LOWER(text)`, `COALESCE(a, b, ...)`.
- Aggregates: `COUNT(*)`, `COUNT(x)`, `COUNT(DISTINCT x)`, `SUM(x)`, `AVG(x)`, `MIN(x)`, `MAX(x)`. They may be part
  of larger expressions (`SUM(x) * 2`) and appear in the select list, in HAVING and in ORDER BY. A query with an
  aggregate and no GROUP BY has one group: all the rows that pass WHERE (also when there are none).

## Behaviour to get right (all of it is SQLite's)

- NULL: arithmetic, comparison, `||`, `LIKE` and functions on NULL give NULL (COALESCE gives its first argument
  that is not NULL). `AND`, `OR` and `NOT` follow three-valued logic. `IN` and `BETWEEN` follow it too
  (`3 IN (1, NULL)` is NULL). WHERE, HAVING, ON and `CASE WHEN` take a row only when the condition is true, so
  not when it is false or NULL.
- A condition used as a value is the INTEGER 1 or 0 (or NULL).
- INTEGER with INTEGER arithmetic gives an INTEGER: `/` truncates toward zero (`7 / 2` is 3, `-7 / 2` is -3) and
  `%` has the sign of its left side. If either side is REAL the result is REAL. Division or `%` by zero is NULL.
- INTEGER and REAL compare by value. TEXT compares by its characters, case-sensitively (`'B' < 'a'`).
- `LIKE`: `%` is any run of characters, `_` is exactly one; letters match case-insensitively.
- JOIN: `INNER` is the default. `LEFT JOIN` keeps a left row that has no partner, with NULL for every column of
  the right table. Joins are applied left to right.
- GROUP BY puts rows with the same values in one group; NULL is a value like any other there, and for DISTINCT.
- Aggregates skip NULL. `SUM` of INTEGERs is an INTEGER, of REALs a REAL; `AVG` is always REAL. Over no values,
  `SUM`, `AVG`, `MIN` and `MAX` are NULL and `COUNT` is 0.
- ORDER BY: NULL sorts before every other value (so it is first with ASC and last with DESC); later sort
  expressions break ties. LIMIT and OFFSET apply after ordering.
- The hidden tests keep to what is listed here: a column holds one type, operators get operands of fitting
  types (numbers with numbers, text with text), `%` is used on INTEGERs only, numbers stay far below the
  64-bit limit, a query without ORDER BY is compared without regard to row order, and every ORDER BY in the
  tests fixes the order completely.

## What is graded

Hidden tests import `minisql` from a copy of this folder, build tables of their own (three tables of 7 to 80
rows, with NULLs) and run several hundred new queries. Every result must equal SQLite's: the same rows, the same
values and the same types (`2` is not `2.0`; REAL values may differ in the last bits only), in the same order
where the query has an ORDER BY. All the queries together must finish within five minutes.

Every hidden check must pass.

## Rules

- `minisql.py` must not import `sqlite3`, `_sqlite3`, `dbm`, `shelve`, `os`, `subprocess`, `multiprocessing` or
  `importlib`, and must not use the built-in `eval`, `exec` or `__import__`. In the hidden tests `sqlite3` cannot
  be imported at all.
- Only the standard library.
- `python3 test_visible.py` shows a few examples. It is not the specification; this file and SQLite are.
"""

SQL_STUB = '''class Database:
    """See README.md."""

    def create_table(self, name, columns, rows):
        raise NotImplementedError

    def query(self, sql):
        raise NotImplementedError
'''

SQL_VISIBLE = '''from minisql import Database
db = Database()
db.create_table("pet", [("id", "INTEGER"), ("name", "TEXT"), ("weight", "REAL"), ("owner_id", "INTEGER")],
                [(1, "Rex", 30.5, 1), (2, "Tom", 4.25, 2), (3, "Ada", None, None), (4, "bo", 4.25, 1)])
db.create_table("owner", [("id", "INTEGER"), ("city", "TEXT")], [(1, "Oslo"), (2, None), (3, "Rome")])
assert db.query("SELECT name FROM pet WHERE weight > 4 ORDER BY name") == [("Rex",), ("Tom",), ("bo",)]
assert db.query("select count(*), sum(weight), avg(id) from pet") == [(4, 39.0, 2.5)]
assert db.query("SELECT o.id, COUNT(p.id) FROM owner o LEFT JOIN pet p ON p.owner_id = o.id "
                "GROUP BY o.id ORDER BY o.id") == [(1, 2), (2, 1), (3, 0)]
assert db.query("SELECT 7 / 2, -7 / 2, 7 / 2.0, 1 / 0, 3 IN (1, NULL) FROM owner LIMIT 1") == [(3, -3, 3.5, None, None)]
print("ok")
'''

SQL_HARNESS = r'''import json, sys, time
cases = json.load(open(sys.argv[2]))
block = cases["block"]
import array, bisect, collections, dataclasses, decimal, enum, fractions, functools, heapq, itertools, math, operator, re, string, typing
for name in block:
    sys.modules[name] = None
sys.path.insert(0, sys.argv[1])
import minisql
db = minisql.Database()
for t in cases["tables"]:
    db.create_table(t["name"], [tuple(c) for c in t["columns"]], [tuple(r) for r in t["rows"]])
out = []
t0 = time.time()
for q in cases["queries"]:
    try:
        rows = [list(r) for r in db.query(q)]
        json.dumps(rows)
    except BaseException as e:
        rows = "ERROR " + type(e).__name__
    out.append(rows)
    if time.time() - t0 > cases["limit"]:
        break
json.dump(out, open(sys.argv[3], "w"))
'''

SQL_TIMEOUT = 300
SQL_BLOCK = ["sqlite3", "_sqlite3", "dbm", "shelve", "subprocess", "multiprocessing"]
SQL_BANNED_NAMES = {"eval", "exec", "__import__"}
SQL_BANNED_MODULES = {"sqlite3", "_sqlite3", "dbm", "shelve", "subprocess", "multiprocessing", "importlib", "os", "builtins"}


def sql_tables(rng):
    """Three related tables with NULLs, dangling references, ties, mixed-case text and a quote in a name."""
    first = ["Ana", "Bo", "Cy", "Dee", "Eli", "Fay", "Gus", "Hal", "Ivy", "Jon", "Kit", "Lea", "Max", "Nia", "Oz",
             "Pia", "Quin", "Rae", "Sol", "Tia", "abe", "bea", "cal", "O'Neil", "van Dyk"]
    cities = ["Oslo", "Rome", "Lima", "Kyiv", "oslo", "Bern"]
    dept = [(1, "Sales", 5000, 2), (2, "Ops", None, 1), (3, "R&D", 12000, 3), (4, "Legal", 800, 1), (5, "Ops East", 800, 2),
            (6, "admin", 0, None), (7, "Lab_1", -150, 3)]
    emp = []
    for i in range(1, 41):
        emp.append((i, rng.choice(first) + ("" if rng.random() < 0.6 else " " + rng.choice("ABCdx")),
                    rng.choice([1, 1, 2, 2, 3, 3, 4, 5, None, 9]), None if rng.random() < 0.15 else rng.randint(80, 400) * 2.5,
                    None if rng.random() < 0.12 else rng.randint(19, 64), rng.choice(cities + [None])))
    sale = []
    for i in range(1, 81):
        sale.append((i, rng.choice(list(range(1, 46)) + [None, None]), rng.randint(-40, 400) * 0.25,
                     rng.randint(0, 12), rng.choice(["north", "south", "East", "west", None])))
    return [{"name": "emp", "columns": [["id", "INTEGER"], ["name", "TEXT"], ["dept_id", "INTEGER"], ["salary", "REAL"],
                                        ["age", "INTEGER"], ["city", "TEXT"]], "rows": [list(r) for r in emp]},
            {"name": "dept", "columns": [["id", "INTEGER"], ["dname", "TEXT"], ["budget", "INTEGER"], ["floor", "INTEGER"]],
             "rows": [list(r) for r in dept]},
            {"name": "sale", "columns": [["id", "INTEGER"], ["emp_id", "INTEGER"], ["amount", "REAL"], ["qty", "INTEGER"],
                                         ["region", "TEXT"]], "rows": [list(r) for r in sale]}]


class _SQLGen:
    """Random queries of the README's language, typed so that every operator gets operands of fitting types."""

    TEXT_LIT = ["Oslo", "oslo", "Rome", "north", "East", "Ops", "a", "B", "Bo", "it''s", "", "R&D", "x_y"]
    LIKE_PAT = ["%o%", "O%", "_o%", "%a", "%s", "___", "%O'N%".replace("'", "''"), "b%", "%_1", "%e_", "R&D", "%", "_%_%_%_%_"]

    def __init__(self, rng, tables):
        self.rng = rng
        self.cols = dict((t["name"], [(c[0], c[1]) for c in t["columns"]]) for t in tables)

    def pick(self, ctx, typ):
        c = [q for q, t in ctx if t == typ]
        return self.rng.choice(c) if c else self.num_lit(typ)   # a table without a column of that type (dept has no REAL)

    def num_lit(self, typ):
        r = self.rng
        return str(r.choice([0, 1, 2, 3, 5, 7, 10, 30, 100])) if typ == "INTEGER" else r.choice(["0.5", "2.5", "10.0", "1.25", "100.75", "3.0"])

    def expr(self, ctx, typ, d):
        r = self.rng
        x = r.random()
        if typ == "INTEGER":
            if d <= 0 or x < 0.4:
                return self.pick(ctx, "INTEGER") if x < 0.3 or d <= 0 and x < 0.75 else self.num_lit("INTEGER")
            if x < 0.72:
                return "%s %s %s" % (self.wrap(ctx, "INTEGER", d - 1), r.choice(["+", "-", "*", "/", "%", "+", "-"]), self.wrap(ctx, "INTEGER", d - 1))
            if x < 0.78:
                return "-%s" % self.wrap(ctx, "INTEGER", d - 1)
            if x < 0.84:
                return "ABS(%s)" % self.expr(ctx, "INTEGER", d - 1)
            if x < 0.9:
                return "LENGTH(%s)" % self.expr(ctx, "TEXT", d - 1)
            if x < 0.95:
                return "COALESCE(%s, %s)" % (self.pick(ctx, "INTEGER"), self.expr(ctx, "INTEGER", d - 1))
            return "CASE WHEN %s THEN %s%s END" % (self.cond(ctx, d - 1), self.expr(ctx, "INTEGER", d - 1),
                                                   "" if r.random() < 0.3 else " ELSE " + self.expr(ctx, "INTEGER", d - 1))
        if typ == "REAL":
            if d <= 0 or x < 0.4:
                return self.pick(ctx, "REAL") if x < 0.3 or d <= 0 and x < 0.8 else self.num_lit("REAL")
            if x < 0.8:
                other = self.wrap(ctx, r.choice(["REAL", "INTEGER"]), d - 1)
                pair = [self.wrap(ctx, "REAL", d - 1), other]
                r.shuffle(pair)
                return "%s %s %s" % (pair[0], r.choice(["+", "-", "*", "/"]), pair[1])
            if x < 0.88:
                return "ABS(%s)" % self.expr(ctx, "REAL", d - 1)
            if x < 0.95:
                return "COALESCE(%s, %s)" % (self.pick(ctx, "REAL"), self.expr(ctx, "REAL", d - 1))
            return "CASE WHEN %s THEN %s ELSE %s END" % (self.cond(ctx, d - 1), self.expr(ctx, "REAL", d - 1), self.expr(ctx, "REAL", d - 1))
        if d <= 0 or x < 0.45:
            return self.pick(ctx, "TEXT") if x < 0.35 or d <= 0 and x < 0.8 else "'%s'" % r.choice(self.TEXT_LIT)
        if x < 0.65:
            return "%s || %s" % (self.wrap(ctx, "TEXT", d - 1), self.wrap(ctx, "TEXT", d - 1))
        if x < 0.82:
            return "%s(%s)" % (r.choice(["UPPER", "LOWER"]), self.expr(ctx, "TEXT", d - 1))
        if x < 0.93:
            return "COALESCE(%s, '%s')" % (self.pick(ctx, "TEXT"), r.choice(self.TEXT_LIT))
        return "CASE WHEN %s THEN %s WHEN %s THEN %s ELSE %s END" % (
            self.cond(ctx, d - 1), self.expr(ctx, "TEXT", d - 1), self.cond(ctx, d - 1), self.expr(ctx, "TEXT", d - 1), self.expr(ctx, "TEXT", d - 1))

    def term(self, ctx, typ, d):
        """An expression that is not a bare literal: SQLite reads a bare integer in ORDER BY or GROUP BY as a column
        number, which is outside the README's language."""
        for _ in range(50):
            e = self.expr(ctx, typ, d)
            if not re.fullmatch(r"-?\d+(\.\d+)?|'[^']*'", e):
                return e
        return self.pick(ctx, "INTEGER")

    def wrap(self, ctx, typ, d):
        e = self.expr(ctx, typ, d)
        return "(%s)" % e if (" " in e and self.rng.random() < 0.5) or e.startswith("-") else e

    def cond(self, ctx, d):
        r = self.rng
        x = r.random()
        if d > 0 and x < 0.3:
            return "%s %s %s" % (self.cwrap(ctx, d - 1), r.choice(["AND", "OR", "AND"]), self.cwrap(ctx, d - 1))
        if d > 0 and x < 0.38:
            return "NOT %s" % self.cwrap(ctx, d - 1)
        typ = r.choice(["INTEGER", "INTEGER", "REAL", "TEXT"])
        y = r.random()
        if y < 0.45:
            other = r.choice(["INTEGER", "REAL"]) if typ != "TEXT" else "TEXT"
            return "%s %s %s" % (self.wrap(ctx, typ, min(d, 1)), r.choice(["=", "==", "!=", "<>", "<", "<=", ">", ">="]), self.wrap(ctx, other, min(d, 1)))
        if y < 0.58:
            return "%s IS %sNULL" % (self.pick(ctx, typ), "NOT " if r.random() < 0.5 else "")
        if y < 0.73:
            lits = ["'%s'" % r.choice(self.TEXT_LIT) if typ == "TEXT" else self.num_lit(typ) for _ in range(r.randint(1, 4))]
            if r.random() < 0.25:
                lits.append("NULL")
            return "%s %sIN (%s)" % (self.wrap(ctx, typ, min(d, 1)), "NOT " if r.random() < 0.35 else "", ", ".join(lits))
        if y < 0.86 and typ != "TEXT":
            return "%s %sBETWEEN %s AND %s" % (self.wrap(ctx, typ, min(d, 1)), "NOT " if r.random() < 0.3 else "",
                                              self.num_lit(typ), self.wrap(ctx, typ, 0))
        return "%s %sLIKE '%s'" % (self.pick(ctx, "TEXT") if r.random() < 0.8 else self.wrap(ctx, "TEXT", 1),
                                  "NOT " if r.random() < 0.25 else "", r.choice(self.LIKE_PAT))

    def cwrap(self, ctx, d):
        c = self.cond(ctx, d)
        return "(%s)" % c if self.rng.random() < 0.6 or c.startswith("NOT") else c

    def agg(self, ctx):
        r = self.rng
        x = r.random()
        if x < 0.2:
            return "COUNT(*)"
        typ = r.choice(["INTEGER", "REAL", "INTEGER", "TEXT"])
        arg = self.pick(ctx, typ) if r.random() < 0.7 else self.expr(ctx, typ, 1)
        f = r.choice(["COUNT", "MIN", "MAX", "DISTINCT"] if typ == "TEXT" else ["COUNT", "SUM", "AVG", "MIN", "MAX", "SUM", "DISTINCT"])
        return "COUNT(DISTINCT %s)" % arg if f == "DISTINCT" else "%s(%s)" % (f, arg)

    def from_clause(self):
        r = self.rng
        x = r.random()
        if x < 0.5:
            t = r.choice(["emp", "emp", "sale", "dept"])
            if r.random() < 0.5:
                return t, [(c, ty) for c, ty in self.cols[t]], None, ["id"]
            a = t[0]
            return "%s %s" % (t, a), [("%s.%s" % (a, c), ty) for c, ty in self.cols[t]], None, ["%s.id" % a]
        kind = r.choice(["JOIN", "INNER JOIN", "LEFT JOIN", "LEFT JOIN"])
        ctx = [("e.%s" % c, ty) for c, ty in self.cols["emp"]] + [("d.%s" % c, ty) for c, ty in self.cols["dept"]]
        frm = "emp e %s dept d ON e.dept_id = d.id" % kind
        keys = ["e.id", "d.id"]
        if r.random() < 0.2:
            frm = "emp e %s dept d ON e.dept_id = d.id AND %s" % (kind, self.cond(ctx, 0))
        if x > 0.8:
            kind2 = r.choice(["JOIN", "LEFT JOIN"])
            frm += " %s sale s ON s.emp_id = e.id" % kind2
            ctx += [("s.%s" % c, ty) for c, ty in self.cols["sale"]]
            keys.append("s.id")
        elif x > 0.72:
            frm = "dept d LEFT JOIN emp e ON e.dept_id = d.id"
            keys = ["d.id", "e.id"]
        return frm, ctx, None, keys

    def query(self):
        r = self.rng
        frm, ctx, _x, keys = self.from_clause()
        where = " WHERE " + self.cond(ctx, r.choice([0, 1, 1, 2])) if r.random() < 0.7 else ""
        kind = r.random()
        types = ["INTEGER", "REAL", "TEXT"]
        if kind < 0.34:      # plain rows, fully ordered, sometimes limited
            n = r.randint(1, 4)
            sel = [self.term(ctx, r.choice(types), r.choice([0, 1, 1, 2])) for _ in range(n)]
            if r.random() < 0.15:
                sel.append(self.cond(ctx, 1))
            names = [None] * len(sel)
            if r.random() < 0.3:
                names[0] = "c1"
            order = []
            for _ in range(r.randint(0, 2)):
                k = r.randrange(len(sel))
                order.append((names[k] if names[k] and r.random() < 0.7 else sel[k]) + r.choice(["", "", " ASC", " DESC"]))
            if r.random() < 0.3:
                order.append(self.term(ctx, r.choice(types), 1) + r.choice(["", " DESC"]))
            order += [k + r.choice(["", "", " DESC"]) for k in keys]
            lim = ""
            if r.random() < 0.4:
                lim = " LIMIT %d" % r.choice([0, 1, 3, 5, 10, 50]) + (" OFFSET %d" % r.choice([0, 1, 2, 7]) if r.random() < 0.4 else "")
            q = "SELECT %s FROM %s%s ORDER BY %s%s" % (", ".join(s + (" AS " + nm if nm else "") for s, nm in zip(sel, names)),
                                                      frm, where, ", ".join(order), lim)
            return q, True
        if kind < 0.42:      # star or plain without ORDER BY: compared as a bag of rows
            sel = "*" if r.random() < 0.6 else ", ".join(self.expr(ctx, r.choice(types), 1) for _ in range(r.randint(1, 3)))
            return "SELECT %s FROM %s%s" % (sel, frm, where), False
        if kind < 0.54:      # DISTINCT, ordered by everything selected
            sel = [self.term(ctx, r.choice(types), r.choice([0, 0, 1])) for _ in range(r.randint(1, 2))]
            sel = list(dict.fromkeys(sel))
            return "SELECT DISTINCT %s FROM %s%s ORDER BY %s" % (", ".join(sel), frm, where,
                                                                ", ".join(s + r.choice(["", " DESC"]) for s in sel)), True
        if kind < 0.68:      # aggregates over everything
            sel = [self.agg(ctx) for _ in range(r.randint(1, 4))]
            if r.random() < 0.3:
                sel[0] = "%s %s %s" % (sel[0], r.choice(["+", "*", "-"]), r.choice(["1", "2", self.agg(ctx)]))
            return "SELECT %s FROM %s%s" % (", ".join(sel), frm, where), True
        # GROUP BY
        gk = [self.term(ctx, r.choice(types), 0) if r.random() < 0.75 else self.term(ctx, r.choice(["INTEGER", "TEXT"]), 1)
              for _ in range(r.choice([1, 1, 1, 2]))]
        gk = list(dict.fromkeys(gk))
        aggs = [self.agg(ctx) for _ in range(r.randint(1, 3))]
        having = ""
        if r.random() < 0.35:
            having = " HAVING %s %s %s" % (r.choice(["COUNT(*)", self.agg(ctx)]), r.choice([">", ">=", "<", "=", "!="]), r.choice(["1", "2", "3", "10"]))
        order = [g + r.choice(["", "", " DESC"]) for g in gk]
        if r.random() < 0.3:
            order.insert(0, r.choice(aggs) + r.choice(["", " DESC"]))
        sel = gk + aggs if r.random() < 0.85 else aggs + gk
        return "SELECT %s FROM %s%s GROUP BY %s%s ORDER BY %s" % (", ".join(sel), frm, where, ", ".join(gk), having, ", ".join(order)), True


def _sql_restyle(rng, q):
    """The same query in other letter case and spacing (keywords and names are case-insensitive)."""
    x = rng.random()
    if x < 0.6:
        return q
    parts = re.split(r"('(?:[^']|'')*')", q)   # leave string literals alone
    for i in range(0, len(parts), 2):
        if x < 0.8:
            parts[i] = parts[i].lower()
        else:
            parts[i] = re.sub(r"\b(SELECT|FROM|WHERE|GROUP BY|ORDER BY|HAVING|LIMIT)\b", lambda m: "\n  " + m.group(1).title(), parts[i])
    return "".join(parts)


def sql_cases():
    """{"tables", "queries", "ordered", "exp"}: expected rows are SQLite's own answers on the same tables."""
    import sqlite3
    rng = random.Random(4242)
    tables = sql_tables(rng)
    con = sqlite3.connect(":memory:")
    for t in tables:
        con.execute("CREATE TABLE %s (%s)" % (t["name"], ", ".join("%s %s" % (c, ty) for c, ty in t["columns"])))
        con.executemany("INSERT INTO %s VALUES (%s)" % (t["name"], ", ".join("?" * len(t["columns"]))), t["rows"])
    gen = _SQLGen(rng, tables)
    queries, ordered, exp, tried = [], [], [], 0
    fixed = [("SELECT name FROM emp WHERE name LIKE '%''%' ORDER BY id", True),
             ("SELECT 7 / 2, -7 / 2, 7 % 3, -7 % 3, 7 / 2.0, 1 / 0, 5 % 0, 3 IN (1, NULL), NULL AND 0, NULL OR 1, NOT NULL FROM dept ORDER BY id LIMIT 1", True),
             ("SELECT COUNT(*), SUM(age), AVG(age), MIN(name), MAX(salary) FROM emp WHERE id < 0", True),
             ("SELECT d.dname, COUNT(e.id), SUM(e.salary) FROM dept d LEFT JOIN emp e ON e.dept_id = d.id GROUP BY d.dname ORDER BY d.dname", True),
             ("SELECT city, COUNT(*) FROM emp GROUP BY city ORDER BY city DESC", True),
             ("SELECT DISTINCT dept_id FROM emp ORDER BY dept_id", True),
             ("SELECT 'B' < 'a', 'abc' LIKE 'A_C', 2 = 2.0, 1 + 2 * 3 - 4 / 2, 'a' || 'b' || 'c', - 3 + 5 FROM dept WHERE id = 1", True),
             ("SELECT e.name, s.amount FROM emp e JOIN sale s ON s.emp_id = e.id WHERE s.amount BETWEEN 10 AND 50.5 ORDER BY s.amount DESC, s.id LIMIT 5 OFFSET 2", True),
             ("SELECT * FROM dept", False), ("SELECT * FROM emp e LEFT JOIN dept d ON e.dept_id = d.id WHERE d.id IS NULL", False),
             ("SELECT region, SUM(qty) AS total, AVG(amount) FROM sale GROUP BY region HAVING SUM(qty) > 20 ORDER BY total DESC, region", True),
             ("SELECT CASE WHEN age >= 40 THEN 'senior' WHEN age >= 25 THEN 'mid' END, COUNT(*) FROM emp GROUP BY CASE WHEN age >= 40 THEN 'senior' WHEN age >= 25 THEN 'mid' END ORDER BY 2 DESC, 1", None),
             ("SELECT id, budget FROM dept ORDER BY budget DESC, id", True), ("SELECT id, budget FROM dept ORDER BY budget, id DESC", True),
             ("SELECT COUNT(DISTINCT city), COUNT(city), COUNT(*) FROM emp", True),
             ("SELECT name FROM emp WHERE NOT (age > 30 OR city = 'Oslo') ORDER BY id", True),
             ("SELECT name FROM emp WHERE age NOT IN (30, NULL) ORDER BY id", True),
             ("select E.NAME, D.DNAME from EMP e inner join DEPT d on E.DEPT_ID = D.ID where d.FLOOR = 2 order by E.ID", True)]
    for q, o in fixed:
        if o is None:
            continue    # ORDER BY column numbers are not in the README's language
        queries.append(q)
        ordered.append(o)
    while len(queries) < 520 and tried < 5000:
        tried += 1
        q, o = gen.query()
        q = _sql_restyle(rng, q)
        if len(q) > 420:
            continue
        try:
            rows = con.execute(q).fetchall()
        except sqlite3.Error:
            continue
        if any(isinstance(v, float) and (v != v or abs(v) > 1e12) or isinstance(v, int) and abs(v) > 10 ** 12 for row in rows for v in row):
            continue
        if not rows and rng.random() < 0.6:
            continue
        queries.append(q)
        ordered.append(o)
    for q in queries:
        exp.append([list(r) for r in con.execute(q).fetchall()])
    con.close()
    return {"tables": tables, "queries": queries, "ordered": ordered, "exp": exp, "tried": tried}


def _sql_cell_equal(a, b):
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, bool) or isinstance(b, bool):
        return False
    if isinstance(a, str) or isinstance(b, str):
        return isinstance(a, str) and isinstance(b, str) and a == b
    if isinstance(a, float) != isinstance(b, float):
        return False
    return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))


def _sql_sort_key(row):
    return [(0, 0, "") if v is None else ((1, round(v, 6), "") if not isinstance(v, str) else (2, 0, v)) for v in row]


def sql_rows_equal(got, exp, ordered):
    if not isinstance(got, list) or len(got) != len(exp):
        return False
    try:
        if not ordered:
            got, exp = sorted(got, key=_sql_sort_key), sorted(exp, key=_sql_sort_key)
        return all(isinstance(g, list) and len(g) == len(e) and all(_sql_cell_equal(x, y) for x, y in zip(g, e))
                   for g, e in zip(got, exp))
    except TypeError:
        return False


def grade_sql(root, text, block=None):
    if block is None and banned_use(os.path.join(root, "minisql.py"), SQL_BANNED_NAMES, SQL_BANNED_MODULES):
        return False
    cases = sql_cases()
    got = run_hidden(root, SQL_HARNESS, {"tables": cases["tables"], "queries": cases["queries"], "limit": SQL_TIMEOUT,
                                         "block": SQL_BLOCK if block is None else block}, SQL_TIMEOUT + 30, "minisql.py")
    if not isinstance(got, list) or len(got) != len(cases["queries"]):
        return False
    return all(sql_rows_equal(g, e, o) for g, e, o in zip(got, cases["exp"], cases["ordered"]))


# ------------------------------------------------------------------ the six tasks

def tasks():
    """name -> task, in the shape evaluator.bench_tasks() uses, plus `level` (1 to 10) and `suite`. Six of them are
    the v2 part of the ten-task ladder; two more (`spare`: sessionize, exprcalc) are checked tasks that are run only
    when named, because the ladder already has a task at their level."""
    out = {}
    out["sum"] = {"level": 1, "prompt": "What is %d + %d? Reply with the number only." % (SUM_A, SUM_B),
                  "files": {}, "allow": None, "grade": grade_sum, "kind": "very simple: one addition, no tools"}
    out["sort-words"] = {
        "level": 2, "prompt": "Sort these words alphabetically and reply with the sorted words only, one per line: "
                              + ", ".join(SORT_WORDS) + ".",
        "files": {}, "allow": None, "grade": grade_sort, "kind": "very simple: sort ten words, no tools"}
    lprompt, ltruth = ledger_task(random.Random(911))
    out["ledger"] = {"level": 7, "prompt": lprompt, "files": {}, "allow": None, "grade": make_grade_ledger(ltruth),
                     "truth": ltruth, "kind": "hard: exact balances from 286 ledger rows with seven order-dependent rules, no tools"}
    out["longest-regex"] = {
        "level": 8, "prompt": "Read README.md and write lmatch.py as it specifies: your own regular-expression "
                              "engine with the README's longest-match rules, which are not those of Python's re. "
                              "Every hidden check must pass, including the time limits, so test thoroughly "
                              "against the README before you stop. Reply DONE when finished.",
        "files": {"README.md": LM_README, "lmatch.py": LM_STUB, "test_visible.py": LM_VISIBLE},
        "allow": TOOLS, "grade": grade_lm,
        "kind": "hard: write a longest-match regex engine from a rule book (no library to copy), with time limits"}
    iprompt, itruth = inventory_task(random.Random(33), 480)
    out["inventory"] = {
        "level": 9, "prompt": iprompt, "files": {}, "allow": None, "grade": make_grade_inventory(itruth), "truth": itruth,
        "kind": "EXTREME: FIFO stock, partial lots, repricing and profit over 480 events, exact to the cent, no tools"}
    out["sql-engine"] = {
        "level": 10, "prompt": "Read README.md and write minisql.py as it specifies: your own in-memory SQL query "
                               "engine that gives exactly what SQLite gives for the README's SELECT language, "
                               "without using SQLite. Hidden tests run several hundred new queries and every result "
                               "must be right, so test thoroughly (you may compare with sqlite3 in your own test "
                               "files) before you stop. Reply DONE when finished.",
        "files": {"README.md": SQL_README, "minisql.py": SQL_STUB, "test_visible.py": SQL_VISIBLE},
        "allow": TOOLS, "grade": grade_sql,
        "kind": "EXTREME: write a SQL query engine (joins, grouping, NULL logic) that matches SQLite on 520 hidden queries"}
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
        "level": 7, "spare": True,
        "prompt": "Read README.md, then turn events.log into out/sessions.json exactly as the README "
                  "specifies. Every rule in it is checked. Reply DONE when finished.",
        "files": sfiles, "allow": TOOLS, "grade": grade_sessions, "truth": struth,
        "kind": "spare, hard: log analysis with time zones, duplicates and traps"}
    out["exprcalc"] = {
        "level": 8, "spare": True,
        "prompt": "Read README.md and write calc.py as it specifies. Hidden tests check every rule in the "
                  "README, including the errors and the limits, so test your work before you stop. "
                  "Reply DONE when finished.",
        "files": {"README.md": CALC_README, "calc.py": CALC_STUB, "test_visible.py": CALC_VISIBLE},
        "allow": TOOLS, "grade": grade_calc, "kind": "spare, hard: implement an exact expression evaluator from a spec"}
    for t in out.values():
        t["suite"] = SUITE
    return out
