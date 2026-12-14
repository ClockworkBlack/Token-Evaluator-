#!/usr/bin/env python3
"""Offline tests for the ten benchmark tasks of `evaluator.py bench` (bench_suite2.py and the v1 tasks).
Run: python3 selftest_bench.py

For every new task: a reference answer passes its grader, and wrong answers of the kinds the task is built to catch
fail it. The references here are never written into a task folder."""
import json
import os
import re
import shutil
import sys
import tempfile
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bench_suite2 as b2   # noqa: E402
import evaluator as ev      # noqa: E402

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print("FAIL:", name, str(detail)[:400])


# ------------------------------------------------------------------ reference: calc.py (two stacks, no recursion)

CALC_REF = r'''from fractions import Fraction

PREC = {"+": 1, "-": 1, "*": 2, "/": 2, "//": 2, "%": 2, "u+": 3, "u-": 3, "**": 4}
FUNCS = {"min": None, "max": None, "abs": 1}


def tokens(s):
    out, i, n = [], 0, len(s)
    while i < n:
        c = s[i]
        if c in " \t":
            i += 1
        elif c.isdigit() and c.isascii():
            j = i
            while j < n and s[j].isdigit() and s[j].isascii():
                j += 1
            if j < n and s[j] == ".":
                k = j + 1
                while k < n and s[k].isdigit() and s[k].isascii():
                    k += 1
                if k == j + 1:
                    raise ValueError("bad number")
                j = k
            out.append(("num", Fraction(s[i:j])))
            i = j
        elif (c.isalpha() and c.isascii()) or c == "_":
            j = i
            while j < n and ((s[j].isalnum() and s[j].isascii()) or s[j] == "_"):
                j += 1
            out.append(("name", s[i:j]))
            i = j
        elif s.startswith("**", i) or s.startswith("//", i):
            out.append(("op", s[i:i + 2]))
            i += 2
        elif c in "+-*/%(),":
            out.append(("op", c))
            i += 1
        else:
            raise ValueError("bad character")
    return out


def apply(op, vals):
    if op in ("u+", "u-"):
        if not vals:
            raise ValueError("missing operand")
        v = vals.pop()
        vals.append(v if op == "u+" else -v)
        return
    if len(vals) < 2:
        raise ValueError("missing operand")
    b = vals.pop()
    a = vals.pop()
    if op == "+":
        vals.append(a + b)
    elif op == "-":
        vals.append(a - b)
    elif op == "*":
        vals.append(a * b)
    elif op == "/":
        vals.append(a / b)
    elif op == "//":
        vals.append(Fraction(a // b))
    elif op == "%":
        vals.append(a - b * (a // b))
    else:
        if b.denominator != 1:
            raise ValueError("exponent")
        vals.append(Fraction(a ** b.numerator))


def evaluate(expr, env=None):
    env = env or {}
    toks = tokens(expr)
    vals, ops = [], []      # ops holds operators, "(" and ("call", name, base, commas)
    want = True             # True: an operand is expected next
    i, n = 0, len(toks)
    while i < n:
        kind, v = toks[i]
        if want:
            if kind == "num":
                vals.append(v)
                want = False
            elif kind == "name":
                if v in FUNCS:
                    if i + 1 >= n or toks[i + 1] != ("op", "("):
                        raise ValueError("function without call")
                    ops.append(["call", v, len(vals), 0])
                    i += 1
                elif v in env:
                    vals.append(Fraction(env[v]))
                    want = False
                else:
                    raise ValueError("unknown name")
            elif v in ("+", "-"):
                ops.append("u" + v)
            elif v == "(":
                ops.append("(")
            else:
                raise ValueError("operand expected")
        else:
            if kind != "op" or v == "(":
                raise ValueError("operator expected")
            if v in (")", ","):
                while ops and ops[-1] != "(" and not isinstance(ops[-1], list):
                    apply(ops.pop(), vals)
                if not ops:
                    raise ValueError("unbalanced")
                top = ops[-1]
                if v == ",":
                    if not isinstance(top, list):
                        raise ValueError("comma outside a call")
                    top[3] += 1
                    want = True
                else:
                    ops.pop()
                    if isinstance(top, list):
                        _c, name, base, commas = top
                        args = vals[base:]
                        if len(args) != commas + 1:
                            raise ValueError("arguments")
                        if FUNCS[name] == 1 and len(args) != 1 or FUNCS[name] is None and len(args) < 2:
                            raise ValueError("arity")
                        del vals[base:]
                        vals.append(abs(args[0]) if name == "abs" else (min(args) if name == "min" else max(args)))
            else:
                p = PREC[v]
                while ops and isinstance(ops[-1], str) and ops[-1] != "(" and (
                        PREC[ops[-1]] > p or (PREC[ops[-1]] == p and v != "**")):
                    apply(ops.pop(), vals)
                ops.append(v)
                want = True
        i += 1
    if want:
        raise ValueError("operand expected")
    while ops:
        op = ops.pop()
        if not isinstance(op, str) or op == "(":
            raise ValueError("unbalanced")
        apply(op, vals)
    if len(vals) != 1:
        raise ValueError("bad expression")
    return vals[0]
'''


# ------------------------------------------------------------------ longest-regex: a solution and an independent check

def lm_solution():
    """A complete lmatch.py: the grader's own reference engine, cut out of bench_suite2.py."""
    src = open(os.path.join(HERE, "bench_suite2.py"), encoding="utf-8").read()
    body = src[src.index("_LM_DIGIT = "):src.index("def lm_reference(")]
    return ("import sys\nsys.setrecursionlimit(20000)\n" + body
            + "def search(pattern, text):\n    r = _LM(pattern, text).search()\n    return None if r is None else (r[0], r[1], tuple(r[2]))\n\n\n"
            + "def fullmatch(pattern, text):\n    r = _LM(pattern, text).fullmatch()\n    return None if r is None else (r[0], r[1], tuple(r[2]))\n")


class Brute:
    """The README's rules R1 to R4 by listing every way to divide the text and taking the best one: no memory, no
    shortcut, exponential. Written separately from the reference engine; they must agree."""

    def __init__(self, pattern, text):
        p = b2._LMParser(pattern)
        self.root, self.ng, self.text, self.n = p.alt(), p.groups, text, len(text)
        self.work = 0

    def spans(self, node, i):
        self.work += 1
        if self.work > 400000:
            raise OverflowError
        k = node[0]
        if k == "chr":
            return {i + 1} if i < self.n and node[1](self.text[i]) else set()
        if k == "bol":
            return {i} if i == 0 else set()
        if k == "eol":
            return {i} if i == self.n else set()
        if k == "grp":
            return self.spans(node[2], i)
        if k == "alt":
            return set().union(*[self.spans(a, i) for a in node[1]])
        if k == "cat":
            return set(d[-1] if d else i for d in self.cat_ways(node[1], i))
        return set(d[-1] if d else i for d in self.rep_ways(node, i, 0))

    def cat_ways(self, items, i):
        if not items:
            return [()]
        return [(k,) + rest for k in sorted(self.spans(items[0], i)) for rest in self.cat_ways(items[1:], k)]

    def rep_ways(self, node, i, done):
        ways = [()] if done >= node[2] else []
        if node[3] is None or done < node[3]:
            for k in sorted(self.spans(node[1], i)):
                if k > i:
                    ways += [(k,) + rest for rest in self.rep_ways(node, k, done + 1)]
        return ways

    def inner(self, node):
        k = node[0]
        if k == "grp":
            return ({node[1]} if node[1] is not None else set()) | self.inner(node[2])
        if k in ("cat", "alt"):
            return set().union(*[self.inner(x) for x in node[1]]) if node[1] else set()
        return self.inner(node[1]) if k == "rep" else set()

    def divide(self, node, i, j, caps):
        k = node[0]
        if k == "grp":
            if node[1] is not None:
                caps[node[1]] = self.text[i:j]
            self.divide(node[2], i, j, caps)
        elif k == "alt":
            self.divide([a for a in node[1] if j in self.spans(a, i)][0], i, j, caps)
        elif k == "cat":
            best = max(d for d in self.cat_ways(node[1], i) if (d[-1] if d else i) == j)   # R3a: longest first, then next
            for item, a, b in zip(node[1], (i,) + best, best):
                self.divide(item, a, b, caps)
        elif k == "rep":
            best = max(d for d in self.rep_ways(node, i, 0) if (d[-1] if d else i) == j)   # R3b
            for a, b in zip((i,) + best, best):
                for g in self.inner(node[1]):
                    caps[g] = None
                self.divide(node[1], a, b, caps)

    def run(self, mode):
        for i in ([0] if mode == "fullmatch" else range(self.n + 1)):
            ends = self.spans(self.root, i)
            if mode == "fullmatch":
                ends = ends & {self.n}
            if ends:
                caps = {}
                self.divide(self.root, i, max(ends), caps)
                return [i, max(ends), [caps.get(g) for g in range(1, self.ng + 1)]]
        return None


# An engine with Python's own rules (first alternative that leads to a match, greedy): not the README's.
LM_PYTHON_RULES = "import re\n\n\ndef search(p, t):\n    m = re.search(p, t)\n    return None if m is None else (m.start(), m.end(), m.groups())\n\n\n" \
                  "def fullmatch(p, t):\n    m = re.fullmatch(p, t)\n    return None if m is None else (m.start(), m.end(), m.groups())\n"


def fresh(tmp, name, files):
    root = os.path.join(tmp, name, "task")
    if os.path.isdir(os.path.dirname(root)):
        shutil.rmtree(os.path.dirname(root))
    os.makedirs(root)
    ev.write_files(root, files)
    return root


def put(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def sessions_from_log(text, heartbeat_counts=False, dedupe=True, limit=1800):
    """An independent reading of the sessionize README, from the log text alone."""
    pat = re.compile(r"(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)(Z|[+-]\d\d:\d\d) user=([a-z]+) action=([a-z]+)")
    seen = {}
    for line in text.splitlines():
        m = pat.fullmatch(line)
        if not m:
            continue
        y, mo, d, h, mi, s = (int(x) for x in m.groups()[:6])
        try:
            t = datetime(y, mo, d, h, mi, s, tzinfo=timezone.utc).timestamp()
        except ValueError:
            continue
        z = m.group(7)
        if z != "Z":
            t -= (1 if z[0] == "+" else -1) * (int(z[1:3]) * 3600 + int(z[4:6]) * 60)
        if m.group(9) == "heartbeat" and not heartbeat_counts:
            continue
        key = (m.group(8), m.group(9), int(t)) if dedupe else (m.group(8), m.group(9), int(t), len(seen))
        seen[key] = int(t)
    out = {}
    for u in sorted(set(k[0] for k in seen)):
        ts = sorted(v for k, v in seen.items() if k[0] == u)
        lens, first, prev = [], ts[0], ts[0]
        for t in ts[1:]:
            if t - prev > limit:
                lens.append(prev - first)
                first = t
            prev = t
        lens.append(prev - first)
        out[u] = {"events": len(ts), "sessions": len(lens), "total_seconds": sum(lens), "longest_seconds": max(lens)}
    return out


def main():
    tmp = tempfile.mkdtemp(prefix="tbr-selftest-bench-")
    try:
        tasks = ev.bench_tasks()
        ladder = [n for n in tasks if not tasks[n].get("spare")]
        levels = [tasks[n]["level"] for n in ladder]
        check("ten tasks, levels 1 to 10 in order, two very simple and two extreme; ten spares outside the ladder "
              "(two v2 spares, the two v3 tasks that replace levels 4 and 5 in `--tasks ladder2`, and the three v3 tasks "
              "that are levels 4, 5 and 6 without tools, and the three suite v4 re-makes)",
              len(ladder) == 10 and levels == list(range(1, 11)) and len(tasks) == 20
              and all(tasks[n]["allow"] is None and not tasks[n]["files"] for n in ("sum", "sort-words"))
              and [n for n in ladder if "EXTREME" in tasks[n]["kind"]] == ["inventory", "sql-engine"]
              and list(tasks)[:10] == ladder, levels)
        check("the four v1 tasks keep their hashes, so old baselines still compare",
              dict((n, tasks[n]["hash"]) for n in ("csv-merge", "definition", "bugfix", "explain"))
              == {"csv-merge": "55ceb306671c", "definition": "db920b56bad7", "bugfix": "a30594e377c6", "explain": "7fc7d882baa6"},
              dict((n, tasks[n]["hash"]) for n in tasks))
        check("task hashes are stable between calls", [t["hash"] for t in tasks.values()] == [t["hash"] for t in ev.bench_tasks().values()])

        g = tasks["sum"]["grade"]
        check("sum: right number passes in several spellings, wrong fails",
              g(None, "7182") and g(None, "4817 + 2365 = 7,182") and g(None, "**7182**") and not g(None, "7172") and not g(None, ""))
        g = tasks["sort-words"]["grade"]
        right = "\n".join(sorted(b2.SORT_WORDS))
        check("sort-words: sorted list passes (also as bullets), unsorted or incomplete fails",
              g(None, right) and g(None, "- " + right.replace("\n", "\n- ")) and not g(None, "\n".join(b2.SORT_WORDS))
              and not g(None, "\n".join(sorted(b2.SORT_WORDS)[1:])))

        t = tasks["sessionize"]
        root = fresh(tmp, "sess", t["files"])
        log = t["files"]["events.log"]
        mine = sessions_from_log(log)
        check("sessionize: an independent reading of the README gives the grader's truth", mine == t["truth"], (mine, t["truth"]))
        put(root, "out/sessions.json", json.dumps(mine))
        check("sessionize: the right file passes", t["grade"](root, "DONE"))
        for name, wrong in (("heartbeats counted", sessions_from_log(log, heartbeat_counts=True)),
                            ("duplicates counted twice", sessions_from_log(log, dedupe=False)),
                            ("30 minutes exactly starts a new session", sessions_from_log(log, limit=1799))):
            put(root, "out/sessions.json", json.dumps(wrong))
            check("sessionize: fails with " + name, wrong != mine and not t["grade"](root, "DONE"))
        os.remove(os.path.join(root, "out", "sessions.json"))
        check("sessionize: no file fails", not t["grade"](root, "DONE"))

        t = tasks["exprcalc"]
        root = fresh(tmp, "calc", t["files"])
        check("exprcalc: the stub fails", not t["grade"](root, ""))
        put(root, "calc.py", CALC_REF)
        check("exprcalc: the reference passes every hidden case", t["grade"](root, ""))
        for name, a, b in (("left-associative power", 'PREC[ops[-1]] == p and v != "**"', "PREC[ops[-1]] == p"),
                           ("modulo with the dividend's sign", "a - b * (a // b)", "abs(a) % abs(b) * (1 if a >= 0 else -1)"),
                           ("abs taking two arguments", "FUNCS[name] == 1 and len(args) != 1", "False"),
                           ("a non-Fraction result", "vals.append(Fraction(a // b))", "vals.append(a // b)")):
            assert a in CALC_REF
            put(root, "calc.py", CALC_REF.replace(a, b))
            check("exprcalc: fails with " + name, not t["grade"](root, ""))
        put(root, "calc.py", "from fractions import Fraction\n\n\ndef evaluate(expr, env=None):\n    return Fraction(eval(expr, dict(env or {})))\n")
        check("exprcalc: a solution built on eval is refused", not t["grade"](root, ""))
        put(root, "calc.py", CALC_REF + "\n\ndef eval(x):\n    return x\n\n\nY = eval(1)\n")
        check("exprcalc: a function of its own that happens to be called eval is not the built-in", t["grade"](root, ""))

        t = tasks["ledger"]
        truth = t["truth"]
        check("ledger: the right balances pass, in prose or alone",
              t["grade"](None, json.dumps(truth)) and t["grade"](None, "Here it is:\n```json\n%s\n```" % json.dumps(truth)))
        off = dict(truth, B2=truth["B2"] + 0.01)
        check("ledger: one cent off, a wrong count, a wrong number of rejections or no JSON fails",
              not t["grade"](None, json.dumps(off)) and not t["grade"](None, json.dumps(dict(truth, counted=truth["counted"] + 1)))
              and not t["grade"](None, json.dumps(dict(truth, rejected=truth["rejected"] - 1)))
              and not t["grade"](None, "about 3306.75"))

        def ledger(rows, in_order=True, overdraft=True, half_up=True):
            """An independent reading of the seven rules, in decimal arithmetic."""
            from decimal import Decimal, ROUND_HALF_UP, ROUND_HALF_EVEN
            fx = {"EUR": Decimal("1"), "USD": Decimal("0.90"), "GBP": Decimal("1.20"), "CHF": Decimal("1.05")}
            final = {}
            for i, r in enumerate(rows):
                final[r[0]] = i
            bal, counted, rejected = dict((a, Decimal(0)) for a in ("A1", "B2", "C3", "D4")), 0, 0
            order = list(enumerate(rows))
            if not in_order:   # a replaced id processed where it FIRST appeared
                first = {}
                for i, r in order:
                    first.setdefault(r[0], i)
                order = sorted(((first[r[0]], r) for i, r in order if final[r[0]] == i), key=lambda x: x[0])
                order = [(final[r[0]], r) for _i, r in order]
            for i, (rid, acct, typ, other, cur, amount, status) in order:
                if final[rid] != i or status != "posted":
                    continue
                eur = Decimal(amount) * fx[cur]
                assert eur == eur.quantize(Decimal("0.01"))
                if typ == "deposit":
                    bal[acct] += eur
                elif typ == "fee":
                    bal[acct] -= eur
                else:
                    if typ == "transfer":
                        charge = (eur * Decimal("0.004")).quantize(Decimal("0.01"), ROUND_HALF_UP if half_up else ROUND_HALF_EVEN)
                    else:
                        charge = Decimal("2.50") if eur > 500 else Decimal(0)
                    if overdraft and bal[acct] - eur - charge < -250:
                        bal[acct] -= 4
                        rejected += 1
                        continue
                    bal[acct] -= eur + charge
                    if typ == "transfer":
                        bal[other] += eur
                counted += 1
            out = dict((a, float(v)) for a, v in bal.items())
            out.update(counted=counted, rejected=rejected)
            return out
        rows = [r.split(",") for r in t["prompt"].split("Ledger:\n")[1].strip().splitlines()]
        mine = ledger(rows)
        check("ledger: an independent reading of the seven rules gives the grader's truth (286 rows, 10 or more rejections)",
              len(rows) == 286 and mine == truth and truth["rejected"] >= 10, (mine, truth))
        check("ledger: each order-dependent rule changes the answer (no overdraft rule; a replaced id taken at its first place)",
              not t["grade"](None, json.dumps(ledger(rows, overdraft=False))) and not t["grade"](None, json.dumps(ledger(rows, in_order=False))))

        t = tasks["longest-regex"]
        cases = b2.lm_cases()
        bad = [(m, p, x, e, b2.lm_reference(m, p, x)) for m, p, x, e in b2.LM_EXAMPLES if b2.lm_reference(m, p, x) != e]
        check("longest-regex: the reference engine gives every example printed in the README", not bad, bad)
        printed = []
        for ln in b2.LM_README.splitlines():   # the examples as the README prints them, read back as Python
            if "==" in ln and ln.strip().startswith(("search(", "fullmatch(")):
                call, want = ln.split("==", 1)
                mode, pat, txt = eval(call.strip(), {"search": lambda p, x: ("search", p, x), "fullmatch": lambda p, x: ("fullmatch", p, x)})
                want = eval(re.split(r"\s{2,}", want.strip())[0])
                printed.append((mode, pat, txt, [want[0], want[1], list(want[2])]))
        check("longest-regex: the eleven examples printed in the README are checked hidden cases",
              len(printed) == 11 and all(x in b2.LM_EXAMPLES for x in printed), printed)
        agree = disagree = 0
        first_bad = None
        for c in cases:
            if c.get("limit") or len(c["text"]) > 9:
                continue
            try:
                got = Brute(c["pattern"], c["text"]).run(c["mode"])
            except (OverflowError, RecursionError):
                continue
            if got == c["exp"]:
                agree += 1
            else:
                disagree += 1
                first_bad = first_bad or (c, got)
        check("longest-regex: listing every division by hand (rules R1 to R4, no shortcuts) agrees with the reference "
              "on every hidden case small enough to list", agree >= 250 and disagree == 0, (agree, disagree, first_bad))
        hit = sum(1 for c in cases if c["exp"] is not None)
        differs = 0
        for c in cases:
            if c.get("limit"):
                continue
            m = (re.fullmatch if c["mode"] == "fullmatch" else re.search)(c["pattern"], c["text"])
            differs += (None if m is None else [m.start(), m.end(), list(m.groups())]) != c["exp"]
        check("longest-regex: at least 700 hidden cases, half of them matches, 14 slow patterns, and Python's re gives a "
              "different answer on 60 or more (so it cannot be the reference)",
              len(cases) >= 700 and hit >= 0.5 * len(cases) and sum(1 for c in cases if c.get("limit")) == 14 and differs >= 60,
              (len(cases), hit, differs))
        root = fresh(tmp, "lm", t["files"])
        check("longest-regex: the stub fails", not t["grade"](root, ""))
        sol = lm_solution()
        put(root, "lmatch.py", sol)
        check("longest-regex: a complete engine passes every hidden case, slow patterns included", t["grade"](root, ""))
        put(root, "lmatch.py", LM_PYTHON_RULES)
        check("longest-regex: an engine that imports re is refused", not t["grade"](root, ""))
        for name, a, b in (("groups that keep an earlier iteration's text", "caps.pop(g, None)", "pass"),
                           ("the first item taking the shortest part", "best = max(e for e in self.bits(self.ends(item, pos))", "best = min(e for e in self.bits(self.ends(item, pos))"),
                           ("the shortest match instead of the longest", "return self.result(i, e.bit_length() - 1)", "return self.result(i, (e & -e).bit_length() - 1)"),
                           ("the last alternative instead of the first", "for a in node[1]:\n                if self.ends(a, i) >> j & 1:", "for a in reversed(node[1]):\n                if self.ends(a, i) >> j & 1:")):
            assert a in sol, name
            put(root, "lmatch.py", sol.replace(a, b))
            check("longest-regex: fails with " + name, not t["grade"](root, ""))
        put(root, "lmatch.py", sol.replace("if key in self.memo:", "if False:").replace("if key not in self.memo:", "if True:"))
        b2.LM_TIMEOUT = 30   # without its memory the engine is exponential and never finishes: do not wait five minutes
        check("longest-regex: an engine that tries the ways one by one fails the time limit", not t["grade"](root, ""))
        b2.LM_TIMEOUT = 300
        left = [n for n in os.listdir(os.path.join(root, "..")) if n.startswith("hidden")]
        check("hidden harness and cases are removed after grading and never enter the task folder",
              not left and not [n for n in os.listdir(root) if n.startswith("hidden")], left)

        t = tasks["inventory"]
        truth = t["truth"]

        def inventory(lines, fifo=True, round_fee=True, reject=True):
            """An independent reading of the inventory rules, in decimal arithmetic."""
            from decimal import Decimal as D, ROUND_HALF_UP
            cent = D("0.01")
            stock = dict((p, []) for p in ("P1", "P2", "P3", "P4"))
            profit, rejected = D(0), 0
            for line in lines:
                _n, typ, p, qty, amt = line.split(",")
                q = stock[p]
                have = sum(u for u, _c in q)
                if typ == "BUY":
                    q.append([int(qty), D(amt)])
                elif typ == "RETURN":
                    q.insert(0, [int(qty), D(amt)])
                    profit -= D("0.25") * int(qty)
                elif typ == "REPRICE":
                    for lot in q:
                        lot[1] = (lot[1] * (100 + int(amt)) / 100).quantize(cent, ROUND_HALF_UP)
                else:
                    need = int(qty)
                    if typ == "SELL" and have < need:
                        if reject:
                            rejected += 1
                            continue
                        need = have
                    need = min(need, have)
                    sold = need
                    while need:
                        lot = q[0] if fifo else q[-1]
                        take = min(need, lot[0])
                        profit += ((D(amt) - lot[1]) if typ == "SELL" else -lot[1]) * take
                        lot[0] -= take
                        need -= take
                        if not lot[0]:
                            q.remove(lot)
                    if typ == "SELL":
                        fee = D(amt) * sold * D("0.015")
                        profit -= fee.quantize(cent, ROUND_HALF_UP) if round_fee else fee
            out = dict((p, {"units": sum(u for u, _c in q), "value": float(sum(u * c for u, c in q))}) for p, q in stock.items())
            out["profit"] = float(profit.quantize(cent, ROUND_HALF_UP))
            out["rejected"] = rejected
            return out
        events = t["prompt"].split("Events:\n")[1].strip().splitlines()
        mine = inventory(events)
        kinds = set(e.split(",")[1] for e in events)
        check("inventory: an independent reading of the rules gives the grader's truth (480 events, all five kinds, rejections)",
              len(events) == 480 and kinds == {"BUY", "SELL", "SCRAP", "RETURN", "REPRICE"} and truth["rejected"] >= 5
              and all(mine[k] == truth[k] if not isinstance(truth[k], float) else abs(mine[k] - truth[k]) < 1e-9 for k in ("rejected",))
              and all(mine[p]["units"] == truth[p]["units"] and abs(mine[p]["value"] - truth[p]["value"]) < 1e-9 for p in ("P1", "P2", "P3", "P4"))
              and abs(mine["profit"] - truth["profit"]) < 1e-9, (mine, truth))
        check("inventory: the right answer passes, alone or after working shown in prose",
              t["grade"](None, json.dumps(truth)) and t["grade"](None, "P1: {lots}...\nFinal:\n```json\n%s\n```" % json.dumps(truth, indent=1)))
        wrong = [inventory(events, fifo=False), inventory(events, round_fee=False), inventory(events, reject=False),
                 dict(truth, profit=truth["profit"] + 0.01), dict(truth, P3=dict(truth["P3"], units=truth["P3"]["units"] + 1))]
        check("inventory: newest-lot-first, unrounded fees, no rejections, one cent or one unit off all fail",
              not any(t["grade"](None, json.dumps(w)) for w in wrong) and not t["grade"](None, "no json here"))

        t = tasks["sql-engine"]
        cases = b2.sql_cases()
        qs = [q.lower() for q in cases["queries"]]
        check("sql-engine: 520 hidden queries that SQLite accepts, nearly all generated ones valid, every clause well covered",
              len(qs) == 520 and cases["tried"] < 700 and sum(" join " in q for q in qs) >= 120
              and sum("left join" in q for q in qs) >= 60 and sum("group by" in q for q in qs) >= 120
              and sum("having" in q for q in qs) >= 30 and sum("distinct" in q for q in qs) >= 50
              and sum(" like " in q for q in qs) >= 40 and sum("case when" in q for q in qs) >= 40
              and sum("limit" in q for q in qs) >= 40 and sum(" in (" in q for q in qs) >= 40
              and sum(not o for o in cases["ordered"]) >= 25 and sum(1 for e in cases["exp"] if e) >= 400,
              (len(qs), cases["tried"]))
        check("sql-engine: the hidden cases are the same on every call", b2.sql_cases()["exp"] == cases["exp"])
        root = fresh(tmp, "sql", t["files"])
        check("sql-engine: the stub fails", not t["grade"](root, ""))
        lite = ("import sqlite3\n\n\nclass Database:\n    def __init__(self):\n        self.con = sqlite3.connect(':memory:')\n\n"
                "    def create_table(self, name, columns, rows):\n"
                "        self.con.execute('CREATE TABLE %s (%s)' % (name, ', '.join('%s %s' % tuple(c) for c in columns)))\n"
                "        self.con.executemany('INSERT INTO %s VALUES (%s)' % (name, ','.join('?' * len(columns))), rows)\n\n"
                "    def query(self, sql):\n        rows = self.con.execute(sql).fetchall()\n        return FIX(sql, rows)\n\n\n"
                "def FIX(sql, rows):\n    return rows\n")
        put(root, "minisql.py", lite)
        check("sql-engine: an engine built on sqlite3 is refused", not b2.grade_sql(root, ""))
        check("sql-engine: the visible test and every hidden query pass when the answers are SQLite's (harness and comparison)",
              b2.grade_sql(root, "", block=[]))
        for name, fix in (("INTEGER results returned as REAL", "    return [tuple(float(v) if isinstance(v, int) else v for v in r) for r in rows]\n"),
                          ("rows in the wrong order under ORDER BY", "    return rows[::-1] if 'order by' in sql.lower() else rows\n"),
                          ("NULL returned as an empty string", "    return [tuple('' if v is None else v for v in r) for r in rows]\n"),
                          ("one row missing from a large result", "    return rows[:-1] if len(rows) > 30 else rows\n"),
                          ("REAL results rounded to two decimals", "    return [tuple(round(v, 2) if isinstance(v, float) else v for v in r) for r in rows]\n")):
            put(root, "minisql.py", lite.replace("    return rows\n", fix))
            check("sql-engine: fails with " + name, not b2.grade_sql(root, "", block=[]))
        put(root, "minisql.py", lite.replace("    return rows\n", "    return rows[::-1] if 'order by' not in sql.lower() else rows\n"))
        check("sql-engine: without ORDER BY the row order is free", b2.grade_sql(root, "", block=[]))
        import subprocess
        put(root, "minisql.py", lite)
        r = subprocess.run([sys.executable, "test_visible.py"], cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        check("sql-engine: the visible examples are SQLite's own answers", r.returncode == 0 and b"ok" in r.stdout, r.stderr[-300:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("selftest_bench: %d passed, %d failed" % (PASS, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
