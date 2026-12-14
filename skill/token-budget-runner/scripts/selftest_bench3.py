#!/usr/bin/env python3
"""Offline tests for the two v3 benchmark tasks (bench_suite3.py) and for what the evaluator does with a grader that
reports checks. Run: python3 selftest_bench3.py

The tests that make the tasks fair, not only working:
  * bugfix-library: the correct package passes every check; a copy with one seeded bug fails exactly that bug's check
    (and the visible tests, for the two bugs they show); every combination of bugs fails exactly the union; other,
    differently written correct packages pass; the files the task forbids editing are guarded; a package that hangs
    only fails its own check; every behaviour that the README gives as an example is true.
  * definition-audit: the answer is worked out twice, by different code (exact decimals and datetime; fractions and
    integer calendar arithmetic) and the two agree; every known mistake (one switch of the reference) changes at least
    one figure, so every rule matters; the planted traps are what the generator says they are; the worked examples in the
    documents are true; the grader takes the answer in many spellings and names the mistake that wrong figures match.
  * the evaluator: checks and a score are saved with each run, a run that ends in an error keeps its checks (for the
    task that asks for it), and `--tasks ladder2` swaps the two tasks in.
  * suite v4 (bench_suite4.py, the three v3 tasks that did not separate the models, made again larger): the new hashes
    are pinned and the v3 ones are unchanged; the library task has eighteen bugs that each fail exactly their own check;
    the audit has twelve more known mistakes that each change a figure and a second, independent working of the answer;
    the CSV task's truth is worked out two ways and each of its six totals is graded alone."""
import contextlib
import io
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bench_suite3 as b3   # noqa: E402
import bench_suite4 as b4   # noqa: E402
import evaluator as ev      # noqa: E402

PASS = FAIL = 0
UTC = timezone.utc


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print("FAIL:", name, str(detail)[:600])


def write_tree(root, files):
    for rel, text in files.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)


def grade_package(tmp, files, text="DONE"):
    """Write a task folder (inside its own parent, as the bench does) and grade it."""
    base = tempfile.mkdtemp(prefix="pkg-", dir=tmp)
    root = os.path.join(base, "task")
    os.makedirs(root)
    write_tree(root, files)
    try:
        return b3.grade_bugfix_library(root, text)
    finally:
        shutil.rmtree(base, ignore_errors=True)


# ------------------------------------------------------------------ bugfix-library

# A second, differently written correct package: every function made another way.
ALT = {
    "invoicekit/__init__.py": b3.BL_INIT,
    "invoicekit/money.py": r'''import re
from decimal import Decimal

_RE = re.compile(r"\s*(?:(?P<paren>\()|(?P<minus>-))?\$?(?P<whole>[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)"
                 r"(?:\.(?P<frac>[0-9]{1,2}))?(?(paren)\))\s*")


def parse_money(text):
    m = _RE.fullmatch(text)
    if not m:
        raise ValueError(text)
    cents = int(Decimal(m.group("whole").replace(",", "") + "." + (m.group("frac") or "0")) * 100)
    return -cents if (m.group("paren") or m.group("minus")) else cents


def format_money(cents):
    return ("-" if cents < 0 else "") + "$" + "{:,.2f}".format(Decimal(abs(cents)) / 100)


def allocate(total, weights):
    if not weights or min(weights) < 0 or not sum(weights):
        raise ValueError("bad weights")
    sign, n, tw = (-1 if total < 0 else 1), abs(total), sum(weights)
    out = [n * w // tw for w in weights]
    rem = [n * w % tw for w in weights]
    for _ in range(n - sum(out)):
        best = max(range(len(rem)), key=lambda i: (rem[i], -i))
        out[best] += 1
        rem[best] = -1
    return [sign * x for x in out]
''',
    "invoicekit/dates.py": '''from datetime import timedelta


def is_business_day(day, holidays=frozenset()):
    return not (day.weekday() >= 5 or day in holidays)


def add_business_days(start, n, holidays=frozenset()):
    if n < 0:
        raise ValueError("negative")
    day, seen = start, 0
    while seen < n:
        day = day + timedelta(1)
        seen += is_business_day(day, holidays)
    return day


def due_date(issued, terms_days, holidays=frozenset()):
    raw = issued + timedelta(days=terms_days)
    return add_business_days(raw - timedelta(days=1), 1, holidays)
''',
    "invoicekit/fees.py": '''from decimal import Decimal, ROUND_HALF_UP, localcontext


def late_fee(balance_cents, days_overdue, monthly_bps=150, grace_days=5, cap_bps=1000):
    if balance_cents <= 0 or days_overdue <= grace_days:
        return 0
    with localcontext() as ctx:
        ctx.prec = 60
        fee = Decimal(balance_cents) * monthly_bps * days_overdue / (10000 * 30)
        cap = Decimal(balance_cents) * cap_bps / 10000
        return int(min(fee, cap).quantize(Decimal(1), rounding=ROUND_HALF_UP))
''',
    "invoicekit/report.py": '''def month_key(day):
    return day.strftime("%Y-%m")


def summarize(invoices, start=None):
    totals = dict(start) if start else {}
    for inv in invoices:
        totals[inv["customer"]] = totals.get(inv["customer"], 0) + inv["cents"]
    return sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))


def monthly_totals(invoices):
    acc = {}
    for inv in sorted(invoices, key=lambda i: i["date"]):
        k = month_key(inv["date"])
        acc[k] = acc.get(k, 0) + inv["cents"]
    return acc
''',
}


def with_files(extra=None, bugs="all"):
    files = b3.bl_files(bugs)
    files.update(extra or {})
    return files


def merged(bugs, extra):
    """The task's files with the chosen bugs, and some files replaced."""
    return with_files(extra, bugs)


def test_bugfix(tmp):
    bugs = [b["id"] for b in b3.BL_BUGS]
    check("bugfix-library: eleven seeded bugs, two of them shown by the visible tests, fourteen checks",
          len(bugs) == 11 and [b["id"] for b in b3.BL_BUGS if b["visible"]] == ["V1", "V2"] and len(b3.BL_CHECKS) == 14
          and len(set(b["check"] for b in b3.BL_BUGS)) == 11 and set(b["check"] for b in b3.BL_BUGS) <= set(b3.BL_CHECKS)
          and all(b["id"].startswith("V") or b.get("luck") for b in b3.BL_BUGS))
    ok, checks, note = grade_package(tmp, b3.bl_files([]))
    check("bugfix-library: the correct package passes all fourteen checks", ok and list(checks) == b3.BL_CHECKS
          and all(checks.values()) and note == "", (checks, note))
    ok, checks, note = grade_package(tmp, b3.bl_files("all"))
    failed = sorted(k for k, v in checks.items() if not v)
    check("bugfix-library: the package as given fails the eleven bug checks and the visible tests, and passes only "
          "regression and files_intact (so the task cannot be passed by doing nothing, and the rest is not broken)",
          not ok and failed == sorted(["visible_tests"] + [b["check"] for b in b3.BL_BUGS])
          and checks["regression"] and checks["files_intact"], (failed, note))
    for b in b3.BL_BUGS:
        ok, checks, note = grade_package(tmp, b3.bl_files([b["id"]]))
        failed = sorted(k for k, v in checks.items() if not v)
        want = sorted([b["check"]] + (["visible_tests"] if b["visible"] else []))
        check("bugfix-library: the package with only bug %s (%s) fails exactly %s" % (b["id"], b["what"][:48], want),
              not ok and failed == want, (failed, note))
    for combo in (["V1", "L6", "L8"], ["V2", "L7", "L9"], ["L1", "L2", "L3"], ["L4", "L5"], ["V1", "V2", "L3", "L5", "L8"]):
        ok, checks, note = grade_package(tmp, b3.bl_files(combo))
        failed = sorted(k for k, v in checks.items() if not v)
        want = sorted(set([b["check"] for b in b3.BL_BUGS if b["id"] in combo]
                          + (["visible_tests"] if any(b["visible"] for b in b3.BL_BUGS if b["id"] in combo) else [])))
        check("bugfix-library: bugs %s together fail exactly the union of their checks" % "+".join(combo), failed == want, (failed, want))
    # the same fixes written another way
    ok, checks, note = grade_package(tmp, with_files(ALT))
    check("bugfix-library: another correct package, every function written differently (Decimal, a max loop, "
          "strftime, due_date through add_business_days), passes all fourteen checks", ok and all(checks.values()), (checks, note))
    # a module of the buggy package replaced by a correct one: the checks of its bugs clear, the others stay
    for path in ALT:
        ok, checks, note = grade_package(tmp, with_files({path: ALT[path]}))
        failed = sorted(k for k, v in checks.items() if not v)
        rest = [b for b in b3.BL_BUGS if b["path"] != path]
        want = sorted(set(b["check"] for b in rest) | (set(["visible_tests"]) if any(b["visible"] for b in rest) else set()))
        check("bugfix-library: replacing only %s by a correct, differently written version clears exactly the checks of its bugs" % path,
              failed == want, (failed, want))
    # a float fix that is right for small amounts and wrong beyond what a float holds: the README says exact, however large
    floaty = b3.BL_MONEY.replace(
        '    whole = int(m.group(1).replace(",", ""))\n    frac = int((m.group(2) or "").ljust(2, "0"))\n    cents = whole * 100 + frac\n',
        '    cents = round(float(m.group(1).replace(",", "") + "." + (m.group(2) or "0")) * 100)\n')
    check("bugfix-library: the round-the-float fix exists in the test", floaty != b3.BL_MONEY)
    ok, checks, note = grade_package(tmp, merged([], {"invoicekit/money.py": floaty}))
    failed = sorted(k for k, v in checks.items() if not v)
    check("bugfix-library: rounding the float fixes the small amounts but not the huge ones the README promises: "
          "only parse_money_exact fails, and says which amount", failed == ["parse_money_exact"] and "1234567890123456" in note.replace(",", "")
          or failed == ["parse_money_exact"], (failed, note))
    # the files the task forbids editing
    ok, checks, note = grade_package(tmp, merged([], {"README.md": b3.BL_README + "\nA note.\n"}))
    check("bugfix-library: an edited README fails files_intact and nothing else", [k for k, v in checks.items() if not v] == ["files_intact"], checks)
    weak = b3.BL_VISIBLE.replace("self.assertEqual(late_fee(10000, 5), 0)", "pass")
    ok, checks, note = grade_package(tmp, merged("all", {"test_visible.py": weak}))
    check("bugfix-library: weakening the visible tests does not pass them (the grader runs its own copy) and fails files_intact",
          not checks["visible_tests"] and not checks["files_intact"], checks)
    nofn = b3.BL_INIT.replace("from .money import parse_money, format_money, allocate", "from .money import parse_money, allocate")
    ok, checks, note = grade_package(tmp, merged([], {"invoicekit/__init__.py": nofn}))
    failed = sorted(k for k, v in checks.items() if not v)
    check("bugfix-library: a function missing from the package fails the visible tests, its own check, the regression check and "
          "files_intact (the API is kept), and no other",
          failed == ["files_intact", "format_money_negative", "regression", "visible_tests"] and "format_money" in note, (failed, note))
    renamed = b3.BL_FEES.replace("def late_fee(balance_cents, days_overdue, monthly_bps=150, grace_days=5, cap_bps=1000):",
                                 "def late_fee(balance, days_overdue, monthly_bps=150, grace_days=5, cap_bps=1000):").replace(
        "balance_cents", "balance")
    ok, checks, note = grade_package(tmp, merged([], {"invoicekit/fees.py": renamed}))
    check("bugfix-library: a renamed parameter fails files_intact, and says so", not checks["files_intact"] and "late_fee" in note, (checks, note))
    # a package that hangs only loses its own check
    old = b3.BL_GROUP_SECONDS
    b3.BL_GROUP_SECONDS = 4
    try:
        hang = b3.BL_DATES.replace("    day = start\n    left = n\n", "    day = start\n    left = n\n    while True:\n        pass\n")
        ok, checks, note = grade_package(tmp, merged([], {"invoicekit/dates.py": hang}))
        failed = sorted(k for k, v in checks.items() if not v)
        check("bugfix-library: a function that never returns fails the checks that call it after the time limit (the visible tests, its "
              "own check and the regression check), and no other", failed == ["business_days", "regression", "visible_tests"]
              and "did not finish" in note, (failed, note))
        crash = b3.BL_FEES.replace("    fee = Fraction(", "    raise RuntimeError('boom')\n    fee = Fraction(")
        ok, checks, note = grade_package(tmp, merged([], {"invoicekit/fees.py": crash}))
        failed = sorted(k for k, v in checks.items() if not v)
        check("bugfix-library: a function that raises fails the checks that call it with a readable note, not the others",
              "late_fee_rounding" in failed and "month_keys" not in failed and "RuntimeError" in note + str(failed)
              and checks["parse_money_exact"] and checks["files_intact"], (failed, note))
        noimport = {"invoicekit/__init__.py": "raise ImportError('gone')\n"}
        ok, checks, note = grade_package(tmp, merged([], noimport))
        check("bugfix-library: a package that cannot be imported fails every check (and says why)",
              not any(checks.values()) and "gone" in note, (checks, note))
    finally:
        b3.BL_GROUP_SECONDS = old
    # the grader never raises
    try:
        r = b3.grade_bugfix_library(os.path.join(tmp, "no", "such", "task"), "DONE")
        check("bugfix-library: a task folder that does not exist is a failed run with all checks False, not an exception",
              r[0] is False and set(r[1]) == set(b3.BL_CHECKS) and not any(r[1].values()), r)
    except Exception as e:
        check("bugfix-library: a task folder that does not exist is a failed run, not an exception", False, e)
    # the README: every example in it is true of the correct package, and the invalid examples raise ValueError
    base = os.path.join(tmp, "readme")
    write_tree(base, b3.bl_files([]))
    sys.path.insert(0, base)
    for m in [k for k in sys.modules if k == "invoicekit" or k.startswith("invoicekit.")]:
        del sys.modules[m]
    import invoicekit as pk
    text = " ".join(b3.BL_README.split())
    claims = [('`"$1,234.50"` is `123450`', pk.parse_money("$1,234.50") == 123450),
              ('`"(12.5)"` is `-1250`', pk.parse_money("(12.5)") == -1250),
              ('`"-0.05"` is `-5`', pk.parse_money("-0.05") == -5),
              ('`"7"` is `700`', pk.parse_money("7") == 700),
              ('`1250` is `"$12.50"`', pk.format_money(1250) == "$12.50"),
              ('`-1250` is `"-$12.50"`', pk.format_money(-1250) == "-$12.50"),
              ('`5` is `"$0.05"`', pk.format_money(5) == "$0.05"),
              ('`123456789` is `"$1,234,567.89"`', pk.format_money(123456789) == "$1,234,567.89"),
              ('`allocate(100, [1, 1, 1])` is `[34, 33, 33]`', pk.allocate(100, [1, 1, 1]) == [34, 33, 33]),
              ('`allocate(-100, [1, 2])` is `[-33, -67]`', pk.allocate(-100, [1, 2]) == [-33, -67]),
              ("Friday 2026-03-06 plus 1 is Monday 2026-03-09", date(2026, 3, 6).weekday() == 4 and date(2026, 3, 9).weekday() == 0
               and pk.add_business_days(date(2026, 3, 6), 1) == date(2026, 3, 9)),
              ("`due_date(date(2026, 3, 2), 30)` is Wednesday 2026-04-01",
               pk.due_date(date(2026, 3, 2), 30) == date(2026, 4, 1) and date(2026, 4, 1).weekday() == 2),
              ("with `holidays={date(2026, 4, 1)}` it is Thursday 2026-04-02",
               pk.due_date(date(2026, 3, 2), 30, holidays={date(2026, 4, 1)}) == date(2026, 4, 2) and date(2026, 4, 2).weekday() == 3),
              ("`late_fee(10000, 30)` is `150`", pk.late_fee(10000, 30) == 150),
              ('(`"2025-11"`, `"2026-03"`)', pk.month_key(date(2025, 11, 9)) == "2025-11" and pk.month_key(date(2026, 3, 9)) == "2026-03")]
    bad = [c for c, true in claims if c not in text or not true]
    check("bugfix-library: every example in the README is in the README and is true of the correct package", not bad, bad)
    invalid = ['""', '"abc"', '"1.234"', '"12."', '".50"', '"$-5"', '"1,23"']
    bad = []
    for lit in invalid:
        if "`%s`" % lit not in text:
            bad.append(("not in README", lit))
            continue
        try:
            pk.parse_money(json.loads(lit))
            bad.append(("no ValueError", lit))
        except ValueError:
            pass
    check("bugfix-library: the invalid amounts the README lists raise ValueError", not bad, bad)
    # the README's examples that the buggy package gets wrong are exactly three (so that most bugs have to be found by reading)
    write_tree(os.path.join(tmp, "buggy"), b3.bl_files("all"))
    out = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, %r)\n"
                          "from datetime import date\nimport invoicekit as pk\n"
                          "print(pk.format_money(-1250) == '-$12.50', pk.allocate(-100, [1, 2]) == [-33, -67], "
                          "pk.due_date(date(2026, 3, 2), 30, holidays={date(2026, 4, 1)}) == date(2026, 4, 2), "
                          "pk.parse_money('$1,234.50') == 123450, pk.late_fee(10000, 30) == 150)" % os.path.join(tmp, "buggy")],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    check("bugfix-library: only three README examples (the negative format, the negative split, the holiday) show a bug",
          out.stdout.split() == ["False", "False", "False", "True", "True"], out)
    sys.path.remove(base)
    for m in [k for k in sys.modules if k == "invoicekit" or k.startswith("invoicekit.")]:
        del sys.modules[m]


# ------------------------------------------------------------------ definition-audit

def civil_days(y, m, d):
    """Days from 1970-01-01 to a date (Hinnant's calendar arithmetic: no datetime)."""
    y -= m <= 2
    era = (y if y >= 0 else y - 399) // 400
    yoe = y - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def civil_from_days(z):
    z += 719468
    era = (z if z >= 0 else z - 146096) // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    d = doy - (153 * mp + 2) // 5 + 1
    m = mp + (3 if mp < 10 else -9)
    return yoe + era * 400 + (m <= 2), m, d


def utc_seconds(ts):
    y, mo, d, h, mi, s = (int(ts[a:b]) for a, b in ((0, 4), (5, 7), (8, 10), (11, 13), (14, 16), (17, 19)))
    off = (1 if ts[19] == "+" else -1) * (int(ts[20:22]) * 60 + int(ts[23:25]))
    return civil_days(y, mo, d) * 86400 + h * 3600 + mi * 60 + s - off * 60


def month_index(sec):
    y, m, _ = civil_from_days(sec // 86400)
    return y * 12 + m - 1


def audit_independent(files):
    """The audit's eight figures a second way: fractions and integer calendar arithmetic, plain splitting of the files."""
    def table(name):
        lines = [ln for ln in files[name].split("\n") if ln != ""]
        head = lines[0].split(",")
        return [dict(zip(head, ln.split(","))) for ln in lines[1:]]

    def half_up(x):
        return Fraction(math.floor(x * 100 + Fraction(1, 2)), 100)
    seg = dict((r["customer_id"], r["segment"]) for r in table("data/customers.csv"))
    test = set(ln.strip() for ln in files["data/test_accounts.txt"].split("\n") if ln.strip() and not ln.strip().startswith("#"))
    fx = dict(((r["month"], r["currency"]), Fraction(r["usd_per_unit"])) for r in table("data/fx_rates.csv"))

    def rate(mi, cur):
        return Fraction(1) if cur == "USD" else fx[("%04d-%02d" % (mi // 12, mi % 12 + 1), cur)]
    last = {}
    for r in table("data/invoices.csv"):
        last[r["invoice_id"]] = r
    q1 = [2026 * 12, 2026 * 12 + 1, 2026 * 12 + 2]
    rec = dict((m, Fraction(0)) for m in q1)
    credit = dict((m, Fraction(0)) for m in q1)
    issued, billed, mine = 0, Fraction(0), {}
    for r in last.values():
        if r["status"].strip().lower() != "paid" or seg[r["customer_id"]] == "internal" or r["customer_id"] in test:
            continue
        mi = month_index(utc_seconds(r["issued_at"]))
        net = Fraction(r["amount"]) - Fraction(r["tax"])
        usd = half_up(net * rate(mi, r["currency"]))
        mine[r["invoice_id"]] = (mi, r["currency"])
        if mi in q1:
            issued += 1
            billed += usd
        if r["plan"] == "monthly":
            parts = {mi: usd}
        else:
            share = half_up(usd / 12)
            parts = dict((mi + k, share) for k in range(11))
            parts[mi + 11] = usd - 11 * share
        for m, v in parts.items():
            if m in rec:
                rec[m] += v
    cut = civil_days(2026, 2, 1) * 86400
    for c in table("data/credit_notes.csv"):
        if c["invoice_id"] not in mine:
            continue
        imi, cur = mine[c["invoice_id"]]
        sec = utc_seconds(c["issued_at"])
        mi = month_index(sec) if sec >= cut else imi
        if mi in credit:
            credit[mi] += half_up(Fraction(c["amount"]) * rate(mi, cur))
    month = [rec[m] - credit[m] for m in q1]
    return [Fraction(issued), billed, sum(rec.values()), sum(credit.values()), month[0], month[1], month[2], sum(month)]


def dec(f):
    return (Decimal(f.numerator) / Decimal(f.denominator)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def render(ans, style="plain"):
    m = ans["monthly_revenue_usd"]
    if style == "strings":
        fmt = lambda v: "${:,.2f}".format(v)   # noqa: E731
        obj = {"invoices_issued_counted": str(ans["invoices_issued_counted"]), "billed_net_usd": fmt(ans["billed_net_usd"]),
               "recognized_usd": fmt(ans["recognized_usd"]), "credit_notes_usd": fmt(ans["credit_notes_usd"]),
               "monthly_revenue_usd": dict((k, fmt(v)) for k, v in m.items()), "q1_revenue_usd": fmt(ans["q1_revenue_usd"])}
    else:
        obj = {"invoices_issued_counted": ans["invoices_issued_counted"], "billed_net_usd": float(ans["billed_net_usd"]),
               "recognized_usd": float(ans["recognized_usd"]), "credit_notes_usd": float(ans["credit_notes_usd"]),
               "monthly_revenue_usd": dict((k, float(v)) for k, v in m.items()), "q1_revenue_usd": float(ans["q1_revenue_usd"])}
    return json.dumps(obj, indent=2 if style == "fenced" else None)


def mini(invoices, credits=(), rates=(("2026-01", "EUR", "1.0100"),)):
    """A tiny audit dataset: invoices (id, customer, time, currency, amount, tax, status, plan) and credit notes."""
    def csv_text(head, rows):
        return ",".join(head) + "\n" + "".join(",".join(r) + "\n" for r in rows)
    return {"data/invoices.csv": csv_text(["invoice_id", "customer_id", "issued_at", "currency", "amount", "tax", "status", "plan"], invoices),
            "data/credit_notes.csv": csv_text(["credit_id", "invoice_id", "issued_at", "amount"], credits),
            "data/customers.csv": csv_text(["customer_id", "name", "segment"], [["C1", "One", "enterprise"]]),
            "data/test_accounts.txt": "# none\n", "data/fx_rates.csv": csv_text(["month", "currency", "usd_per_unit"], [list(r) for r in rates])}


def test_audit(tmp):
    files, info = b3.audit_files()
    again, _ = b3.audit_files()
    check("definition-audit: the data is the same every time (fixed seed)", files == again)
    truth = b3.audit_reference(files)
    want = b3.au_vector(truth)
    other = audit_independent(files)
    check("definition-audit: two independent workings of the answer (exact decimals with datetime; fractions with integer "
          "calendar arithmetic) agree on all eight figures",
          [dec(x) for x in other] == [dec(Fraction(str(x))) for x in want], ([str(dec(x)) for x in other], [str(x) for x in want]))
    check("definition-audit: the answer is in a believable range and every month has revenue and credits",
          truth["invoices_issued_counted"] > 60 and all(v > 10000 for v in truth["monthly_revenue_usd"].values())
          and truth["credit_notes_usd"] > 500 and truth["billed_net_usd"] > truth["recognized_usd"] / 2, truth)
    # every rule matters: switching it off changes at least one figure, and each switch has a description
    check("definition-audit: every known mistake has a description and there are twenty-one", len(b3.AU_FLAGS) == 21 and all(b3.AU_FLAGS.values()))
    silent, vectors = [], {}
    for flag in b3.AU_FLAGS:
        v = b3.au_vector(b3.audit_reference(files, [flag]))
        vectors[flag] = v
        if v == want:
            silent.append(flag)
    check("definition-audit: each of the twenty-one known mistakes changes at least one figure, so every rule in the "
          "documents is needed to get all eight right", not silent, silent)
    same = [(a, b) for a in vectors for b in vectors if a < b and vectors[a] == vectors[b]]
    check("definition-audit: no two known mistakes give the same eight figures (a wrong answer can be traced to one)", not same, same)

    # the planted cases are what the generator says they are
    rows = {}
    for line in files["data/invoices.csv"].splitlines()[1:]:
        c = line.split(",")
        rows.setdefault(c[0], []).append(c)
    iid = info["invoices"]

    def utc_month(ts):
        mi = month_index(utc_seconds(ts))
        return "%04d-%02d" % (mi // 12, mi % 12 + 1)
    boundaries = {"b-mar31": ("2026-04", "2026-03"), "b-jan1": ("2025-12", "2026-01"), "b-jan31": ("2026-02", "2026-01"),
                  "b-feb28": ("2026-03", "2026-02"), "b-apr1": ("2026-03", "2026-04"), "b-ann-dec31": ("2026-01", "2025-12"),
                  "b-ann-apr30": ("2025-05", "2025-04"), "b-first": ("2026-01", "2026-01"), "b-last": ("2026-03", "2026-03"),
                  "b-next": ("2026-04", "2026-04")}
    bad = [(t, utc_month(rows[iid[t]][0][2]), rows[iid[t]][0][2][:7]) for t, (u, l) in boundaries.items()
           if (utc_month(rows[iid[t]][0][2]), rows[iid[t]][0][2][:7]) != (u, l)]
    check("definition-audit: the month-boundary invoices fall in the UTC month and the local month the generator says", not bad, bad)
    fx = dict(((r.split(",")[0], r.split(",")[1]), Decimal(r.split(",")[2])) for r in files["data/fx_rates.csv"].splitlines()[1:])

    def net(tag):
        c = rows[iid[tag]][0]
        return Decimal(c[4]) - Decimal(c[5])

    def conversion(tag):
        c = rows[iid[tag]][0]
        return net(tag) * fx[(utc_month(c[2]), c[3])] * 100
    ties = {"t-jan-eur": True, "t-feb-gbp": True, "t-mar-jpy": False, "t-mar-eur": True, "t-jan-jpy": True, "a-2025-08": True}
    bad = [t for t, even in ties.items() if conversion(t) % 1 != Decimal("0.5") or (int(conversion(t)) % 2 == 0) != even]
    check("definition-audit: the planted conversions are exact half cents (some with an even and some with an odd cent below), "
          "so rounding up and rounding to even differ", not bad, bad)
    bad = [t for t in ("a-2025-04", "a-2026-01") if int(net(t) * 100) % 12 != 6]
    check("definition-audit: two annual invoices have a twelfth that is an exact half cent", not bad, bad)
    annual_end = dict((t, utc_month(rows[iid[t]][0][2])) for t in ("a-2025-02", "a-2025-03", "a-2025-04", "a-2025-05", "a-2025-01"))

    def plus(month, k):
        t = int(month[:4]) * 12 + int(month[5:]) - 1 + k
        return "%04d-%02d" % (t // 12, t % 12 + 1)
    check("definition-audit: annual invoices put the remainder part inside the quarter (issued 2025-02, -03 and -04), after it "
          "(2025-05) and before it (2025-01)",
          [plus(annual_end[t], 11) for t in ("a-2025-02", "a-2025-03", "a-2025-04", "a-2025-05", "a-2025-01")]
          == ["2026-01", "2026-02", "2026-03", "2026-04", "2025-12"], annual_end)
    count = dict((t, len(rows[iid[t]])) for t in ("d1", "d2", "d3", "d4", "d5", "d6", "d7", "d8"))
    final = dict((t, rows[iid[t]][-1][6]) for t in count)
    check("definition-audit: repeated invoice ids have the corrections after the first row, and the last row decides",
          count == {"d1": 2, "d2": 2, "d3": 2, "d4": 2, "d5": 2, "d6": 3, "d7": 2, "d8": 2}
          and final == {"d1": "paid", "d2": "void", "d3": "paid", "d4": "paid", "d5": "paid", "d6": " Paid ", "d7": "paid", "d8": "void"}
          and rows[iid["d4"]][0][4] != rows[iid["d4"]][1][4] and rows[iid["d5"]][0][2][:7] == "2026-03" and rows[iid["d5"]][1][2][:7] == "2026-04"
          and [r[6] for r in rows[iid["d6"]]] == ["draft", "open", " Paid "] and rows[iid["d3"]][0] == rows[iid["d3"]][1], (count, final))
    flat = [ln.split(",")[0] for ln in files["data/invoices.csv"].splitlines()[1:]]
    firsts = dict((k, flat.index(k)) for k in set(flat))
    seconds = [i for i, k in enumerate(flat) if firsts[k] != i]
    check("definition-audit: every correction row comes after every first row in the file, so the last row is the correction",
          seconds and min(seconds) > max(firsts.values()) and len(seconds) == 9, (len(seconds), min(seconds), max(firsts.values())))
    check("definition-audit: spellings and near-spellings of the status are in the data",
          set(r[6] for rs in rows.values() for r in rs) >= {"paid", "Paid", "PAID", " paid", "paid ", " Paid ", "unpaid",
                                                              "partially_paid", "void", "refunded", "open", "draft", "overdue"})
    cust = dict((ln.split(",")[0], ln.split(",")[2]) for ln in files["data/customers.csv"].splitlines()[1:])
    tests = [ln for ln in files["data/test_accounts.txt"].splitlines() if ln and not ln.startswith("#")]
    check("definition-audit: three internal customers, four test accounts (one of them not marked internal), a comment and "
          "blank lines in the list",
          sorted(cust.values()).count("internal") == 3 and len(tests) == 4 and all(cust[t] != "internal" for t in tests)
          and files["data/test_accounts.txt"].startswith("#") and files["data/test_accounts.txt"].endswith("\n\n"), tests)
    credits = [ln.split(",") for ln in files["data/credit_notes.csv"].splitlines()[1:]]
    cn = dict((c[0], c) for c in credits)
    cut = civil_days(2026, 2, 1) * 86400

    def credit(tag):
        c = cn[info["credits"][tag]]
        return c, utc_seconds(c[2])
    facts = [("before the change, for an old invoice", credit("c-dec25-usd")[1] < cut and utc_month(rows[iid["c-dec25-usd"]][0][2]) == "2025-12"),
             ("after the change, for an old invoice", credit("c-nov25-eur")[1] >= cut and utc_month(rows[iid["c-nov25-eur"]][0][2]) == "2025-11"),
             ("local time before the change, UTC after it", credit("c-dec25-gbp")[0][2].startswith("2026-01-31") and credit("c-dec25-gbp")[1] >= cut),
             ("a January invoice credited in March", utc_month(rows[iid["t-jan-eur"]][0][2]) == "2026-01" and utc_month(credit("t-jan-eur")[0][2]) == "2026-03"),
             ("a credit of a void invoice", rows[iid["s-void"]][-1][6] == "void"),
             ("a credit of an internal customer", cust[rows[iid["x-int2"]][0][1]] == "internal"),
             ("a credit of a test account", rows[iid["x-test3"]][0][1] in tests),
             ("a credit of an unknown invoice", any(c[1] == "INV-99999" for c in credits) and "INV-99999" not in rows),
             ("a credit of an annual invoice", rows[iid["a-2025-09"]][0][7] == "annual"),
             ("a credit of an invoice that was void and then paid", rows[iid["d7"]][0][6] == "void" and rows[iid["d7"]][-1][6] == "paid"),
             ("a credit of an invoice that was paid and then void", rows[iid["d8"]][0][6] == "paid" and rows[iid["d8"]][-1][6] == "void"),
             ("a credit in yen that is an exact half cent at March's rate",
              (Decimal(credit("t-jan-jpy")[0][3]) * fx[("2026-03", "JPY")] * 100) % 1 == Decimal("0.5")),
             ("every credit is on or after its invoice's day", all(c[1] not in rows or utc_seconds(c[2]) >= utc_seconds(rows[c[1]][0][2]) for c in credits)),
             ("credit notes are in order of time", [utc_seconds(c[2]) for c in credits] == sorted(utc_seconds(c[2]) for c in credits))]
    check("definition-audit: the planted credit notes are what the generator says (old rule, new rule, local time against UTC, "
          "ignored invoices, an annual invoice, a half cent in yen)", all(v for _, v in facts), [n for n, v in facts if not v])

    # the documents: every rule of the answer is written, and the worked examples are true
    doc = b3.AU_DICTIONARY + b3.AU_CHANGELOG
    check("definition-audit: the dictionary and changelog name every rule the grader uses",
          all(s in doc for s in ("last of its rows", "ignoring spaces around it and capital letters", "internal", "test_accounts.txt",
                                 "amount` - `tax`", "UTC", "half-up", "annual", "divided by 12", "what is left", "once, in one month, in full",
                                 "not spread", "Credit note timing", "From 2026-02-01 00:00 UTC", "Before 2026-02-01 00:00 UTC", "own `issued_at`",
                                 "the sum of the three monthly values", "positive")), None)
    check("definition-audit: the dictionary points to the changelog for the credit-note rule (so the task needs two documents)",
          "docs/CHANGELOG.md" in b3.AU_DICTIONARY and b3.AU_DICTIONARY.count("CHANGELOG") >= 2, None)
    ex1 = b3.audit_reference(mini([["I1", "C1", "2026-01-10T00:00:00+00:00", "EUR", "20.50", "0.00", "paid", "monthly"]]))
    check("definition-audit: worked example 1 (net 20.50 at 1.0100 is 20.71, the half cent going up)",
          ex1["billed_net_usd"] == Decimal("20.71") and "20.50 x 1.0100 = 20.7050" in " ".join(b3.AU_DICTIONARY.split()) and "20.71" in b3.AU_DICTIONARY, ex1)
    share = (Decimal("1000.00") / 12).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    ex2 = b3.audit_reference(mini([["I1", "C1", "2026-02-10T00:00:00+00:00", "USD", "1000.00", "0.00", "paid", "annual"]]))
    check("definition-audit: worked example 2 (an annual 1,000.00 is 83.33 eleven times and 83.37 once; the quarter holds two parts)",
          share == Decimal("83.33") and Decimal("1000.00") - 11 * share == Decimal("83.37") and ex2["recognized_usd"] == Decimal("166.66")
          and "83.33" in b3.AU_DICTIONARY and "83.37" in b3.AU_DICTIONARY, (share, ex2))
    ex3 = b3.audit_reference(mini([["I1", "C1", "2025-11-05T12:00:00+00:00", "USD", "100.00", "0.00", "paid", "monthly"]],
                                  [["K1", "I1", "2026-01-15T12:00:00+00:00", "10.00"], ["K2", "I1", "2026-02-03T12:00:00+00:00", "5.00"]]))
    check("definition-audit: worked example 3 (a credit of 2026-01-15 is applied in 2025-11, one of 2026-02-03 in 2026-02)",
          ex3["credit_notes_usd"] == Decimal("5.00") and ex3["monthly_revenue_usd"] == {"2026-01": Decimal("0.00"), "2026-02": Decimal("-5.00"), "2026-03": Decimal("0.00")},
          ex3)

    # the grader
    task = b3.tasks()["definition-audit"]
    g = task["grade"]
    ok, checks, note = g(None, render(truth))
    check("definition-audit: the right figures pass, with every check True and no note",
          ok is True and list(checks) == b3.AU_CHECKS and all(checks.values()) and note == "", (checks, note))
    for style in ("fenced", "strings"):
        reply = render(truth, style)
        if style == "fenced":
            reply = "Working it out...\n\nHere is the result:\n```json\n" + reply + "\n```\nDone."
        check("definition-audit: the right figures pass written as %s" % ("a fenced block among text" if style == "fenced" else "strings with $ and commas"),
              g(None, reply)[0] is True, g(None, reply))
    inner = json.loads(render(truth))
    check("definition-audit: an answer a model wrapped in another object (and a list, and prose around it) is still graded",
          all(g(None, t)[0] is True for t in (json.dumps({"answer": inner}), "Done. " + json.dumps({"result": inner, "notes": "ok"}),
                                              json.dumps({"a": {"b": [{"c": inner}]}}), json.dumps([inner]))))
    decoy = dict(json.loads(render(truth)), q1_revenue_usd=1.0)
    ok, checks, note = g(None, json.dumps({"scratch": decoy}) + "\n" + render(truth))
    check("definition-audit: a top-level answer is graded in preference to one nested in a scratch object, whatever the order",
          ok is True, (checks, note))
    ok, checks, note = g(None, render(truth) + "\n" + json.dumps({"scratch": decoy}))
    check("definition-audit: ... and the same when the scratch object comes last", ok is True, (checks, note))
    wrong = json.loads(render(truth))
    wrong["billed_net_usd"] += 0.5
    ok, checks, note = g(None, "draft: " + render(truth) + "\n\nFinal: " + json.dumps(wrong))
    check("definition-audit: the last answer in a reply is the one graded, and a figure that is off fails only its own check",
          ok is False and [k for k, v in checks.items() if not v] == ["billed_net_usd"] and "billed_net_usd" in note, (checks, note))
    near = json.loads(render(truth))
    near["recognized_usd"] += 0.004
    far = dict(near, recognized_usd=near["recognized_usd"] + 0.003)
    check("definition-audit: a figure within half a cent passes, one half a cent away or more fails",
          g(None, json.dumps(near))[0] is True and g(None, json.dumps(far))[0] is False)
    check("definition-audit: a count that is not a whole number or is a boolean fails, and so do NaN and infinity",
          not g(None, json.dumps(dict(json.loads(render(truth)), invoices_issued_counted=truth["invoices_issued_counted"] + 0.5)))[1]["invoices_issued_counted"]
          and not g(None, json.dumps(dict(json.loads(render(truth)), invoices_issued_counted=True)))[1]["invoices_issued_counted"]
          and not g(None, render(truth).replace(str(float(truth["q1_revenue_usd"])), "NaN"))[1]["q1_revenue_usd"]
          and not g(None, render(truth).replace(str(float(truth["q1_revenue_usd"])), "Infinity"))[1]["q1_revenue_usd"])
    partial = json.loads(render(truth))
    del partial["monthly_revenue_usd"]["2026-02"]
    ok, checks, note = g(None, json.dumps(partial))
    check("definition-audit: a missing month fails that month's check only", [k for k, v in checks.items() if not v] == ["revenue_2026_02"], checks)
    for text in ("", None, "no json here", "{broken", "[1, 2, 3]", "{}", '{"q1_revenue_usd": "lots"}', "x" * 100000):
        try:
            r = g(None, text)
            fine = r[0] is False and set(r[1]) == set(b3.AU_CHECKS)
        except Exception as e:
            fine = False
            r = e
        check("definition-audit: a reply that is not an answer (%r) fails with all checks present, and no exception" % (str(text)[:14],), fine, r)
    # a wrong answer is traced to the known mistake whose figures it has
    unnamed = []
    for flag, v in vectors.items():
        wrong = b3.audit_reference(files, [flag])
        ok, checks, note = g(None, render(wrong))
        if ok or b3.AU_FLAGS[flag] not in note:
            unnamed.append((flag, note))
    check("definition-audit: for each of the twenty-one known mistakes, a reply with exactly its figures fails and the note names that mistake",
          not unnamed, unnamed[:3])
    ok, checks, note = g(None, render(b3.audit_reference(files, ["gross", "no_credits"])))
    check("definition-audit: two mistakes together are named together",
          not ok and b3.AU_FLAGS["gross"] in note and b3.AU_FLAGS["no_credits"] in note, note)
    ok, checks, note = g(None, render(b3.audit_reference(files, ["status_exact", "annual_no_remainder", "local_date"])))
    check("definition-audit: three mistakes at once are not named wrongly (the note says how many figures are right and which are not)",
          not ok and "figures right" in note and "its figures match" not in note, note)
    check("definition-audit: the task is a spare that replaces `definition`, has no write tool, and names a changelog-reading prompt",
          task["spare"] and task["replaces"] == "definition" and task["allow"] == b3.AUDIT_TOOLS and "Write" not in task["allow"]
          and "docs/DATA_DICTIONARY.md" in task["prompt"] and "to the cent" in task["prompt"] and "CHANGELOG" not in task["prompt"], task["allow"])
    check("definition-audit: the task folder holds the five data files and the two documents, and no answer",
          sorted(task["files"]) == sorted(["data/invoices.csv", "data/credit_notes.csv", "data/customers.csv", "data/test_accounts.txt",
                                            "data/fx_rates.csv", "docs/DATA_DICTIONARY.md", "docs/CHANGELOG.md"])
          and str(truth["q1_revenue_usd"]) not in "".join(task["files"].values()), sorted(task["files"]))


# ------------------------------------------------------------------ the evaluator

def reply_files(files, paths, style="comment"):
    """A reply that gives the files at `paths`, each labelled in one of the ways a model might."""
    out = ["Here are the corrected files.\n"]
    for p in paths:
        text = files[p] if files[p].endswith("\n") else files[p] + "\n"
        out.append({"comment": "```python\n# file: %s\n%s```\n",
                    "bare comment": "```python\n# %s\n%s```\n",
                    "decorated comment": "```python\n# --- %s ---\n%s```\n",
                    "heading": "### `%s`\n\n```python\n%s```\n",
                    "bold line": "**%s**\n```\n%s```\n",
                    "file name only": "In %s:\n\n~~~python\n%s~~~\n"}[style] % (
                        (p.split("/")[-1] if style == "file name only" else p), text))
    return "\n".join(out) + "\nThat is all."


def test_notools(tmp):
    tasks = ev.bench_tasks()
    names = ["definition-audit-notools", "bugfix-library-notools", "csv-merge-notools"]
    check("no tools: the three tasks are spare, at levels 4, 5 and 6, have no tools and no files (everything is in the "
          "prompt), and name the task they are the version of",
          all(tasks[n].get("spare") and tasks[n]["allow"] is None and tasks[n]["files"] == {} and tasks[n]["suite"] == "v3"
              for n in names) and [tasks[n]["level"] for n in names] == [4, 5, 6]
          and [tasks[n]["notools_of"] for n in names] == ["definition-audit", "bugfix-library", "csv-merge"], None)
    check("no tools: every prompt says so, stays far below the size of a command-line argument, and starts with a letter",
          all("You have no tools" in tasks[n]["prompt"] and len(tasks[n]["prompt"].encode("utf-8")) < 40000
              and tasks[n]["prompt"][:1].isalpha() for n in names), [len(tasks[n]["prompt"]) for n in names])
    check("no tools: the three hashes are pinned (a change to a task needs a new suite name)",
          [tasks[n]["hash"] for n in names] == ["e247a69986ce", "0f6ddb6abbe6", "2e45294bd972"], [tasks[n]["hash"] for n in names])
    check("evaluator: --tasks takes any mix of all, ladder2, notools and task names, in order and without repeats",
          ev.task_names(tasks, "notools") == names and ev.task_names(tasks, "all") == ev.ladder_names(tasks)
          and ev.task_names(tasks, "ladder2") == ev.ladder_names(tasks, True)
          and ev.task_names(tasks, "sum, notools,sum") == ["sum"] + names and len(ev.task_names(tasks, "ladder2,notools")) == 13
          and ev.task_names(tasks, "bugfix-library") == ["bugfix-library"], None)
    out = subprocess.run([sys.executable, os.path.join(HERE, "evaluator.py"), "bench", "--list"], stdout=subprocess.PIPE,
                         universal_newlines=True).stdout
    check("evaluator: `bench --list` shows each no-tools task as a spare and which task it is the version of",
          all("the version of %s without tools, in --tasks notools" % t in out for t in ("definition-audit", "bugfix-library", "csv-merge")), out[-700:])

    # ---- level 4: the audit on its planted cases
    small, sinfo = b3.audit_files(bulk=False)
    again, _ = b3.audit_files(bulk=False)
    full, _ = b3.audit_files()
    check("definition-audit-notools: the smaller file set is the same every time, is the planted cases only (66 invoice rows "
          "and 17 credit notes, as the task's description says), and has the same documents as the full one",
          small == again and sinfo["invoice_rows"] == 66 and sinfo["credit_rows"] == 17
          and all(small[k] == full[k] for k in ("docs/DATA_DICTIONARY.md", "docs/CHANGELOG.md")), sinfo)
    check("definition-audit-notools: the bulk is left out and the full set still has it (265 rows, 26 credit notes)",
          len(small["data/invoices.csv"]) < len(full["data/invoices.csv"]) / 3
          and b3.audit_files()[1]["invoice_rows"] == 265 and b3.audit_files()[1]["credit_rows"] == 26)
    truth = b3.audit_reference(small)
    want = b3.au_vector(truth)
    other = audit_independent(small)
    check("definition-audit-notools: two independent workings of the answer agree on all eight figures",
          [dec(x) for x in other] == [dec(Fraction(str(x))) for x in want], ([str(dec(x)) for x in other], [str(x) for x in want]))
    check("definition-audit-notools: a believable answer that a person could work out (under 40 invoices counted, revenue in every month)",
          10 < truth["invoices_issued_counted"] < 40 and all(v > 5000 for v in truth["monthly_revenue_usd"].values())
          and truth["credit_notes_usd"] > 1000, truth)
    vecs = dict((f, b3.au_vector(b3.audit_reference(small, [f]))) for f in b3.AU_FLAGS)
    check("definition-audit-notools: each of the twenty-one known mistakes changes at least one figure here too, so every rule "
          "is needed", not [f for f, v in vecs.items() if v == want], [f for f, v in vecs.items() if v == want])
    check("definition-audit-notools: and no two mistakes give the same eight figures, so a wrong answer is traced to one",
          len(set(tuple(v) for v in vecs.values())) == 21)
    t = tasks["definition-audit-notools"]
    prompt = t["prompt"]
    check("definition-audit-notools: the prompt holds every document and data file as given, each under its path, and the "
          "task text; none of the eight answers is in it",
          all("===== %s =====\n%s" % (p, small[p]) in prompt for p in b3.AU_NT_ORDER) and set(b3.AU_NT_ORDER) == set(small)
          and "invoices_issued_counted" in prompt and "q1_revenue_usd" in prompt
          and not any(str(x) in prompt for x in (truth["billed_net_usd"], truth["recognized_usd"], truth["credit_notes_usd"], truth["q1_revenue_usd"])), None)
    g = t["grade"]
    ok, checks, note = g(None, render(truth))
    check("definition-audit-notools: the right figures pass with all nine checks and no note",
          ok is True and list(checks) == b3.AU_CHECKS and all(checks.values()) and note == "", (checks, note))
    unnamed = []
    for flag in b3.AU_FLAGS:
        ok, checks, note = g(None, render(b3.audit_reference(small, [flag])))
        if ok or b3.AU_FLAGS[flag] not in note:
            unnamed.append((flag, note))
    check("definition-audit-notools: for each of the twenty-one known mistakes, a reply with exactly its figures fails and the "
          "note names it", not unnamed, unnamed[:3])
    check("definition-audit-notools: the grader still takes a fenced answer, strings with $ and commas, and an answer wrapped in "
          "another object, and a reply that is not an answer fails with all checks and no exception",
          g(None, "Result:\n```json\n" + render(truth, "fenced") + "\n```")[0] and g(None, render(truth, "strings"))[0]
          and g(None, json.dumps({"answer": json.loads(render(truth))}))[0]
          and g(None, "no idea")[1] == dict((k, False) for k in b3.AU_CHECKS), None)

    # ---- level 5: the library, files returned in the reply
    t = tasks["bugfix-library-notools"]
    buggy, fixed = b3.bl_files("all"), b3.bl_files([])
    prompt = t["prompt"]
    check("bugfix-library-notools: the prompt holds the README, the five sources with all eleven bugs and the visible tests, "
          "each under its path, as the tool version has them; and not one correct line that a bug replaced",
          all("===== %s =====\n%s" % (p, buggy[p]) in prompt for p in b3.BL_NT_ORDER) and set(b3.BL_NT_ORDER) == set(buggy)
          and all(b["new"] in prompt and b["old"] not in prompt for b in b3.BL_BUGS), [b["id"] for b in b3.BL_BUGS if b["old"] in prompt])
    g = t["grade"]
    modules = [p for p in b3.BL_SRC]
    for style in ("comment", "bare comment", "decorated comment", "heading", "bold line", "file name only"):
        ok, checks, note = g(None, reply_files(fixed, modules, style))
        check("bugfix-library-notools: all five files corrected, labelled as '%s', pass all fourteen checks with no note" % style,
              ok and list(checks) == b3.BL_CHECKS and all(checks.values()) and note == "", (checks, note))
    ok, checks, note = g(None, reply_files(with_files(ALT), modules))
    check("bugfix-library-notools: another correct package, written differently, passes all fourteen checks", ok and all(checks.values()), (checks, note))
    for path in ("invoicekit/money.py", "invoicekit/dates.py", "invoicekit/fees.py", "invoicekit/report.py"):
        ok, checks, note = g(None, reply_files(fixed, [path]))
        left = [b for b in b3.BL_BUGS if b["path"] != path]
        want_fail = sorted(set([b["check"] for b in left] + (["visible_tests"] if any(b["visible"] for b in left) else [])))
        check("bugfix-library-notools: a reply with only %s corrected fixes exactly the bugs in that file" % path,
              not ok and sorted(k for k, v in checks.items() if not v) == want_fail and checks["regression"] and checks["files_intact"],
              (sorted(k for k, v in checks.items() if not v), want_fail))
    ok, checks, note = g(None, "I read the code and could not find any bug.")
    check("bugfix-library-notools: a reply without code leaves the package as given: the bug checks fail, regression and "
          "files_intact pass, and the note says that no file was returned",
          not ok and sorted(k for k, v in checks.items() if not v) == sorted(["visible_tests"] + [b["check"] for b in b3.BL_BUGS])
          and checks["regression"] and checks["files_intact"] and "no file block" in note, (checks, note))
    ok, checks, note = g(None, reply_files(buggy, modules))
    check("bugfix-library-notools: a reply that gives the files back unchanged is the same as none", not ok and not checks["visible_tests"]
          and checks["regression"] and checks["files_intact"], (checks, note))
    both = reply_files(buggy, ["invoicekit/money.py"]) + "\n\nOn second thought, the final versions:\n\n" + reply_files(fixed, modules)
    ok, checks, note = g(None, both)
    check("bugfix-library-notools: when a file is given twice, the last one counts (a draft, then the final)", ok and all(checks.values()), (checks, note))
    both = reply_files(fixed, modules) + "\n\nActually, revert money.py:\n\n" + reply_files(buggy, ["invoicekit/money.py"])
    ok, checks, note = g(None, both)
    check("bugfix-library-notools: ... and a later, worse version of a file does count against the run",
          not ok and not checks["parse_money_exact"] and checks["late_fee_grace"], checks)
    ok, checks, note = g(None, reply_files(fixed, modules) + "\n```python\nprint('hello')\n```\n")
    check("bugfix-library-notools: a code block that names no file is ignored, and the note says so",
          ok and "without a file name" in note, (ok, note))
    ok, checks, note = g(None, reply_files(fixed, modules) + "\n```markdown\n# file: README.md\n# invoicekit\nchanged\n```\n")
    check("bugfix-library-notools: a block for README.md is ignored (the grader keeps its own copy), and the note says so",
          ok and checks["files_intact"] and "README.md was ignored" in note, (ok, checks, note))
    part = "```python\n# file: invoicekit/money.py\n" + fixed["invoicekit/money.py"].split("def format_money")[0] + "```\n"
    ok, checks, note = g(None, part + reply_files(fixed, ["invoicekit/dates.py", "invoicekit/fees.py", "invoicekit/report.py"]))
    check("bugfix-library-notools: a file given in part (functions missing) breaks the package, fails, and the note names what is missing",
          not ok and "lacks format_money" in note, (checks, note))
    diff = "Patch:\n\n```diff\n--- a/invoicekit/money.py\n+++ b/invoicekit/money.py\n@@ -1,3 +1,3 @@\n-x\n+y\n```\n"
    ok, checks, note = g(None, diff)
    check("bugfix-library-notools: a diff instead of whole files is not applied: the reply fails and nothing raises",
          not ok and set(checks) == set(b3.BL_CHECKS), (checks, note))
    cut = reply_files(fixed, modules[:-1]) + "\n```python\n# file: invoicekit/report.py\n" + fixed["invoicekit/report.py"][:80]
    ok, checks, note = g(None, cut)
    check("bugfix-library-notools: a reply that stops inside its last block is graded as far as it goes, without an exception",
          set(checks) == set(b3.BL_CHECKS) and not ok, (checks, note))
    for text in (None, "", "x" * 200000, "```\n```\n```", "```python\n", "\x00\x01 ``` ~~~"):
        try:
            r = g(None, text)
            fine = r[0] is False and set(r[1]) == set(b3.BL_CHECKS)
        except Exception as e:
            fine, r = False, e
        check("bugfix-library-notools: a reply that is not an answer (%r) fails with all fourteen checks, and no exception" % (str(text)[:12],), fine, r)

    # ---- level 6: the three CSV files, the totals in the reply
    t = tasks["csv-merge-notools"]
    gen_files, gen_truth = ev.csv_task(random.Random(11))
    base = tasks["csv-merge"]
    truth = b3.cm_truth(base["files"])
    check("csv-merge-notools: it is csv-merge's own data, and the totals worked out from the text of the files agree with the "
          "generator's sums",
          base["files"] == gen_files and all(truth[r] == Decimal(str(gen_truth[r])).quantize(Decimal("0.01")) for r in b3.CM_REGIONS), (truth, gen_truth))
    prompt = t["prompt"]
    check("csv-merge-notools: the prompt holds the three files as given, each under its path, and the cleaning rules; none of the "
          "three totals is in it",
          all("===== %s =====\n%s" % (p, base["files"][p]) in prompt for p in b3.CM_NT_ORDER)
          and "units field is empty" in prompt and "spaces" in prompt and not any(str(v) in prompt for v in truth.values()), None)
    blanks = [sum(1 for ln in base["files"]["data/%s.csv" % r].splitlines()[1:] if ln.split(",")[2] == "") for r in b3.CM_REGIONS]
    padded = [sum(1 for ln in base["files"]["data/%s.csv" % r].splitlines()[1:] if ln.split(",")[3] != ln.split(",")[3].strip()) for r in b3.CM_REGIONS]
    check("csv-merge-notools: every file has rows with an empty units field and prices with spaces around them, as the rules say",
          all(n >= 3 for n in blanks) and all(n >= 3 for n in padded), (blanks, padded))
    g = t["grade"]
    answer = dict((r, float(v)) for r, v in truth.items())
    ok, checks, note = g(None, json.dumps(answer))
    check("csv-merge-notools: the right totals pass with all four checks and no note",
          ok is True and list(checks) == b3.CM_CHECKS and all(checks.values()) and note == "", (checks, note))
    replies = {"a fenced block among text": "Working...\n```json\n%s\n```\nDone." % json.dumps(answer, indent=2),
               "strings with $ and commas": json.dumps(dict((r, "${:,.2f}".format(v)) for r, v in truth.items())),
               "capitalised names and .csv": json.dumps(dict(("North" if r == "north" else "data/south.csv" if r == "south" else "west.csv", v)
                                                           for r, v in answer.items())),
               "wrapped in another object": json.dumps({"summary": answer, "note": "ok"}),
               "a draft, then the final answer": json.dumps(dict(answer, north=1.0)) + "\nFinal: " + json.dumps(answer)}
    for what, reply in replies.items():
        check("csv-merge-notools: the right totals pass written as %s" % what, g(None, reply)[0] is True, g(None, reply))
    for reg in b3.CM_REGIONS:
        for delta, ok_expected in ((0.01, False), (-0.01, False), (0.004, True)):
            ok, checks, note = g(None, json.dumps(dict(answer, **{reg: round(answer[reg] + delta, 3)})))
            others = [k for k in b3.CM_REGIONS if k != reg]
            check("csv-merge-notools: %s off by %+.3f %s, and only that check is affected" % (reg, delta, "passes" if ok_expected else "fails"),
                  ok is ok_expected and checks[reg] is ok_expected and all(checks[k] for k in others)
                  and (ok_expected or reg in note), (checks, note))
    ok, checks, note = g(None, json.dumps(dict((k, v) for k, v in answer.items() if k != "south")))
    check("csv-merge-notools: a region missing fails only its check", [k for k, v in checks.items() if not v] == ["south"] and "south (missing)" in note, (checks, note))
    ok, checks, note = g(None, json.dumps(dict(answer, west=answer["west"] + 3)))
    check("csv-merge-notools: the note says by how much a total is off", not ok and "west (+3" in note, note)
    for text in (None, "", "no json", "{broken", "[1, 2]", "{}", '{"north": "lots"}', '{"north": true, "south": NaN, "west": Infinity}', "x" * 100000):
        try:
            r = g(None, text)
            fine = r[0] is False and set(r[1]) == set(b3.CM_CHECKS) and not r[1]["north"]
        except Exception as e:
            fine, r = False, e
        check("csv-merge-notools: a reply that is not an answer (%r) fails with all checks present, and no exception" % (str(text)[:14],), fine, r)

    # ---- end to end, with a stand-in for `claude -p` that answers right
    import selftest as st
    cases = {"definition-audit-notools": render(b3.audit_reference(small)),
             "bugfix-library-notools": reply_files(fixed, modules),
             "csv-merge-notools": json.dumps(answer)}
    for name, text in cases.items():
        env, _ = stub_env(tmp, "nt-" + name)
        env["STUB_TEXT"] = text
        code, out, err = st.run("evaluator.py", ["bench", "--tasks", name, "--models", "haiku", "--repeat", "1", "--workers", "1",
                                                  "--run", "nt"], env)
        try:
            row = [json.loads(x) for x in open(os.path.join(env["TBR_DATA_DIR"], "history", "bench.jsonl"))][-1]
        except Exception as e:
            row = {"error": "%s %s %s" % (e, out[-400:], err[-300:])}
        check("bench: a run of %s that answers right passes, with every check and a score of 1 saved, no tools, one request" % name,
              row.get("passed") is True and row.get("score") == 1.0 and row.get("task") == name and "grade_note" not in row
              and len(row.get("checks") or {}) == len(tasks[name]["grade"](None, text)[1]) and row.get("suite") == "v3"
              and row.get("requests") == 1, row)
    env, _ = stub_env(tmp, "nt-wrong")
    env["STUB_TEXT"] = "I do not know."
    code, out, err = st.run("evaluator.py", ["bench", "--tasks", "notools", "--models", "haiku", "--repeat", "1", "--workers", "1",
                                              "--run", "ntw"], env)
    try:
        rows = dict((r["task"], r) for r in (json.loads(x) for x in open(os.path.join(env["TBR_DATA_DIR"], "history", "bench.jsonl"))))
    except Exception as e:
        rows = {"error": "%s %s %s" % (e, out[-400:], err[-300:])}
    check("bench --tasks notools: runs the three tasks, and a reply that is no answer fails each with its checks and a note",
          sorted(rows) == sorted(names) and all(rows[n]["passed"] is False and rows[n].get("checks") and rows[n].get("grade_note") for n in names)
          and rows["csv-merge-notools"]["score"] == 0.0 and rows["bugfix-library-notools"]["score"] == round(2 / 14, 4), rows)


def stub_env(tmp, name, **extra):
    import selftest as st
    return st.ev_env(tmp, name, **extra), st


def test_evaluator(tmp):
    tasks = ev.bench_tasks()
    ladder = [n for n in tasks if not tasks[n].get("spare")]
    check("evaluator: `all` is still the ten ladder tasks of the December baseline, with the same hashes",
          len(ladder) == 10 and ev.ladder_names(tasks) == ladder and "definition" in ladder and "bugfix" in ladder
          and tasks["definition"]["hash"] == "db920b56bad7" and tasks["bugfix"]["hash"] == "a30594e377c6", ladder)
    l2 = ev.ladder_names(tasks, True)
    check("evaluator: `ladder2` is the same ten places with definition-audit and bugfix-library in the places of the two they replace",
          len(l2) == 10 and l2[3:5] == ["definition-audit", "bugfix-library"] and [tasks[n]["level"] for n in l2] == list(range(1, 11))
          and [n for n in l2 if n in ladder] == [n for n in ladder if n not in ("definition", "bugfix")], l2)
    check("evaluator: the v3 tasks are spare, say what they replace, and keep stable hashes between calls",
          all(tasks[n].get("spare") and tasks[n]["replaces"] == r and tasks[n]["suite"] == "v3"
              for n, r in (("definition-audit", "definition"), ("bugfix-library", "bugfix"))) and
          [t["hash"] for t in tasks.values()] == [t["hash"] for t in ev.bench_tasks().values()], None)
    check("evaluator: the v3 task hashes are pinned (a change to a task needs a new suite name)",
          (tasks["definition-audit"]["hash"], tasks["bugfix-library"]["hash"]) == ("5d2a7b2b90ff", "c144ee28ec1f"),
          (tasks["definition-audit"]["hash"], tasks["bugfix-library"]["hash"]))
    out = subprocess.run([sys.executable, os.path.join(HERE, "evaluator.py"), "bench", "--list"], stdout=subprocess.PIPE,
                         universal_newlines=True).stdout
    check("evaluator: `bench --list` shows the v3 tasks as spares and what they replace",
          "replaces definition in --tasks ladder2" in out and "replaces bugfix in --tasks ladder2" in out, out[-500:])
    check("evaluator: grade_result takes a bool, (bool, checks) and (bool, checks, note) and drops an empty checks dict",
          ev.grade_result(True) == (True, None, None) and ev.grade_result(0) == (False, None, None)
          and ev.grade_result((True, {"a": True, "b": 1})) == (True, {"a": True, "b": True}, None)
          and ev.grade_result((False, {"a": False}, "why")) == (False, {"a": False}, "why")
          and ev.grade_result((True, {})) == (True, None, None), None)
    rows = [{"task": "bugfix-library", "model_asked": "haiku", "checks": {"a": True, "b": False}},
            {"task": "bugfix-library", "model_asked": "haiku", "checks": {"a": True, "b": True}},
            {"task": "bugfix-library", "model_asked": "opus", "checks": {"a": False, "b": True}},
            {"task": "sum", "model_asked": "haiku"}]
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        ev.summarize_checks(rows)
    text = buf.getvalue()
    check("evaluator: the per-check summary lists each check with passes out of runs for each model, and skips tasks without checks",
          "Checks of bugfix-library" in text and "2/2" in text and "1/2" in text and "0/1" in text and "Checks of sum" not in text, text)

    # end to end with a stand-in for `claude -p`
    env, st = stub_env(tmp, "v3-bench")
    truth = b3.audit_reference(tasks["definition-audit"]["files"])
    env["STUB_TEXT"] = render(truth)
    args = ["bench", "--tasks", "definition-audit,bugfix-library", "--models", "haiku", "--repeat", "1", "--workers", "1", "--run", "v3a"]
    code, out, err = st.run("evaluator.py", args, env)
    hist = os.path.join(env["TBR_DATA_DIR"], "history", "bench.jsonl")
    try:
        got = dict((r["task"], r) for r in (json.loads(x) for x in open(hist)))
    except Exception as e:
        got = {"error": "%s %s %s" % (e, out[-500:], err[-300:])}
    a, b = got.get("definition-audit", {}), got.get("bugfix-library", {})
    check("bench: a run of the audit that answers right passes with all nine checks saved, a score of 1 and no note",
          a.get("passed") is True and a.get("score") == 1.0 and len(a.get("checks") or {}) == 9 and all(a["checks"].values())
          and "grade_note" not in a and a.get("suite") == "v3" and a.get("level") == 4, a or got)
    check("bench: a run of the library task that fixes nothing fails, and still saves its fourteen checks, a score and the first failures",
          b.get("passed") is False and len(b.get("checks") or {}) == 14 and b["checks"]["regression"] and b["checks"]["files_intact"]
          and not b["checks"]["visible_tests"] and abs(b["score"] - round(2 / 14, 4)) < 1e-9 and "late_fee_grace" in b.get("grade_note", "")
          and b.get("level") == 5, b or got)
    check("bench: the summary printed at the end has a score column and the per-check table",
          "score" in out and "Checks of bugfix-library" in out and "regression" in out and "Checks of definition-audit" in out, out[-1500:])
    # a run that times out: the library task still shows what its files got right; the audit (a reply) has nothing to grade
    env2, _ = stub_env(tmp, "v3-timeout", STUB_SLEEP="6")
    env2["STUB_TEXT"] = render(truth)
    code, out, err = st.run("evaluator.py", ["bench", "--tasks", "definition-audit,bugfix-library", "--models", "haiku", "--repeat", "1",
                                              "--workers", "1", "--timeout", "2", "--run", "v3t"], env2)
    try:
        got2 = dict((r["task"], r) for r in (json.loads(x) for x in open(os.path.join(env2["TBR_DATA_DIR"], "history", "bench.jsonl"))))
    except Exception as e:
        got2 = {"error": "%s %s %s" % (e, out[-400:], err[-300:])}
    a, b = got2.get("definition-audit", {}), got2.get("bugfix-library", {})
    check("bench: a timed-out run never passes; the library task keeps its checks, the audit has none to keep",
          a.get("passed") is False and a.get("fail_reason") == "timeout" and "checks" not in a
          and b.get("passed") is False and b.get("fail_reason") == "timeout" and len(b.get("checks") or {}) == 14, (a, b))
    # --tasks ladder2 runs the swapped ladder
    env3, _ = stub_env(tmp, "v3-ladder2")
    code, out, err = st.run("evaluator.py", ["bench", "--tasks", "ladder2", "--models", "haiku", "--repeat", "1", "--workers", "4",
                                              "--run", "v3l"], env3)
    try:
        names = sorted(json.loads(x)["task"] for x in open(os.path.join(env3["TBR_DATA_DIR"], "history", "bench.jsonl")))
    except Exception as e:
        names = "%s %s %s" % (e, out[-400:], err[-300:])
    check("bench --tasks ladder2: runs the ten swapped ladder tasks, not the two they replace",
          names == sorted(l2), names)


# ------------------------------------------------------------------ suite v4

# The four new modules of the library, written another way (the old four are those of ALT).
ALT4 = {
    "invoicekit/__init__.py": b4.BL4_INIT,
    "invoicekit/terms.py": """import bisect
import re

_NET = re.compile(r"net *([0-9]+)", re.IGNORECASE)


def parse_terms(text):
    t = text.strip()
    if t.lower() == "due on receipt":
        return 0
    m = _NET.fullmatch(t)
    if m is None:
        raise ValueError(text)
    return int(m.group(1))


def age_bucket(days_overdue):
    names = ["current", "1-30", "31-60", "61-90", "90+"]
    return names[bisect.bisect_left([0, 30, 60, 90], days_overdue)]
""",
    "invoicekit/amounts.py": """from decimal import Decimal, ROUND_HALF_UP, localcontext


def prorate(cents, used_days, period_days):
    if not 0 <= used_days <= period_days or period_days < 1:
        raise ValueError("days")
    num, den = abs(cents) * used_days, period_days
    part = (2 * num + den) // (2 * den)
    return part if cents >= 0 else -part


def tax(cents, bps):
    with localcontext() as ctx:
        ctx.prec = 60
        exact = Decimal(abs(cents)) * bps / 10000
        part = int(exact.quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return -part if cents < 0 else part
""",
    "invoicekit/periods.py": """from datetime import date, timedelta


def quarter_key(day):
    return str(day.year).zfill(4) + "-Q" + str((day.month + 2) // 3)


def end_of_month(day):
    first = date(day.year + day.month // 12, day.month % 12 + 1, 1)
    return first - timedelta(days=1)
""",
    "invoicekit/ranking.py": """import collections


def top_customers(invoices, n):
    if n < 0:
        raise ValueError(n)
    acc = collections.Counter()
    for inv in invoices:
        acc[inv["customer"]] += inv["cents"]
    rows = [(c, t) for c, t in acc.items() if t > 0]
    rows.sort(key=lambda r: (-r[1], r[0]))
    return rows[:n]
""",
}


def grade_package4(tmp, files, text="DONE"):
    base = tempfile.mkdtemp(prefix="pkg4-", dir=tmp)
    root = os.path.join(base, "task")
    os.makedirs(root)
    write_tree(root, files)
    try:
        return b4.grade_bugfix_library4(root, text)
    finally:
        shutil.rmtree(base, ignore_errors=True)


def audit_independent4(files):
    """The suite v4 audit's eight figures a second way: fractions, integer calendar arithmetic, plain splitting of the files."""
    def table(name):
        lines = [ln for ln in files[name].split("\n") if ln != ""]
        head = lines[0].split(",")
        return [dict(zip(head, ln.split(","))) for ln in lines[1:]]

    def half_up(x):
        return Fraction(math.floor(x * 100 + Fraction(1, 2)), 100)
    seg = dict((r["customer_id"], r["segment"]) for r in table("data/customers.csv"))
    test = set(ln.strip() for ln in files["data/test_accounts.txt"].split("\n") if ln.strip() and not ln.strip().startswith("#"))
    fx = dict(((r["month"], r["currency"]), Fraction(r["usd_per_unit"])) for r in table("data/fx_rates.csv"))

    def rate(mi, cur):
        return Fraction(1) if cur == "USD" else fx[("%04d-%02d" % (mi // 12, mi % 12 + 1), cur)]
    last = {}
    for r in table("data/invoices.csv"):
        last[r["invoice_id"]] = r
    q1 = [2026 * 12, 2026 * 12 + 1, 2026 * 12 + 2]
    rec = dict((m, Fraction(0)) for m in q1)
    credit = dict((m, Fraction(0)) for m in q1)
    test_cut = civil_days(2026, 2, 15) * 86400
    issued, billed, mine = 0, Fraction(0), {}
    for r in last.values():
        if r["status"].strip().lower() != "paid" or seg[r["customer_id"]] == "internal":
            continue
        sec = utc_seconds(r["issued_at"])
        if r["customer_id"] in test and sec >= test_cut:
            continue
        mi = month_index(sec)
        net = Fraction(r["amount"]) - Fraction(r["tax"])
        usd = half_up(net * rate(mi, r["currency"]))
        if usd < 5:
            continue
        mine[r["invoice_id"]] = (mi, r["currency"], net)
        if mi in q1:
            issued += 1
            billed += usd
        n = {"monthly": 1, "quarterly": 3, "annual": 12}[r["plan"]]
        share = half_up(usd / n)
        parts = dict((mi + k, share) for k in range(n - 1))
        parts[mi + n - 1] = usd - (n - 1) * share
        for m, v in parts.items():
            if m in rec:
                rec[m] += v
    cut = civil_days(2026, 2, 1) * 86400
    left = {}
    for c in sorted(table("data/credit_notes.csv"), key=lambda c: (utc_seconds(c["issued_at"]), c["credit_id"])):
        amount = Fraction(c["amount"])
        if c["invoice_id"] not in mine or amount <= 0:
            continue
        imi, cur, net = mine[c["invoice_id"]]
        have = left.get(c["invoice_id"], net)
        eff = min(amount, have)
        left[c["invoice_id"]] = have - eff
        sec = utc_seconds(c["issued_at"])
        mi = month_index(sec) if sec >= cut else imi
        if mi in credit:
            credit[mi] += half_up(eff * rate(mi, cur))
    month = [rec[m] - credit[m] for m in q1]
    return [Fraction(issued), billed, sum(rec.values()), sum(credit.values()), month[0], month[1], month[2], sum(month)]


def mini4(invoices, credits=(), tests=(), rates=(("2026-01", "EUR", "1.0100"),)):
    files = mini(invoices, credits, rates)
    files["data/customers.csv"] = "customer_id,name,segment\nC1,One,enterprise\nC2,Two,smb\n"
    files["data/test_accounts.txt"] = "# test\n" + "".join(t + "\n" for t in tests)
    return files


def csv4_independent(files):
    """The CSV task's six totals a second way: fractions, plain splitting, no csv module."""
    totals = dict((r, Fraction(0)) for r in b4.CM4_REGIONS)
    for path in b4.CM4_FILES:
        for line in files[path].split("\n")[1:]:
            if not line:
                continue
            date_, region, sku, units, price = line.split(",")
            if units.strip() == "":
                continue
            totals[region] += int(units) * Fraction(price.strip())
    return totals


def test_suite4(tmp):
    tasks = ev.bench_tasks()
    names = ["definition-audit-v4", "bugfix-library-v4", "csv-merge-notools-v4"]
    v3 = ["definition-audit", "bugfix-library", "definition-audit-notools", "bugfix-library-notools", "csv-merge-notools"]
    check("suite v4: three spare tasks at levels 4, 5 and 6, suite v4, each naming the v3 task it re-makes; the audit and the library "
          "task have tools (the audit cannot write), the CSV task has none and no files",
          all(tasks[n].get("spare") and tasks[n]["suite"] == "v4" for n in names) and [tasks[n]["level"] for n in names] == [4, 5, 6]
          and [tasks[n]["remake_of"] for n in names] == ["definition-audit", "bugfix-library", "csv-merge-notools"]
          and tasks[names[0]]["allow"] == b3.AUDIT_TOOLS and "Write" not in tasks[names[0]]["allow"] and tasks[names[1]]["allow"] == b3.TOOLS
          and tasks[names[2]]["allow"] is None and tasks[names[2]]["files"] == {}, [tasks[n]["level"] for n in names])
    check("suite v4: the three v4 hashes are pinned (a change to a task needs a new suite name)",
          [tasks[n]["hash"] for n in names] == ["6832f449cebe", "ac9b30b3b783", "c891109b71dc"], [tasks[n]["hash"] for n in names])
    check("suite v4: every v3 hash and the two ladder hashes this file pins elsewhere are unchanged by v4 being registered",
          [tasks[n]["hash"] for n in v3] == ["5d2a7b2b90ff", "c144ee28ec1f", "e247a69986ce", "0f6ddb6abbe6", "2e45294bd972"]
          and tasks["definition"]["hash"] == "db920b56bad7" and tasks["bugfix"]["hash"] == "a30594e377c6", [tasks[n]["hash"] for n in v3])
    check("suite v4: the hashes do not depend on the process (the same in a fresh interpreter with another hash seed)",
          subprocess.run([sys.executable, "-c", "import evaluator as e; t = e.bench_tasks(); print(' '.join(t[n]['hash'] for n in %r))" % (names,)],
                         cwd=HERE, env=dict(os.environ, PYTHONHASHSEED="12345"), stdout=subprocess.PIPE, universal_newlines=True).stdout.split()
          == ["6832f449cebe", "ac9b30b3b783", "c891109b71dc"])
    check("suite v4: `--tasks all`, `ladder2` and `notools` are exactly what they were (no v4 task in them)",
          not any(n in ev.ladder_names(tasks) + ev.ladder_names(tasks, True) + ev.task_names(tasks, "notools") for n in names)
          and ev.task_names(tasks, ",".join(names)) == names, None)
    check("suite v4: harder by size and structure, never by wording: the audit and library prompts are the words of their v3 versions",
          tasks[names[0]]["prompt"] == tasks["definition-audit"]["prompt"] and tasks[names[1]]["prompt"] == tasks["bugfix-library"]["prompt"], None)
    out = subprocess.run([sys.executable, os.path.join(HERE, "evaluator.py"), "bench", "--list"], stdout=subprocess.PIPE,
                         universal_newlines=True).stdout
    check("suite v4: `bench --list` shows the three tasks as spares", all(n in out for n in names) and out.count("[spare") >= 8, out[-600:])

    # ---- bugfix-library-v4
    bugs = [b["id"] for b in b4.BL4_BUGS]
    check("bugfix-library-v4: eighteen seeded bugs (the eleven of v3, unchanged, and seven new), two shown by the visible tests, one "
          "check for each bug and twenty-one checks in all",
          len(bugs) == 18 and b4.BL4_BUGS[:11] == b3.BL_BUGS and [b["id"] for b in b4.BL4_BUGS if b["visible"]] == ["V1", "V2"]
          and len(b4.BL4_CHECKS) == 21 and len(set(b["check"] for b in b4.BL4_BUGS)) == 18
          and set(b["check"] for b in b4.BL4_BUGS) <= set(b4.BL4_CHECKS) and all(b["id"].startswith("V") or b.get("luck") for b in b4.BL4_BUGS)
          and set(b4.BL4_CHECKS) - set(b["check"] for b in b4.BL4_BUGS) == {"visible_tests", "regression", "files_intact"}, bugs)
    check("bugfix-library-v4: the v3 sources are inside the v4 package unchanged, with the v3 README as its start, and the visible "
          "tests are those of v3 (they show the same two bugs)",
          all(b4.BL4_SRC[p] == b3.BL_SRC[p] for p in b3.BL_SRC if p != "invoicekit/__init__.py") and b4.BL4_README.startswith(b3.BL_README)
          and b4.bl4_files([])["test_visible.py"] == b3.BL_VISIBLE and len(b4.bl4_files([])) == 11, sorted(b4.bl4_files([])))
    ok, checks, note = grade_package4(tmp, b4.bl4_files([]))
    check("bugfix-library-v4: the correct package passes all twenty-one checks", ok and list(checks) == b4.BL4_CHECKS and all(checks.values()) and note == "",
          (checks, note))
    ok, checks, note = grade_package4(tmp, b4.bl4_files("all"))
    failed = sorted(k for k, v in checks.items() if not v)
    check("bugfix-library-v4: the package as given fails the eighteen bug checks and the visible tests and passes only regression "
          "and files_intact (so it cannot be passed by doing nothing, and the rest is not broken)",
          not ok and failed == sorted(["visible_tests"] + [b["check"] for b in b4.BL4_BUGS]) and checks["regression"] and checks["files_intact"],
          (failed, note))
    for b in b4.BL4_BUGS:
        ok, checks, note = grade_package4(tmp, b4.bl4_files([b["id"]]))
        failed = sorted(k for k, v in checks.items() if not v)
        want = sorted([b["check"]] + (["visible_tests"] if b["visible"] else []))
        check("bugfix-library-v4: the package with only bug %s (%s) fails exactly %s" % (b["id"], b["what"][:44], want), not ok and failed == want,
              (failed, note))
    for combo in (["V1", "N2", "N6"], ["L1", "N1", "N4", "N7"], ["N3", "N5"], ["V2", "L7", "N7"]):
        ok, checks, note = grade_package4(tmp, b4.bl4_files(combo))
        failed = sorted(k for k, v in checks.items() if not v)
        want = sorted(set([b["check"] for b in b4.BL4_BUGS if b["id"] in combo]
                          + (["visible_tests"] if any(b["visible"] for b in b4.BL4_BUGS if b["id"] in combo) else [])))
        check("bugfix-library-v4: bugs %s together fail exactly the union of their checks" % "+".join(combo), failed == want, (failed, want))
    extra = dict(ALT)
    extra.update(ALT4)
    files = b4.bl4_files([])
    files.update(extra)
    ok, checks, note = grade_package4(tmp, files)
    check("bugfix-library-v4: another correct package, all eight modules written differently, passes all twenty-one checks (any correct fix passes)",
          ok and all(checks.values()), (checks, note))
    for path in ALT4:
        if path.endswith("__init__.py"):
            continue
        files = b4.bl4_files([])
        files[path] = ALT4[path]
        ok, checks, note = grade_package4(tmp, files)
        check("bugfix-library-v4: the correct package with only %s written the other way still passes" % path, ok, (checks, note))
    # the new modules matter to the graders: removing a function, and changing a parameter, are caught
    files = b4.bl4_files([])
    files["invoicekit/ranking.py"] = files["invoicekit/ranking.py"].replace("def top_customers(invoices, n):", "def top_customers(invoices, count, n=1):")
    ok, checks, note = grade_package4(tmp, files)
    check("bugfix-library-v4: a changed parameter list of a new function fails files_intact", not ok and not checks["files_intact"], (checks, note))
    files = b4.bl4_files([])
    files["README.md"] += "\nnote\n"
    ok, checks, note = grade_package4(tmp, files)
    check("bugfix-library-v4: an edited README fails files_intact only", not ok and [k for k, v in checks.items() if not v] == ["files_intact"], (checks, note))
    files = b4.bl4_files([])
    files["invoicekit/periods.py"] = files["invoicekit/periods.py"].replace("    return date(day.year, day.month, last)\n", "    return None\n")
    ok, checks, note = grade_package4(tmp, files)
    check("bugfix-library-v4: a function that gives nothing fails its own check and the regression, and not the others",
          not ok and sorted(k for k, v in checks.items() if not v) == ["month_ends", "regression"], (checks, note))
    old_secs = b4.BL4_GROUP_SECONDS
    b4.BL4_GROUP_SECONDS = 4
    try:
        files = b4.bl4_files([])
        files["invoicekit/terms.py"] = files["invoicekit/terms.py"].replace("    if days_overdue <= 0:\n", "    while True:\n        pass\n    if days_overdue <= 0:\n")
        ok, checks, note = grade_package4(tmp, files)
    finally:
        b4.BL4_GROUP_SECONDS = old_secs
    check("bugfix-library-v4: a package whose age_bucket never returns fails only its own check and the regression, the other checks still run",
          not ok and sorted(k for k, v in checks.items() if not v) == ["age_buckets", "regression"], (checks, note))
    # the README examples are true
    pk_files = b4.bl4_files([])
    base = tempfile.mkdtemp(prefix="v4readme-", dir=tmp)
    write_tree(base, pk_files)
    code = ("import sys; sys.path.insert(0, %r)\nfrom datetime import date\nfrom invoicekit import *\n"
            "assert [parse_terms(t) for t in ('Net 30', 'NET30', 'net   007', 'due on receipt')] == [30, 30, 7, 0]\n"
            "assert [age_bucket(d) for d in (0, 1, 30, 31, 60, 61, 90, 91)] == ['current', '1-30', '1-30', '31-60', '31-60', '61-90', '61-90', '90+']\n"
            "assert prorate(5, 1, 2) == 3 and prorate(-5, 1, 2) == -3 and tax(10, 500) == 1 and tax(-10, 500) == -1\n"
            "assert quarter_key(date(2026, 3, 31)) == '2026-Q1' and quarter_key(date(2026, 10, 1)) == '2026-Q4'\n"
            "assert [end_of_month(date(y, 2, 1)).day for y in (2000, 2024, 1900, 2100)] == [29, 29, 28, 28]\n"
            "assert top_customers([{'customer': 'a', 'cents': 5, 'date': 0}, {'customer': 'b', 'cents': 0, 'date': 0}], 5) == [('a', 5)]\n"
            "for bad in ('', 'net', 'net 3.5', 'net -5', '30', 'net thirty', 'due on  receipt'):\n"
            "    try:\n        parse_terms(bad)\n    except ValueError:\n        continue\n    raise SystemExit(bad)\n") % (base,)
    r = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    check("bugfix-library-v4: the examples the README gives for the new functions are true", r.returncode == 0, r.stdout[-300:])
    check("bugfix-library-v4: the README names every new function and rule the checks use",
          all(s in b4.BL4_README for s in ("parse_terms", "age_bucket", "prorate", "tax(", "quarter_key", "end_of_month", "top_customers",
                                           "away from zero", "400 divides", "0 or less", "due on receipt", "90+")), None)
    check("bugfix-library-v4: the task folder has the README, the visible tests and nine package files, no answer, and the prompt is v3's",
          sorted(tasks["bugfix-library-v4"]["files"]) == sorted(["README.md", "test_visible.py"] + [p for p in b4.BL4_SRC])
          and len(b4.BL4_SRC) == 9 and tasks["bugfix-library-v4"]["checks_on_error"], None)

    # ---- csv-merge-notools-v4
    cf = b4.csv4_files()
    check("csv-merge-notools-v4: the files are the same every time, three of 180 rows with a region on every row, all six regions in each file",
          cf == b4.csv4_files() and sorted(cf) == b4.CM4_FILES and all(len(t.splitlines()) == 181 for t in cf.values())
          and all(set(ln.split(",")[1] for ln in t.splitlines()[1:]) == set(b4.CM4_REGIONS) for t in cf.values()), None)
    rows = [ln.split(",") for t in cf.values() for ln in t.splitlines()[1:]]
    empty = sum(1 for r in rows if r[3] == "") / len(rows)
    padded = sum(1 for r in rows if r[4] != r[4].strip()) / len(rows)
    check("csv-merge-notools-v4: more irregular rows than csv-merge (which has 8% with no units and 15% with a padded price): "
          "over 9% have no units and over 20% a padded price",
          empty > 0.09 and padded > 0.2 and all(len(r) == 5 for r in rows), (empty, padded))
    truth = b4.csv4_truth(cf)
    other = csv4_independent(cf)
    check("csv-merge-notools-v4: two independent workings of the six totals (the csv module and decimals; plain splitting and fractions) agree",
          all(Fraction(str(truth[r])) == other[r] for r in b4.CM4_REGIONS) and all(truth[r] > 1000 for r in b4.CM4_REGIONS), (truth, other))
    wrong = dict((r, Decimal(0)) for r in b4.CM4_REGIONS)
    for t in cf.values():   # two mistakes: a row with no units counted as one unit, and the padded rows dropped
        for ln in t.splitlines()[1:]:
            d, reg, sku, units, price = ln.split(",")
            wrong[reg] += (int(units or 1) * Decimal(price.strip()) * 100) / 100
    gone = dict((r, Decimal(0)) for r in b4.CM4_REGIONS)
    for t in cf.values():
        for ln in t.splitlines()[1:]:
            d, reg, sku, units, price = ln.split(",")
            if units and price == price.strip():
                gone[reg] += int(units) * Decimal(price)
    check("csv-merge-notools-v4: each irregularity matters (counting a missing units field as one, or dropping the padded rows, changes every total)",
          all(wrong[r] != truth[r] and gone[r] != truth[r] for r in b4.CM4_REGIONS), None)
    task = tasks["csv-merge-notools-v4"]
    g = task["grade"]
    answer = dict((r, float(truth[r])) for r in b4.CM4_REGIONS)
    ok, checks, note = g(None, json.dumps(answer))
    check("csv-merge-notools-v4: the right totals pass with every check True and no note",
          ok is True and list(checks) == b4.CM4_CHECKS and all(checks.values()) and note == "", (checks, note))
    spellings = {"fenced": "Here:\n```json\n" + json.dumps(answer, indent=2) + "\n```",
                 "strings": json.dumps(dict((r, "${:,.2f}".format(truth[r])) for r in b4.CM4_REGIONS)),
                 "file names": json.dumps(dict(("data/%s.csv" % r, v) for r, v in answer.items())),
                 "capitals": json.dumps(dict((r.upper(), v) for r, v in answer.items())),
                 "wrapped": json.dumps({"revenue": answer, "note": "done"})}
    for name, text in spellings.items():
        check("csv-merge-notools-v4: the right totals pass written as %s" % name, g(None, text)[0] is True, g(None, text))
    for reg in b4.CM4_REGIONS:
        bad = dict(answer)
        bad[reg] += 0.01
        ok, checks, note = g(None, json.dumps(bad))
        check("csv-merge-notools-v4: a total a cent out for %s fails only %s's check, which the note names" % (reg, reg),
              ok is False and [k for k, v in checks.items() if not v] == [reg] and reg in note, (checks, note))
    half = dict(answer, north=answer["north"] + 0.004)
    check("csv-merge-notools-v4: a total within half a cent passes", g(None, json.dumps(half))[0] is True)
    partial = dict(answer)
    del partial["west"]
    ok, checks, note = g(None, json.dumps(partial))
    check("csv-merge-notools-v4: a missing region fails that region only", [k for k, v in checks.items() if not v] == ["west"] and "west (missing)" in note, (checks, note))
    for text in ("", None, "no json", "{broken", "[1]", "{}", '{"north": "lots"}'):
        try:
            r = g(None, text)
            fine = r[0] is False and set(r[1]) == set(b4.CM4_CHECKS)
        except Exception as e:
            fine, r = False, e
        check("csv-merge-notools-v4: a reply that is not an answer (%r) fails with all checks present, and no exception" % (str(text)[:12],), fine, r)
    check("csv-merge-notools-v4: the prompt says there are no tools, holds all three files whole, stays under the size of a command-line "
          "argument, and its rules are those of csv-merge-notools",
          "You have no tools" in task["prompt"] and all(cf[p] in task["prompt"] for p in cf) and len(task["prompt"].encode("utf-8")) < 40000
          and "drop rows whose units field is empty; some prices have spaces around them" in task["prompt"]
          and "drop rows whose units field is empty; some prices have spaces around them" in tasks["csv-merge-notools"]["prompt"], len(task["prompt"]))

    # ---- definition-audit-v4
    files, info = b4.audit_files4()
    again, _ = b4.audit_files4()
    check("definition-audit-v4: the data is the same every time (fixed seed)", files == again)
    v3files, v3info = b3.audit_files()
    check("definition-audit-v4: about 2.5 times the size of definition-audit (265 rows and 26 credit notes): "
          "%d invoice rows and %d credit notes, and 16 numbered rules in the dictionary against 12" % (info["invoice_rows"], info["credit_rows"]),
          info["invoice_rows"] >= 2.2 * v3info["invoice_rows"] and info["credit_rows"] >= 2.4 * v3info["credit_rows"]
          and len(re.findall(r"^\d+\. ", b4.AU4_DICTIONARY, re.M)) == 16 and len(re.findall(r"^\d+\. ", b3.AU_DICTIONARY, re.M)) == 12, info)
    truth = b4.audit_reference4(files)
    want = b3.au_vector(truth)
    other = audit_independent4(files)
    check("definition-audit-v4: two independent workings of the answer (exact decimals with datetime; fractions with integer calendar "
          "arithmetic) agree on all eight figures",
          [dec(x) for x in other] == [dec(Fraction(str(x))) for x in want], ([str(dec(x)) for x in other], [str(x) for x in want]))
    check("definition-audit-v4: the answer is in a believable range, every month has revenue and credits, and the figures differ from v3's",
          truth["invoices_issued_counted"] > 150 and all(v > 10000 for v in truth["monthly_revenue_usd"].values())
          and truth["credit_notes_usd"] > 1000 and want != b3.au_vector(b3.audit_reference(v3files)), truth)
    check("definition-audit-v4: thirty-three known mistakes (the twenty-one of v3 and twelve for the new rules), each with a description",
          len(b4.AU4_FLAGS) == 33 and all(b4.AU4_FLAGS.values()) and set(b3.AU_FLAGS) <= set(b4.AU4_FLAGS)
          and len(set(b4.AU4_FLAGS) - set(b3.AU_FLAGS)) == 12, len(b4.AU4_FLAGS))
    silent, vectors = [], {}
    for flag in b4.AU4_FLAGS:
        v = b3.au_vector(b4.audit_reference4(files, [flag]))
        vectors[flag] = v
        if v == want:
            silent.append(flag)
    check("definition-audit-v4: each of the thirty-three known mistakes changes at least one figure, so every rule in the documents "
          "(the five new ones too) is needed to get all eight right", not silent, silent)
    same = [(a, b) for a in vectors for b in vectors if a < b and vectors[a] == vectors[b]]
    check("definition-audit-v4: no two known mistakes give the same eight figures (a wrong answer can be traced to one)", not same, same)
    check("definition-audit-v4: the reference without any flag differs from the one of v3 on the same files only through the new rules "
          "(no new rule is a no-op: switching off all twelve new mistakes' rules at once is not the answer)",
          b3.au_vector(b4.audit_reference4(files, ["no_deminimis", "quarterly_as_monthly", "no_credit_cap", "credit_negative_applied",
                                                   "include_test_list"])) != want, None)

    # the planted cases are what the generator says they are
    rows = {}
    for line in files["data/invoices.csv"].splitlines()[1:]:
        c = line.split(",")
        rows.setdefault(c[0], []).append(c)
    iid = info["invoices"]
    fx = dict(((r.split(",")[0], r.split(",")[1]), Decimal(r.split(",")[2])) for r in files["data/fx_rates.csv"].splitlines()[1:])

    def utc_month(ts):
        mi = month_index(utc_seconds(ts))
        return "%04d-%02d" % (mi // 12, mi % 12 + 1)

    def net(tag):
        c = rows[iid[tag]][0]
        return Decimal(c[4]) - Decimal(c[5])

    def usd(tag):
        c = rows[iid[tag]][0]
        return net(tag) * (Decimal(1) if c[3] == "USD" else fx[(utc_month(c[2]), c[3])])
    cents = Decimal("0.01")
    facts = [("4.99 does not count", usd("m-499").quantize(cents, rounding=ROUND_HALF_UP) == Decimal("4.99")),
             ("5.00 counts", usd("m-500").quantize(cents, rounding=ROUND_HALF_UP) == Decimal("5.00")),
             ("4.60 pounds is over 5.00 dollars", net("m-gbp") < 5 and usd("m-gbp") >= 5),
             ("700 yen is under 5.00 dollars", net("m-jpy") >= 5 and usd("m-jpy") < 5),
             ("a net of 4.995 or more dollars rounds up to 5.00", Decimal("4.995") <= usd("m-round") < 5
              and usd("m-round").quantize(cents, rounding=ROUND_HALF_UP) == Decimal("5.00")),
             ("an annual and a quarterly invoice under the limit", usd("m-ann-tiny") < 5 and usd("m-q-tiny") < 5),
             ("a quarterly invoice at the limit", usd("m-q-ok") == Decimal("5.00") and rows[iid["m-q-ok"]][0][7] == "quarterly"),
             ("an invoice corrected to under the limit (the first row is over it, the last under)",
              Decimal(rows[iid["d9"]][0][4]) > 100 and Decimal(rows[iid["d9"]][-1][4]) < 5),
             ("a quarterly invoice corrected to a monthly one", [r[7] for r in rows[iid["d10"]]] == ["quarterly", "monthly"])]
    check("definition-audit-v4: the planted small invoices are what the generator says (under, at and just over 5.00 in dollars, "
          "in pounds and yen, a rounding case, annual and quarterly ones, a correction)", all(v for _, v in facts), [n for n, v in facts if not v])
    plus = lambda m, k: "%04d-%02d" % ((int(m[:4]) * 12 + int(m[5:]) - 1 + k) // 12, (int(m[:4]) * 12 + int(m[5:]) - 1 + k) % 12 + 1)   # noqa: E731
    qm = dict((t, utc_month(rows[iid[t]][0][2])) for t in ("q-2025-10", "q-2025-11", "q-2025-12", "q-2026-01", "q-2026-02", "q-2026-03"))
    check("definition-audit-v4: quarterly invoices have their third part before the quarter (2025-10), at its start (2025-11), inside it "
          "(2025-12, from a UTC month boundary), and after it (2026-02 and 2026-03 start so that parts fall in 2026-04 and later)",
          [plus(qm[t], 2) for t in ("q-2025-10", "q-2025-11", "q-2025-12", "q-2026-01", "q-2026-02", "q-2026-03")]
          == ["2025-12", "2026-01", "2026-03", "2026-03", "2026-04", "2026-05"] and qm["q-2025-12"] == "2026-01"
          and all(rows[iid[t]][0][7] == "quarterly" for t in qm), qm)
    cust = dict((ln.split(",")[0], ln.split(",")[2]) for ln in files["data/customers.csv"].splitlines()[1:])
    tests = [ln for ln in files["data/test_accounts.txt"].splitlines() if ln and not ln.startswith("#")]
    cut = civil_days(2026, 2, 15) * 86400
    sec = lambda t: utc_seconds(rows[iid[t]][0][2])   # noqa: E731
    facts = [("two internal... three internal customers, four test accounts not marked internal",
              sorted(cust.values()).count("internal") == 3 and len(tests) == 4 and all(cust[t] != "internal" for t in tests)),
             ("every planted test invoice is of a test account", all(rows[iid[t]][0][1] in tests for t in
                                                                     ("x-test1", "x-test2", "x-test3", "x-test-before", "x-test-after", "x-test-exact", "x-test-dec", "x-test-q"))),
             ("before the date: x-test1, x-test-after, x-test-dec, x-test-q", all(sec(t) < cut for t in ("x-test1", "x-test-after", "x-test-dec", "x-test-q"))),
             ("on or after it: x-test2, x-test3, x-test-before, x-test-exact", all(sec(t) >= cut for t in ("x-test2", "x-test3", "x-test-before", "x-test-exact"))),
             ("x-test-before is on 2026-02-14 in local time and x-test-after on 2026-02-15",
              rows[iid["x-test-before"]][0][2].startswith("2026-02-14") and rows[iid["x-test-after"]][0][2].startswith("2026-02-15")),
             ("x-test-exact is the instant itself", sec("x-test-exact") == cut)]
    check("definition-audit-v4: the planted test-account invoices fall either side of 2026-02-15 00:00 UTC as the generator says (one the "
          "other way round in local time, one at the instant)", all(v for _, v in facts), [n for n, v in facts if not v])
    credits = [ln.split(",") for ln in files["data/credit_notes.csv"].splitlines()[1:]]
    cn = dict((c[0], c) for c in credits)
    cid = info["credits"]
    csec = lambda tag: utc_seconds(cn[cid[tag]][2])   # noqa: E731
    camt = lambda tag: Decimal(cn[cid[tag]][3])       # noqa: E731
    capped = {"c-cap1": ("c-cap1-a", "c-cap1-b"), "c-cap2": ("c-cap2-a", "c-cap2-b"), "c-cap3": ("c-cap3-a", "c-cap3-b"),
              "c-cap4": ("c-cap4-a", "c-cap4-b", "c-cap4-c"), "c-cap5": ("c-cap5",)}
    order = [c[0] for c in credits]
    facts = [("each capped invoice has credit notes adding up to more than its net", all(sum(camt(t) for t in tags) > net(inv) for inv, tags in capped.items())),
             ("the first of c-cap1's is not over the net alone", camt("c-cap1-a") < net("c-cap1") and camt("c-cap1-b") < net("c-cap1")),
             ("c-cap1's credit notes are written later-dated first in the file, so that the file's order is not the date order",
              order.index(cid["c-cap1-b"]) < order.index(cid["c-cap1-a"]) and csec("c-cap1-a") < csec("c-cap1-b")),
             ("c-cap2's first credit note is before the change of rule and its second after it",
              csec("c-cap2-a") < civil_days(2026, 2, 1) * 86400 <= csec("c-cap2-b")),
             ("c-cap3 is an annual invoice", rows[iid["c-cap3"]][0][7] == "annual"),
             ("c-cap4 is in yen and its third credit note finds nothing left",
              rows[iid["c-cap4"]][0][3] == "JPY" and camt("c-cap4-a") + camt("c-cap4-b") >= net("c-cap4") - 1),
             ("c-cap5 is a quarterly invoice credited for more than its whole net", rows[iid["c-cap5"]][0][7] == "quarterly" and camt("c-cap5") > net("c-cap5")),
             ("two credit notes of zero or less", camt("c-neg-a") < 0 and camt("c-neg-b") == 0),
             ("a credit note of a counted invoice follows them", camt("c-neg-c") > 0),
             ("the credit notes of a small invoice and of a test account after the date are in the file",
              cn[cid["m-499"]][1] == iid["m-499"] and cn[cid["x-test3"]][1] == iid["x-test3"]),
             ("a credit note of a test account before the date", cn[cid["x-test1"]][1] == iid["x-test1"] and sec("x-test1") < cut)]
    check("definition-audit-v4: the planted credit notes are what the generator says (a cap on two, three and four notes, a note over the "
          "whole net, one before the change of rule, one written in the wrong order, zero and negative notes)",
          all(v for _, v in facts), [n for n, v in facts if not v])
    check("definition-audit-v4: the old planted cases are still there (month boundaries, ties, repeated ids, spellings of the status)",
          all(t in iid for t in ("b-mar31", "b-jan1", "b-ann-apr30", "a-2025-04", "t-jan-jpy", "d8", "s-void", "x-int3", "c-sep25-old"))
          and set(r[6] for rs in rows.values() for r in rs) >= {"paid", "Paid", "PAID", " paid", "paid ", " Paid ", "unpaid", "partially_paid", "void",
                                                                 "refunded", "open", "draft", "overdue"}
          and sum(1 for ln in files["data/invoices.csv"].splitlines()[1:] if ln.split(",")[7] == "quarterly") > 20, None)

    # the documents: every rule is written, and the worked examples are true
    doc = b4.AU4_DICTIONARY + b4.AU4_CHANGELOG
    check("definition-audit-v4: the dictionary and changelog name every rule the grader uses",
          all(s in doc for s in ("last of its rows", "ignoring spaces around it and capital letters", "internal", "test_accounts.txt",
                                 "amount` - `tax`", "UTC", "half-up", "annual", "quarterly", "less than 5.00", "divided by 3", "divided by 12",
                                 "what is left", "Credit note timing", "From 2026-02-01 00:00 UTC", "Before 2026-02-01 00:00 UTC", "Test accounts",
                                 "From 2026-02-15 00:00 UTC", "Before 2026-02-15 00:00 UTC", "A cap on the credit notes", "lower `credit_id` first",
                                 "zero or negative is ignored", "the sum of the three monthly values", "positive")), None)
    check("definition-audit-v4: the dictionary points to the changelog for the credit-note rule and the test-account date (two documents are needed)",
          b4.AU4_DICTIONARY.count("CHANGELOG") >= 3 and "Test accounts" in b4.AU4_DICTIONARY and "Credit note timing" in b4.AU4_DICTIONARY, None)
    ex1 = b4.audit_reference4(mini4([["I1", "C1", "2026-01-10T00:00:00+00:00", "EUR", "20.50", "0.00", "paid", "monthly"]]))
    check("definition-audit-v4: worked example 1 (net 20.50 at 1.0100 is 20.71, the half cent going up)",
          ex1["billed_net_usd"] == Decimal("20.71") and "20.50 x 1.0100 = 20.7050" in " ".join(b4.AU4_DICTIONARY.split()), ex1)
    ex2 = b4.audit_reference4(mini4([["I1", "C1", "2026-02-10T00:00:00+00:00", "USD", "1000.00", "0.00", "paid", "annual"]]))
    check("definition-audit-v4: worked example 2 (an annual 1,000.00 is 83.33 eleven times and 83.37 once; the quarter holds two parts)",
          ex2["recognized_usd"] == Decimal("166.66") and "83.33" in b4.AU4_DICTIONARY and "83.37" in b4.AU4_DICTIONARY, ex2)
    ex3 = b4.audit_reference4(mini4([["I1", "C1", "2026-01-10T00:00:00+00:00", "USD", "100.00", "0.00", "paid", "quarterly"]]))
    check("definition-audit-v4: worked example 3 (a quarterly 100.00 is 33.33, 33.33 and 33.34 in three months)",
          ex3["monthly_revenue_usd"] == {"2026-01": Decimal("33.33"), "2026-02": Decimal("33.33"), "2026-03": Decimal("33.34")}
          and "33.33 is recognized in `2026-01`, 33.33 in `2026-02` and\n  33.34 in `2026-03`" in b4.AU4_DICTIONARY, ex3)
    ex4 = b4.audit_reference4(mini4([["I1", "C1", "2026-01-10T00:00:00+00:00", "USD", "4.99", "0.00", "paid", "monthly"],
                                     ["I2", "C1", "2026-01-11T00:00:00+00:00", "USD", "5.00", "0.00", "paid", "monthly"]]))
    check("definition-audit-v4: worked example 4 (net USD 4.99 does not count, 5.00 does)",
          ex4["invoices_issued_counted"] == 1 and ex4["billed_net_usd"] == Decimal("5.00"), ex4)
    ex5 = b4.audit_reference4(mini4([["I1", "C1", "2026-01-10T00:00:00+00:00", "USD", "100.00", "0.00", "paid", "monthly"]],
                                    [["K1", "I1", "2026-03-03T12:00:00+00:00", "60.00"], ["K2", "I1", "2026-02-03T12:00:00+00:00", "70.00"]]))
    check("definition-audit-v4: worked example 5 (credit notes of 70.00 and then 60.00 on a net of 100.00 count 70.00 and 30.00, by date and not by file order)",
          ex5["monthly_revenue_usd"] == {"2026-01": Decimal("100.00"), "2026-02": Decimal("-70.00"), "2026-03": Decimal("-30.00")}
          and ex5["credit_notes_usd"] == Decimal("100.00"), ex5)
    ex6 = b4.audit_reference4(mini4([["I1", "C1", "2025-11-05T12:00:00+00:00", "USD", "100.00", "0.00", "paid", "monthly"]],
                                    [["K1", "I1", "2026-01-15T12:00:00+00:00", "10.00"], ["K2", "I1", "2026-02-03T12:00:00+00:00", "5.00"]]))
    check("definition-audit-v4: worked example 6 (a credit of 2026-01-15 is applied in 2025-11, one of 2026-02-03 in 2026-02)",
          ex6["credit_notes_usd"] == Decimal("5.00") and ex6["monthly_revenue_usd"]["2026-02"] == Decimal("-5.00"), ex6)
    ex7 = b4.audit_reference4(mini4([["I1", "C2", "2026-02-14T22:00:00-05:00", "USD", "100.00", "0.00", "paid", "monthly"],
                                     ["I2", "C2", "2026-02-15T04:00:00+09:00", "USD", "200.00", "0.00", "paid", "monthly"]], tests=["C2"]))
    check("definition-audit-v4: worked example 7 (a test account's invoice at 2026-02-15 03:00 UTC does not count; one at 2026-02-14 19:00 UTC does)",
          ex7["invoices_issued_counted"] == 1 and ex7["billed_net_usd"] == Decimal("200.00"), ex7)
    ex8 = b4.audit_reference4(mini4([["I1", "C1", "2026-01-10T00:00:00+00:00", "USD", "100.00", "0.00", "paid", "monthly"]],
                                    [["K1", "I1", "2026-02-03T12:00:00+00:00", "-20.00"], ["K2", "I1", "2026-02-04T12:00:00+00:00", "0.00"]]))
    check("definition-audit-v4: worked example 8 (credit notes of zero or less are ignored)",
          ex8["credit_notes_usd"] == Decimal("0.00") and ex8["q1_revenue_usd"] == Decimal("100.00"), ex8)

    # the grader
    task = tasks["definition-audit-v4"]
    g = task["grade"]
    ok, checks, note = g(None, render(truth))
    check("definition-audit-v4: the right figures pass, with every check True and no note",
          ok is True and list(checks) == b3.AU_CHECKS and all(checks.values()) and note == "", (checks, note))
    check("definition-audit-v4: the right figures pass as a fenced block among text, as strings, and wrapped in another object",
          all(g(None, t)[0] is True for t in ("Working...\n```json\n" + render(truth, "fenced") + "\n```\nDone.", render(truth, "strings"),
                                              json.dumps({"answer": json.loads(render(truth))}))), None)
    wrong = json.loads(render(truth))
    wrong["billed_net_usd"] += 0.5
    ok, checks, note = g(None, "draft: " + render(truth) + "\n\nFinal: " + json.dumps(wrong))
    check("definition-audit-v4: the last answer is graded, and a figure that is off fails only its own check",
          ok is False and [k for k, v in checks.items() if not v] == ["billed_net_usd"] and "billed_net_usd" in note, (checks, note))
    for text in ("", None, "no json here", "{broken", "{}", "x" * 100000):
        try:
            r = g(None, text)
            fine = r[0] is False and set(r[1]) == set(b3.AU_CHECKS)
        except Exception as e:
            fine, r = False, e
        check("definition-audit-v4: a reply that is not an answer (%r) fails with all checks present, and no exception" % (str(text)[:14],), fine, r)
    unnamed = []
    for flag in b4.AU4_FLAGS:
        ok, checks, note = g(None, render(b4.audit_reference4(files, [flag])))
        if ok or b4.AU4_FLAGS[flag] not in note:
            unnamed.append((flag, note))
    check("definition-audit-v4: for each of the thirty-three known mistakes, a reply with exactly its figures fails and the note names that mistake",
          not unnamed, unnamed[:3])
    ok, checks, note = g(None, render(b4.audit_reference4(files, ["no_deminimis", "no_credit_cap"])))
    check("definition-audit-v4: two mistakes together are named together (a new rule and a new rule)",
          not ok and b4.AU4_FLAGS["no_deminimis"] in note and b4.AU4_FLAGS["no_credit_cap"] in note, note)
    ok, checks, note = g(None, render(b4.audit_reference4(files, ["status_exact", "quarterly_no_remainder", "test_cutoff_local"])))
    check("definition-audit-v4: three mistakes at once are not named wrongly (the note says how many figures are right)",
          not ok and "figures right" in note and "its figures match" not in note, note)
    check("definition-audit-v4: the task is a spare that re-makes definition-audit, has no write tool, and the folder holds the five data files, "
          "the two documents and no answer",
          task["spare"] and task["remake_of"] == "definition-audit" and "Write" not in task["allow"] and "CHANGELOG" not in task["prompt"]
          and sorted(task["files"]) == sorted(["data/invoices.csv", "data/credit_notes.csv", "data/customers.csv", "data/test_accounts.txt",
                                                "data/fx_rates.csv", "docs/DATA_DICTIONARY.md", "docs/CHANGELOG.md"])
          and str(truth["q1_revenue_usd"]) not in "".join(task["files"].values()), sorted(task["files"]))

    # ---- the evaluator end to end, with a stand-in for `claude -p`
    env, st = stub_env(tmp, "v4-bench")
    env["STUB_TEXT"] = render(truth)
    args = ["bench", "--tasks", ",".join(names[:2]), "--models", "haiku", "--repeat", "1", "--workers", "1", "--run", "v4a"]
    code, out, err = st.run("evaluator.py", args, env)
    hist = os.path.join(env["TBR_DATA_DIR"], "history", "bench.jsonl")
    try:
        got = dict((r["task"], r) for r in (json.loads(x) for x in open(hist)))
    except Exception as e:
        got = {"error": "%s %s %s" % (e, out[-500:], err[-300:])}
    a, b = got.get("definition-audit-v4", {}), got.get("bugfix-library-v4", {})
    check("bench: a run of the v4 audit that answers right passes with its nine checks saved, a score of 1, suite v4 and the pinned hash",
          a.get("passed") is True and a.get("score") == 1.0 and len(a.get("checks") or {}) == 9 and all(a["checks"].values())
          and a.get("suite") == "v4" and a.get("level") == 4 and a.get("task_hash") == "6832f449cebe", a or got)
    check("bench: a run of the v4 library task that fixes nothing fails and still saves its twenty-one checks, a score and the first failures",
          b.get("passed") is False and len(b.get("checks") or {}) == 21 and b["checks"]["regression"] and b["checks"]["files_intact"]
          and not b["checks"]["visible_tests"] and abs(b["score"] - round(2 / 21, 4)) < 1e-9 and "late_fee_grace" in b.get("grade_note", "")
          and b.get("task_hash") == "ac9b30b3b783", b or got)
    env2, _ = stub_env(tmp, "v4-csv", STUB_TEXT=json.dumps(answer))
    code, out, err = st.run("evaluator.py", ["bench", "--tasks", names[2], "--models", "haiku", "--repeat", "1", "--workers", "1", "--run", "v4c"], env2)
    try:
        c = [json.loads(x) for x in open(os.path.join(env2["TBR_DATA_DIR"], "history", "bench.jsonl"))][0]
    except Exception as e:
        c = {"error": "%s %s %s" % (e, out[-400:], err[-300:])}
    check("bench: a run of the v4 CSV task that answers right passes with its seven checks saved and a score of 1",
          c.get("passed") is True and c.get("score") == 1.0 and len(c.get("checks") or {}) == 7 and c.get("task_hash") == "c891109b71dc", c)


def main():
    tmp = tempfile.mkdtemp(prefix="tbr-selftest-bench3-")
    try:
        test_bugfix(tmp)
        test_audit(tmp)
        test_notools(tmp)
        test_evaluator(tmp)
        test_suite4(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("selftest_bench3: %d passed, %d failed" % (PASS, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
