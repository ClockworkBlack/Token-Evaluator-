#!/usr/bin/env python3
"""Builds the eight task folders for the request-count prediction test (deterministic).

  python3 build.py <folder>      writes <folder>/<task>/... and <folder>/expected.json

The expected answers stay outside the task folders, so a session never sees them.
"""
import csv
import io
import json
import os
import random
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))

PROMPTS = {
    "t1-count": "Count the log lines in data/app.log whose level is ERROR. Reply with the number only.",
    "t2-top-ips": "Write out/top_ips.csv with the header ip,requests listing the 5 IP addresses with the most "
                  "requests in data/access.log, most first.",
    "t3-sales": "Clean the three regional sales CSVs in data/ (drop rows with missing units, trim prices), merge "
                "them into out/merged.csv with a region column, then write out/summary.md with revenue totals by "
                "region, out/top_skus.csv with the 10 highest-revenue SKUs and their revenue, and out/monthly.csv "
                "with revenue per month.",
    "t4-bugfix": "The tests in tests/ fail. Fix the code in inv/ (do not change the tests) until "
                 "`python3 -m unittest discover -s tests` passes.",
    "t5-rename": "Rename the function calc_total to compute_total everywhere in this project (definition, imports, "
                 "calls, documentation), then run `python3 -m unittest discover -s tests` to confirm it still passes.",
    "t6-json-csv": "Combine the four JSON files in data/ into out/users.csv with the columns "
                   "id,name,email,signup_date,plan,tag_count, sorted by id.",
    "t7-readme": "Write README.md for tools/dedupe.py: what it does, every command-line option with its default, "
                 "and two usage examples.",
    "t8-feature": "Add a --json flag to wc_tool/cli.py that prints the counts as a JSON object with the keys lines, "
                  "words and chars instead of the plain text line. Keep the existing tests passing and add a test "
                  "for the new flag.",
}


def w(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def t1(root, rnd):
    levels = ["INFO"] * 6 + ["DEBUG"] * 3 + ["WARN"] * 2 + ["ERROR"]
    msgs = ["request served", "cache refreshed", "no ERROR found in batch", "retrying after ERROR response",
            "user signed in", "disk check ok", "job finished", "connection reset"]
    lines, n = [], 0
    for i in range(3000):
        lv = rnd.choice(levels)
        n += lv == "ERROR"
        lines.append("2026-11-%02d %02d:%02d:%02d %s %s" % (1 + i // 125, rnd.randrange(24), rnd.randrange(60),
                                                             rnd.randrange(60), lv, rnd.choice(msgs)))
    w(root, "data/app.log", "\n".join(lines) + "\n")
    return {"errors": n}


def t2(root, rnd):
    ips = ["10.0.%d.%d" % (rnd.randrange(4), rnd.randrange(1, 250)) for _ in range(60)]
    weights = [400, 330, 270, 215, 165] + [rnd.randrange(5, 60) for _ in range(55)]
    counts, lines = {}, []
    for ip, k in zip(ips, weights):
        counts[ip] = counts.get(ip, 0) + k
        lines += ['%s - - [06/Dec/2026:10:%02d:%02d +0000] "GET /p/%d HTTP/1.1" 200 %d' % (
            ip, rnd.randrange(60), rnd.randrange(60), rnd.randrange(900), rnd.randrange(200, 9000)) for _ in range(k)]
    rnd.shuffle(lines)
    w(root, "data/access.log", "\n".join(lines) + "\n")
    top = sorted(counts.items(), key=lambda kv: -kv[1])[:6]
    assert len(set(c for _ip, c in top)) == 6, "ties in the top 6"
    return {"top": [[ip, c] for ip, c in top[:5]]}


def t3(root, rnd):
    src = os.path.join(REPO, "tests", "e2e", "data")
    os.makedirs(os.path.join(root, "data"), exist_ok=True)
    for n in os.listdir(src):
        shutil.copy(os.path.join(src, n), os.path.join(root, "data", n))
    with open(os.path.join(REPO, "tests", "reference", "ref.json"), encoding="utf-8") as f:
        return json.load(f)


def t4(root, rnd):
    w(root, "inv/__init__.py", "")
    w(root, "inv/stock.py", '''"""Stock levels."""


def needs_reorder(on_hand, threshold):
    """True when stock is at or below the reorder threshold."""
    return on_hand < threshold


def after_sale(on_hand, sold):
    """Stock left after a sale; never below zero."""
    return max(0, on_hand - sold)
''')
    w(root, "inv/pricing.py", '''"""Prices in whole cents."""


def discounted(price_cents, percent):
    """Price after a percentage discount, rounded to the nearest cent."""
    return price_cents - price_cents * percent // 100


def line_total(price_cents, units, percent=0):
    """Total for a line: the discount applies once, to the unit price."""
    unit = discounted(price_cents, percent)
    return discounted(unit * units, percent)
''')
    w(root, "inv/report.py", '''"""Reports built from stock and pricing."""
from inv.pricing import line_total
from inv.stock import needs_reorder


def reorder_list(items):
    """Names of items to reorder, most urgent (lowest stock) first."""
    due = [i for i in items if needs_reorder(i["on_hand"], i["threshold"])]
    return [i["name"] for i in sorted(due, key=lambda i: i["on_hand"], reverse=True)]


def order_value(lines):
    """Sum of line totals in cents."""
    return sum(line_total(l["price"], l["units"], l.get("discount", 0)) for l in lines)
''')
    w(root, "tests/test_inv.py", '''import unittest

from inv import pricing, report, stock


class StockTests(unittest.TestCase):
    def test_reorder_at_threshold(self):
        self.assertTrue(stock.needs_reorder(5, 5))

    def test_reorder_below(self):
        self.assertTrue(stock.needs_reorder(2, 5))

    def test_no_reorder_above(self):
        self.assertFalse(stock.needs_reorder(6, 5))

    def test_after_sale_floor(self):
        self.assertEqual(stock.after_sale(3, 10), 0)


class PricingTests(unittest.TestCase):
    def test_discount_rounds_to_nearest(self):
        self.assertEqual(pricing.discounted(999, 15), 849)

    def test_line_total_discount_once(self):
        self.assertEqual(pricing.line_total(1000, 3, 10), 2700)

    def test_line_total_no_discount(self):
        self.assertEqual(pricing.line_total(250, 4), 1000)


class ReportTests(unittest.TestCase):
    def test_reorder_list_most_urgent_first(self):
        items = [{"name": "a", "on_hand": 4, "threshold": 5}, {"name": "b", "on_hand": 1, "threshold": 5},
                 {"name": "c", "on_hand": 9, "threshold": 5}, {"name": "d", "on_hand": 5, "threshold": 5}]
        self.assertEqual(report.reorder_list(items), ["b", "a", "d"])

    def test_order_value(self):
        lines = [{"price": 1000, "units": 3, "discount": 10}, {"price": 999, "units": 1, "discount": 15}]
        self.assertEqual(report.order_value(lines), 2700 + 849)


if __name__ == "__main__":
    unittest.main()
''')
    return {}


def t5(root, rnd):
    w(root, "shop/__init__.py", "from shop.totals import calc_total, calc_total_tax\n")
    w(root, "shop/totals.py", '''"""Order totals."""


def calc_total(lines):
    """Sum of price * units over the lines."""
    return sum(l["price"] * l["units"] for l in lines)


def calc_total_tax(lines, rate):
    """Tax on the order total. Uses calc_total."""
    return round(calc_total(lines) * rate, 2)
''')
    w(root, "shop/cart.py", '''from shop.totals import calc_total


class Cart:
    def __init__(self):
        self.lines = []

    def add(self, price, units):
        self.lines.append({"price": price, "units": units})

    def total(self):
        return calc_total(self.lines)
''')
    w(root, "shop/invoice.py", '''import shop.totals as totals


def invoice_text(lines, rate):
    """Uses calc_total and calc_total_tax from shop.totals."""
    net = totals.calc_total(lines)
    tax = totals.calc_total_tax(lines, rate)
    return "net %.2f tax %.2f gross %.2f" % (net, tax, net + tax)
''')
    w(root, "scripts/report.py", '''import json
import sys

from shop import calc_total

if __name__ == "__main__":
    print(calc_total(json.load(open(sys.argv[1]))))
''')
    w(root, "README.md", "# shop\n\n`calc_total(lines)` returns the order total. `calc_total_tax(lines, rate)` "
                         "returns the tax.\n\n    from shop import calc_total\n")
    w(root, "tests/test_shop.py", '''import unittest

from shop import calc_total, calc_total_tax
from shop.cart import Cart
from shop.invoice import invoice_text

LINES = [{"price": 2.5, "units": 4}, {"price": 10, "units": 1}]


class ShopTests(unittest.TestCase):
    def test_calc_total(self):
        self.assertEqual(calc_total(LINES), 20)

    def test_tax(self):
        self.assertEqual(calc_total_tax(LINES, 0.2), 4.0)

    def test_cart(self):
        c = Cart()
        c.add(3, 2)
        self.assertEqual(c.total(), 6)

    def test_invoice(self):
        self.assertEqual(invoice_text(LINES, 0.2), "net 20.00 tax 4.00 gross 24.00")


if __name__ == "__main__":
    unittest.main()
''')
    return {}


def t6(root, rnd):
    plans = ["free", "pro", "team"]
    tags = ["beta", "newsletter", "admin", "trial", "partner"]
    ids = list(range(1001, 1121))
    rnd.shuffle(ids)
    rows = []
    for k in range(4):
        part = []
        for i in ids[k * 30:(k + 1) * 30]:
            name = "User %d" % i if i % 7 else 'Lee, "Sam" %d' % i
            rec = {"id": i, "name": name, "email": "u%d@example.com" % i,
                   "signup": {"date": "2026-%02d-%02d" % (1 + i % 12, 1 + i % 28), "plan": rnd.choice(plans)},
                   "tags": rnd.sample(tags, rnd.randrange(0, 4))}
            part.append(rec)
            rows.append([i, name, rec["email"], rec["signup"]["date"], rec["signup"]["plan"], len(rec["tags"])])
        w(root, "data/users_%d.json" % (k + 1), json.dumps(part, indent=1))
    return {"rows": [[str(c) for c in r] for r in sorted(rows)]}


def t7(root, rnd):
    w(root, "tools/dedupe.py", '''#!/usr/bin/env python3
"""Remove duplicate rows from a CSV file."""
import argparse
import csv
import sys


def dedupe(rows, key, keep, ignore_case):
    seen, order = {}, []
    for row in rows:
        k = tuple((row[c] or "").strip() for c in key)
        if ignore_case:
            k = tuple(x.lower() for x in k)
        if k not in seen:
            order.append(k)
            seen[k] = row
        elif keep == "last":
            seen[k] = row
    return [seen[k] for k in order]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", help="CSV file to read")
    ap.add_argument("--key", default="email", help="comma-separated columns that identify a row")
    ap.add_argument("--keep", choices=("first", "last"), default="first", help="which duplicate to keep")
    ap.add_argument("--ignore-case", action="store_true", help="compare keys without regard to case")
    ap.add_argument("--output", default="-", help="file to write, or - for standard output")
    ap.add_argument("--stats", action="store_true", help="print how many rows were removed to standard error")
    a = ap.parse_args(argv)
    with open(a.input, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        fields = reader.fieldnames or []
    key = [c.strip() for c in a.key.split(",") if c.strip()]
    missing = [c for c in key if c not in fields]
    if missing:
        sys.exit("unknown key column: %s" % ", ".join(missing))
    kept = dedupe(rows, key, a.keep, a.ignore_case)
    out = sys.stdout if a.output == "-" else open(a.output, "w", newline="", encoding="utf-8")
    wr = csv.DictWriter(out, fieldnames=fields, lineterminator="\\n")
    wr.writeheader()
    wr.writerows(kept)
    if a.stats:
        sys.stderr.write("removed %d of %d rows\\n" % (len(rows) - len(kept), len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
''')
    return {"options": ["--key", "--keep", "--ignore-case", "--output", "--stats"],
            "defaults": ["email", "first"]}


def t8(root, rnd):
    w(root, "wc_tool/__init__.py", "")
    w(root, "wc_tool/core.py", '''def count(text):
    """(lines, words, chars) of a text."""
    return len(text.splitlines()), len(text.split()), len(text)
''')
    w(root, "wc_tool/cli.py", '''import argparse
import sys

from wc_tool.core import count


def main(argv=None):
    ap = argparse.ArgumentParser(description="Count lines, words and characters.")
    ap.add_argument("file")
    a = ap.parse_args(argv)
    with open(a.file, encoding="utf-8") as f:
        lines, words, chars = count(f.read())
    print("%d %d %d %s" % (lines, words, chars, a.file))
    return 0


if __name__ == "__main__":
    sys.exit(main())
''')
    w(root, "tests/test_cli.py", '''import contextlib
import io
import os
import tempfile
import unittest

from wc_tool import cli


class CliTests(unittest.TestCase):
    def run_cli(self, text, *flags):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "s.txt")
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                cli.main(list(flags) + [p])
            return buf.getvalue(), p

    def test_plain(self):
        out, p = self.run_cli("one two\\nthree\\n")
        self.assertEqual(out, "2 3 14 %s\\n" % p)


if __name__ == "__main__":
    unittest.main()
''')
    w(root, "sample.txt", "alpha beta gamma\ndelta\n\nepsilon zeta\n")
    return {"sample": {"lines": 4, "words": 6, "chars": 37}}


BUILDERS = [("t1-count", t1), ("t2-top-ips", t2), ("t3-sales", t3), ("t4-bugfix", t4), ("t5-rename", t5),
            ("t6-json-csv", t6), ("t7-readme", t7), ("t8-feature", t8)]


def build(dest):
    expected = {}
    for i, (name, fn) in enumerate(BUILDERS):
        root = os.path.join(dest, name)
        shutil.rmtree(root, ignore_errors=True)
        os.makedirs(root)
        expected[name] = fn(root, random.Random(1000 + i))
    with open(os.path.join(dest, "expected.json"), "w", encoding="utf-8") as f:
        json.dump(expected, f, indent=1)
    return expected


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    build(sys.argv[1])
    print("built %d tasks in %s" % (len(BUILDERS), sys.argv[1]))
