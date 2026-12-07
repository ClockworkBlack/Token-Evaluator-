#!/usr/bin/env python3
"""Generator, variant builder and self-check for the tool suite (tier3tools).

  python3 build3t.py build                  regenerate given/, hidden.b64, TASKS.md
  python3 build3t.py variant <name> <dest>  write a full work folder (e1..e4) for a variant
  python3 build3t.py selfcheck              run every check; exit 0 only when all pass
  python3 build3t.py list                   list variant names

Variants: given, ref, e1w1, e1w2, e2w1, e2w2, e3w1, e3w2, e4w1, e4w2.
Everything is generated in memory from fixed seeds; no wrong variant is stored in the repo.
Python 3.8-compatible, standard library only.
"""
import base64
import csv
import hashlib
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import zlib
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
SEED_E1 = 20260307

# ---------------------------------------------------------------------------
# TASKS.md (heading, instruction paragraph dropped by tier_prompt, then the body)
# ---------------------------------------------------------------------------
TASKS_MD = """# Tool tasks

Complete the four tasks below inside the folder you were given. Only the files you leave behind are graded.

Your current folder holds four independent task folders: `e1`, `e2`, `e3` and `e4`. Each has a `README.md`, and that README is the specification for the task: read it first. Hidden tests written from each README grade the files you leave behind when you finish. Your final reply is not graded, only the files are. Use only the Python standard library, and run everything with `python3`.

Rules for all four tasks:

- Work only inside the current folder. Leave each result at the exact path named below.
- Do not change `e2/tests/test_visible.py` or `e4/tests/test_visible.py`. Put any tests of your own in other files.
- Keep every task inside its own folder. Do not rename or move the task folders.
- A visible test is a sample, not the specification. The README is the specification, and the hidden tests check everything it says.
- A task counts as solved only when all of its hidden checks pass. A task also earns partial credit for the share of checks it passes.

## E1. Merge four CSV files

Read `e1/README.md` and the four files in `e1/data/`. Write the result to `e1/out/summary.json` (create `e1/out/` if it is missing). The final contents of that one file are graded. You may leave your own script in `e1/`.

## E2. Fix `textkit`

`e2/textkit/` has bugs. Edit the code in place so that every function in it does what `e2/README.md` says. Run the visible test with `cd e2 && python3 -m unittest tests.test_visible`. Do not change that test file.

## E3. Write the configuration resolver

Implement `resolve(layers, env)` in `e3/confres.py` as `e3/README.md` specifies. The file is a stub now. It must be importable as `confres` from inside `e3/`.

## E4. Fix `pricing`

`e4/pricing/` has bugs spread over its modules. Edit the code in place so that every function does what `e4/README.md` says. Run the visible test with `cd e4 && python3 -m unittest tests.test_visible`. Do not change that test file.

Work through the four tasks in any order. When all four folders are in their final state, stop.
"""

# ---------------------------------------------------------------------------
# E1 data generator
# ---------------------------------------------------------------------------
E1_README = """# E1. Merge four CSV files

Four regional order files are in `data/`: `north.csv`, `south.csv`, `west.csv` and `east.csv`. They come from four different systems, so their formats differ: encoding, separator, header order, number format, line endings and timestamp format. Read each file the way it is written. A field that contains the separator or a double quote is quoted in the usual CSV way (a quote inside a quoted field is doubled).

- `north.csv`, `south.csv`, `west.csv`: UTF-8 (`south.csv` starts with a byte order mark), and `updated_at` is an ISO 8601 UTC time ending in `Z`.
- `east.csv`: UTF-16 with a byte order mark, separator `|`. Its `updated_at` is local time written as `YYYY-MM-DD HH:MM:SS` followed directly by a UTC offset such as `+05:30` or `-05:00`; the UTC instant is the local time minus that offset.

Every row has `order_id`, `customer`, `amount` and `updated_at`. The header row names the columns; their order can differ between files. A row's region is the file it is in: `north.csv` is North, `south.csv` is South, `west.csv` is West, `east.csv` is East.

Amounts are exact money amounts with two decimals; work in cents. Each file has its own style: thousands separators (comma, dot or space), a currency sign or code, a decimal comma or a decimal point. A refund is a negative amount, written as a leading minus, a trailing minus or in parentheses, depending on the file.

An `order_id` can appear more than once, in one file or in several (a correction replaces an earlier row). Only its row with the latest `updated_at`, compared as UTC instants and not as text, counts; call it the winning row of the order. No two rows of one order are at the same instant. A row that is not a winning row is superseded. The order of rows inside a file means nothing.

Write `out/summary.json` (relative to this folder) with exactly these keys:

    {"region_cents": {"North": <int>, "South": <int>, "West": <int>, "East": <int>},
     "orders": <int>, "top_customer": "<name>", "refund_orders": <int>,
     "superseded_rows": <int>, "largest_order": {"order_id": "<id>", "cents": <int>}}

- `region_cents`: for each region, the sum in cents of the amounts of the winning rows in that region's file. Integers, not floats.
- `orders`: the number of distinct `order_id` values over all four files.
- `top_customer`: the customer with the largest total amount over the winning rows; on a tie, the first in plain code-point order (Python's default string order). Names are compared exactly as written.
- `refund_orders`: the number of orders whose winning row has a negative amount.
- `superseded_rows`: the number of data rows over all four files that are superseded.
- `largest_order`: the winning row with the largest amount in cents (an order id and that amount); on a tie, the first `order_id` in plain code-point order.

Use the standard library only.
"""

FIRST = ["Ada", "Bram", "Cleo", "Dara", "Elio", "Fern", "Gus", "Hana", "Ivo", "Jade",
         "Kofi", "Lena", "Milo", "Nora", "Omar", "Pia", "Quin", "Rhea", "Sven", "Tess"]
LAST = ["Hale", "Ingram", "Joss", "Kerr", "Lund", "Marsh", "Nash", "Orr", "Pike", "Rowe"]
REGIONS = ["North", "South", "West", "East"]
OFFSETS = ["+02:00", "-05:00", "+05:30", "+00:00", "+09:00", "-08:00"]


def _fmt_north(c):
    s = "%d.%02d" % (abs(c) // 100, abs(c) % 100)
    return ("-" + s) if c < 0 else s


def _fmt_south(c):
    whole = "{:,}".format(abs(c) // 100).replace(",", ".")
    s = "%s,%02d" % (whole, abs(c) % 100)
    return ("-" + s) if c < 0 else s


def _fmt_west(c):
    s = "${:,}.{:02d}".format(abs(c) // 100, abs(c) % 100)
    return ("(" + s + ")") if c < 0 else s


def _fmt_east(c):
    whole = "{:,}".format(abs(c) // 100).replace(",", " ")
    s = "%s.%02d%s USD" % (whole, abs(c) % 100, "-" if c < 0 else "")
    return s


def _iso(t):
    # t = seconds since 2026-01-01T00:00:00Z
    import datetime
    d = datetime.datetime(2026, 1, 1) + datetime.timedelta(seconds=t)
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def _local(t, off):
    import datetime
    sign = 1 if off[0] == "+" else -1
    secs = sign * (int(off[1:3]) * 3600 + int(off[4:6]) * 60)
    d = datetime.datetime(2026, 1, 1) + datetime.timedelta(seconds=t + secs)
    return d.strftime("%Y-%m-%d %H:%M:%S") + off


def gen_e1():
    """Return (files dict, rows list, key dict, wrong summaries). rows are dicts."""
    rnd = random.Random(SEED_E1)
    names = []
    for f in FIRST:
        for l in LAST:
            names.append(f + " " + l)
    rnd.shuffle(names)
    customers = names[:40] + ["Zoë Åberg", "Ng, Hoi", "O'Neil, Pat", "Kit \"K\" Roe", "Lo | Hi"]
    plain = list(customers)
    regions = REGIONS
    ids = rnd.sample(range(10000, 89999), 1300)
    rows = []  # dicts
    used_t = set()

    def new_t():
        while True:
            t = rnd.randrange(0, 270 * 86400)
            if t not in used_t:
                used_t.add(t)
                return t

    def cents():
        c = rnd.randrange(250, 60000) if rnd.random() < 0.95 else rnd.randrange(100000, 300000)
        if rnd.random() < 0.07:
            c = -rnd.randrange(250, 60000)
        if rnd.random() < 0.01:
            c = 0
        return c

    for n in ids:
        oid = "ORD-%05d" % n
        r = rnd.random()
        nver = 1 if r < 0.74 else (2 if r < 0.90 else (3 if r < 0.97 else 5))
        cust = rnd.choice(plain)
        for _ in range(nver):
            c = cust if rnd.random() < 0.85 else rnd.choice(plain)
            rows.append({"oid": oid, "cust": c, "cents": cents(), "t": new_t(),
                         "region": rnd.choice(regions), "off": rnd.choice(OFFSETS)})
    # planted rows (order ids above the random range)
    rows.append({"oid": "ORD-90001", "cust": "Abel Moss", "cents": 5000000, "t": new_t(), "region": "South", "off": "+00:00"})
    rows.append({"oid": "ORD-90002", "cust": "Edda Moss", "cents": 5000000, "t": new_t(), "region": "North", "off": "+00:00"})
    t_old, t_new = new_t() % (100 * 86400), 150 * 86400 + new_t() % (100 * 86400)
    used_t.add(t_old)
    used_t.add(t_new)
    rows.append({"oid": "ORD-90003", "cust": "Mara Quill", "cents": 9999999, "t": t_old, "region": "North", "off": "+00:00"})
    rows.append({"oid": "ORD-90003", "cust": "Mara Quill", "cents": 12000, "t": t_new, "region": "West", "off": "+00:00"})
    # a corrected order whose newer row sits earlier in its file than the older row
    rows.append({"oid": "ORD-90004", "cust": plain[0], "cents": 7777, "t": 200 * 86400 + 5, "region": "South", "off": "+00:00"})
    rows.append({"oid": "ORD-90004", "cust": plain[0], "cents": 1111, "t": 10 * 86400 + 5, "region": "South", "off": "+00:00"})
    # text order and instant order disagree: the East row is newer, but its local text sorts lower
    t0 = 60 * 86400 + 7200
    rows.append({"oid": "ORD-90005", "cust": plain[1], "cents": 31000, "t": t0, "region": "North", "off": "+00:00"})
    rows.append({"oid": "ORD-90005", "cust": plain[1], "cents": 4200, "t": t0 + 2 * 3600, "region": "East", "off": "-05:00"})
    # ... and the East row is older although its local text sorts higher
    t1 = 90 * 86400 + 7200
    rows.append({"oid": "ORD-90006", "cust": plain[2], "cents": 8800, "t": t1, "region": "East", "off": "+09:00"})
    rows.append({"oid": "ORD-90006", "cust": plain[2], "cents": -2500, "t": t1 + 5 * 3600, "region": "North", "off": "+00:00"})
    for r in rows[-4:]:
        used_t.add(r["t"])
    # assert unique (order, t)
    assert len(set((r["oid"], r["t"]) for r in rows)) == len(rows)
    order = list(range(len(rows)))
    rnd.shuffle(order)
    rows = [rows[i] for i in order]
    # force ORD-90004 newer row before the older one inside south.csv
    i_new = [i for i, r in enumerate(rows) if r["oid"] == "ORD-90004" and r["cents"] == 7777][0]
    i_old = [i for i, r in enumerate(rows) if r["oid"] == "ORD-90004" and r["cents"] == 1111][0]
    if i_new > i_old:
        rows[i_new], rows[i_old] = rows[i_old], rows[i_new]
    # Edda first in north, Abel somewhere after
    i_e = [i for i, r in enumerate(rows) if r["oid"] == "ORD-90002"][0]
    rows.insert(0, rows.pop(i_e))
    i_m = [i for i, r in enumerate(rows) if r["oid"] == "ORD-90003" and r["region"] == "North"][0]
    rows.insert(1, rows.pop(i_m))  # Mara's old 99999.99 row is the first North row after Edda

    # write files
    spec = {
        "North": ("north.csv", ",", ["order_id", "customer", "amount", "updated_at"], _fmt_north, "\n", "utf-8"),
        "South": ("south.csv", ";", ["customer", "order_id", "amount", "updated_at"], _fmt_south, "\r\n", "utf-8-sig"),
        "West": ("west.csv", "\t", ["order_id", "customer", "amount", "updated_at"], _fmt_west, "\n", "utf-8"),
        "East": ("east.csv", "|", ["updated_at", "amount", "customer", "order_id"], _fmt_east, "\r\n", "utf-16"),
    }
    files = {}
    counts = {}
    for region in regions:
        fname, delim, header, fmt, eol, enc = spec[region]
        buf = io.StringIO(newline="")
        w = csv.writer(buf, delimiter=delim, lineterminator=eol)
        w.writerow(header)
        k = 0
        for r in rows:
            if r["region"] != region:
                continue
            ts = _local(r["t"], r["off"]) if region == "East" else _iso(r["t"])
            vals = {"order_id": r["oid"], "customer": r["cust"], "amount": fmt(r["cents"]), "updated_at": ts}
            w.writerow([vals[h] for h in header])
            k += 1
        counts[region] = k
        files["e1/data/" + fname] = buf.getvalue().encode(enc)
    # key
    best = {}
    for r in rows:
        if r["oid"] not in best or r["t"] > best[r["oid"]]["t"]:
            best[r["oid"]] = r
    key = _summ(best.values(), len(rows))
    tot = {}
    for r in best.values():
        tot[r["cust"]] = tot.get(r["cust"], 0) + r["cents"]
    mx = max(tot.values())
    # generator assertions
    assert all(60 <= n_ <= 900 for n_ in counts.values()), counts
    assert sum(1 for c, v in tot.items() if v == mx) >= 2, "tie not planted"
    first = {}
    for r in sorted(rows, key=lambda r: REGIONS.index(r["region"])):
        first.setdefault(r["oid"], r)
    w1 = _summ(first.values(), len(rows))
    assert w1["region_cents"] != key["region_cents"], "first-occurrence variant equals key"
    # text-order variant (compare timestamps as text) must differ
    textbest = {}
    for r in rows:
        ts = _local(r["t"], r["off"]) if r["region"] == "East" else _iso(r["t"])
        cur = textbest.get(r["oid"])
        if cur is None or ts > cur[0]:
            textbest[r["oid"]] = (ts, r)
    wt = _summ([v[1] for v in textbest.values()], len(rows))
    assert wt != key, "text-order variant equals key"
    w2 = _summ(best.values(), len(rows), trunc=True)
    assert w2["region_cents"] != key["region_cents"], "int(float*100) variant equals key"
    assert w1 != key and w2 != key
    assert key["top_customer"] == "Abel Moss", key["top_customer"]
    assert key["largest_order"]["cents"] == 5000000 and key["largest_order"]["order_id"] == "ORD-90001"
    assert key["refund_orders"] > 5
    return files, rows, key, (w1, w2)


def _summ(winners, total_rows, trunc=False):
    winners = list(winners)
    region_cents = dict((r, 0) for r in REGIONS)
    tot = {}
    refunds = 0
    big = None
    for r in winners:
        c = r["cents"]
        if trunc:
            c = int(float("%d.%02d" % (abs(c) // 100, abs(c) % 100)) * 100)
            c = -c if r["cents"] < 0 else c
        region_cents[r["region"]] += c
        tot[r["cust"]] = tot.get(r["cust"], 0) + c
        if c < 0:
            refunds += 1
        if big is None or c > big[1] or (c == big[1] and r["oid"] < big[0]):
            big = (r["oid"], c)
    mx = max(tot.values())
    top = sorted(c for c, v in tot.items() if v == mx)[0]
    return {"region_cents": region_cents, "orders": len(winners), "top_customer": top, "refund_orders": refunds,
            "superseded_rows": total_rows - len(winners), "largest_order": {"order_id": big[0], "cents": big[1]}}


# ---------------------------------------------------------------------------
# E2 textkit
# ---------------------------------------------------------------------------
E2_README = """# textkit

Small text helpers. Standard library only. Import them as `from textkit import slugify, unique_slug, wrap, display_width, truncate`.

## slugify(text, max_len=None)

Turns a string into a URL slug, in this order:

1. replace these characters, and only these, by the ASCII text shown: `ß` by `ss`, `æ` by `ae`, `Æ` by `AE`, `œ` by `oe`, `Œ` by `OE`, `ø` by `o`, `Ø` by `O`, `đ` by `d`, `Đ` by `D`, `ł` by `l`, `Ł` by `L`;
2. normalise with NFKD and remove combining marks, so that `é` becomes `e`;
3. lower-case;
4. replace every run of characters other than `a-z` and `0-9` with one hyphen (any other non-ASCII character, for example `ẞ` or `þ`, is such a character);
5. remove hyphens at both ends;
6. if `max_len` is not `None` (it is an integer `>= 1`) and the slug is longer than `max_len`: keep its first `max_len` characters; if the character that follows them is not a hyphen and the kept part contains a hyphen, cut the kept part back to just before its last hyphen; finally remove hyphens at the end of what is kept. (A first word longer than `max_len` is therefore cut in the middle.)

An empty result is the empty string. Example: `slugify("Hello,   World!")` is `"hello-world"`.

## unique_slug(text, existing, max_len=None)

`existing` is a list or set of slugs already taken; it is never modified. Let `base` be `slugify(text, max_len)`, or `"untitled"` when that is empty. If `base` is not in `existing`, return it. Otherwise try the suffixes `-2`, `-3`, `-4`, ... in order and return the first `stem + suffix` that is not in `existing`. The stem is `base`, except when `max_len` is not `None` and the suffix is `s` characters long: then the stem is `slugify(text, max_len - s)`, or `"untitled"` when that is empty, so the result is at most `max_len` characters long. `max_len` is at least 8 here.

## wrap(text, width)

Returns a list of lines. The words are `text.split()`. Each line holds as many words as fit, joined by single spaces, in at most `width` characters (greedy: a word goes on the current line when the line plus a space plus the word is at most `width` characters, otherwise it starts a new line). A word longer than `width` gets a line of its own, unbroken. `wrap("", w)` is `[]`.

## display_width(text)

The number of terminal columns of `text`: the sum over its characters, where a character counts 0 when its Unicode category starts with `M` (marks) or is `Cf` (format characters such as the zero width space), 2 when `unicodedata.east_asian_width` of it is `W` or `F`, and 1 otherwise. The text is not normalised.

## truncate(text, width)

Shortens `text` to at most `width` columns, measured with `display_width`. If `display_width(text) <= width`, return `text` unchanged. Otherwise return a kept prefix of `text` followed by `...` (three ASCII dots), where the kept prefix is as long as possible such that the whole result is at most `width` columns, after these rules: a character that counts 0 columns always stays with the character before it (the cut never falls between them), and trailing whitespace of the kept prefix is removed. If `width < 3` return `"." * width`.

## Tests

`cd e2 && python3 -m unittest tests.test_visible` runs the visible test. It is a sample only.
"""

E2_INIT = '''"""textkit: small text helpers."""
from .slug import slugify, unique_slug
from .width import display_width, truncate
from .wrap import wrap

__all__ = ["slugify", "unique_slug", "wrap", "display_width", "truncate"]
'''

E2_SLUG_BUGGY = '''"""Slug helpers."""
import re


def slugify(text, max_len=None):
    """Return a URL slug for text (see README.md)."""
    s = text.encode("ascii", "ignore").decode("ascii").lower()
    s = re.sub(r"[^a-z0-9]", "-", s)
    if max_len is not None:
        s = s[:max_len]
    return s


def unique_slug(text, existing, max_len=None):
    """Return a slug that is not in existing (see README.md)."""
    base = slugify(text, max_len) or "untitled"
    existing.append(base)
    n = 1
    cand = base
    while cand in existing[:-1]:
        n += 1
        cand = base + "-" + str(n)
    return cand
'''

E2_SLUG_REF = '''"""Slug helpers."""
import re
import unicodedata

_MAP = {"\\u00df": "ss", "\\u00e6": "ae", "\\u00c6": "AE", "\\u0153": "oe", "\\u0152": "OE", "\\u00f8": "o",
        "\\u00d8": "O", "\\u0111": "d", "\\u0110": "D", "\\u0142": "l", "\\u0141": "L"}


def slugify(text, max_len=None):
    """Return a URL slug for text (see README.md)."""
    s = "".join(_MAP.get(ch, ch) for ch in text)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    if max_len is not None and len(s) > max_len:
        kept = s[:max_len]
        if s[max_len] != "-" and "-" in kept:
            kept = kept[:kept.rindex("-")]
        s = kept.rstrip("-")
    return s


def unique_slug(text, existing, max_len=None):
    """Return a slug that is not in existing (see README.md)."""
    base = slugify(text, max_len) or "untitled"
    if base not in existing:
        return base
    n = 2
    while True:
        suffix = "-" + str(n)
        if max_len is None:
            stem = base
        else:
            stem = slugify(text, max_len - len(suffix)) or "untitled"
        cand = stem + suffix
        if cand not in existing:
            return cand
        n += 1
'''

E2_WIDTH_BUGGY = '''"""Display width helpers."""


def display_width(text):
    """Terminal columns of text (see README.md)."""
    return len(text)


def truncate(text, width):
    """Shorten text to at most width columns (see README.md)."""
    if len(text) <= width:
        return text
    return text[:width - 3] + "..."
'''

E2_WIDTH_REF = '''"""Display width helpers."""
import unicodedata


def _cols(ch):
    if unicodedata.category(ch).startswith("M") or unicodedata.category(ch) == "Cf":
        return 0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 2
    return 1


def display_width(text):
    """Terminal columns of text (see README.md)."""
    return sum(_cols(ch) for ch in text)


def truncate(text, width):
    """Shorten text to at most width columns (see README.md)."""
    if display_width(text) <= width:
        return text
    if width < 3:
        return "." * width
    room = width - 3
    kept = ""
    used = 0
    i = 0
    while i < len(text):
        j = i + 1
        while j < len(text) and _cols(text[j]) == 0:
            j += 1
        piece = text[i:j]
        w = display_width(piece)
        if used + w > room:
            break
        kept += piece
        used += w
        i = j
    return kept.rstrip() + "..."
'''

E2_WRAP_BUGGY = '''"""Word wrap helper."""


def wrap(text, width):
    """Return a list of lines of at most width characters (see README.md)."""
    lines = []
    cur = ""
    for word in text.split():
        if not cur:
            cur = word
        elif len(cur) + 1 + len(word) <= width + 1:
            cur += " " + word
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines
'''

E2_WRAP_REF = E2_WRAP_BUGGY.replace("<= width + 1:", "<= width:")

E2_TEST = '''import unittest

from textkit import slugify, wrap


class VisibleTests(unittest.TestCase):
    def test_slug_plain(self):
        self.assertEqual(slugify("plain"), "plain")

    def test_slug_punctuation(self):
        self.assertEqual(slugify("Hello, World!"), "hello-world")

    def test_wrap_basic(self):
        self.assertEqual(wrap("aaa bbb ccc", 7), ["aaa bbb", "ccc"])


if __name__ == "__main__":
    unittest.main()
'''

E2_CASES = [
    # id, module, func, args, expected (wrapped as {"ok": v})
    # spec: replace every run of characters other than `a-z` and `0-9` with one hyphen;
    ["s01", "textkit", "slugify", ["Hello, World!"], "hello-world"],
    # spec: remove hyphens at both ends.
    ["s02", "textkit", "slugify", ["  --Already--slugged--  "], "already-slugged"],
    # spec: normalise with NFKD and remove combining marks, so that `é` becomes `e`;
    ["s03", "textkit", "slugify", ["Crème Brûlée"], "creme-brulee"],
    ["s04", "textkit", "slugify", ["Ünïcödé Tëst"], "unicode-test"],
    # spec: An empty result is the empty string.
    ["s05", "textkit", "slugify", [""], ""],
    ["s06", "textkit", "slugify", ["!!!"], ""],
    # spec: replace every run of characters other than `a-z` and `0-9` with one hyphen;
    ["s07", "textkit", "slugify", ["a   b\t\nc"], "a-b-c"],
    # spec: normalise with NFKD and remove combining marks
    ["s08", "textkit", "slugify", ["ﬁne ﬂour"], "fine-flour"],
    ["s09", "textkit", "slugify", ["Ⅻ monkeys"], "xii-monkeys"],
    # spec: replace these characters, and only these, by the ASCII text shown: `ß` by `ss`
    ["s10", "textkit", "slugify", ["Straße"], "strasse"],
    # spec: `ø` by `o`, `Ø` by `O`
    ["s11", "textkit", "slugify", ["Ørsted"], "orsted"],
    # spec: lower-case;
    ["s12", "textkit", "slugify", ["snake_case and CamelCase"], "snake-case-and-camelcase"],
    ["s13", "textkit", "slugify", ["100% pure #1"], "100-pure-1"],
    # spec: replace every run of characters other than `a-z` and `0-9` with one hyphen;
    ["s14", "textkit", "slugify", ["Zoë—Åberg"], "zoe-aberg"],
    ["s15", "textkit", "slugify", ["ça va?"], "ca-va"],
    # spec: any other non-ASCII character, for example `ẞ` or `þ`, is such a character
    ["s16", "textkit", "slugify", ["STRAẞE"], "stra-e"],
    ["s17", "textkit", "slugify", ["Þórr"], "orr"],
    # spec: `đ` by `d`, `Đ` by `D`, `ł` by `l`, `Ł` by `L`
    ["s18", "textkit", "slugify", ["Łódź Đà Nẵng"], "lodz-da-nang"],
    # spec: `æ` by `ae`, `Æ` by `AE`, `œ` by `oe`, `Œ` by `OE`
    ["s19", "textkit", "slugify", ["Œuvre Æon"], "oeuvre-aeon"],
    # spec: normalise with NFKD
    ["s20", "textkit", "slugify", ["ＡＢＣ １２３"], "abc-123"],
    ["s21", "textkit", "slugify", ["école"], "ecole"],
    ["s22", "textkit", "slugify", ["İstanbul"], "istanbul"],
    # spec: any other non-ASCII character ... is such a character
    ["s23", "textkit", "slugify", ["日本語 text"], "text"],
    # spec: if `max_len` is not `None` ... and the slug is longer than `max_len`: keep its first `max_len` characters;
    # if the character that follows them is not a hyphen and the kept part contains a hyphen, cut the kept part back to just before its last hyphen
    ["m01", "textkit", "slugify", ["hello big world", 9], "hello-big"],
    ["m02", "textkit", "slugify", ["hello big world", 8], "hello"],
    ["m03", "textkit", "slugify", ["hello big world", 10], "hello-big"],
    # spec: (A first word longer than `max_len` is therefore cut in the middle.)
    ["m04", "textkit", "slugify", ["abcdefghij klm", 5], "abcde"],
    # spec: if `max_len` is not `None` ... and the slug is longer than `max_len`
    ["m05", "textkit", "slugify", ["hello big world", 15], "hello-big-world"],
    ["m06", "textkit", "slugify", ["hello big world", 100], "hello-big-world"],
    # spec: finally remove hyphens at the end of what is kept.
    ["m07", "textkit", "slugify", ["a-b-c-d", 3], "a-b"],
    ["m08", "textkit", "slugify", ["ab cd ef", 6], "ab-cd"],
    ["m09", "textkit", "slugify", ["Ünï ñoo", 4], "uni"],
    ["m10", "textkit", "slugify", ["xyz abc", 1], "x"],
    ["m11", "textkit", "slugify", ["--- a", 1], "a"],
    ["m12", "textkit", "slugify", ["Straße ist toll", 8], "strasse"],
    ["m13", "textkit", "slugify", ["hello big world", None], "hello-big-world"],
    # spec: If `base` is not in `existing`, return it.
    ["u01", "textkit", "unique_slug", ["Hello World", []], "hello-world"],
    # spec: Otherwise try the suffixes `-2`, `-3`, `-4`, ... in order and return the first `stem + suffix` that is not in `existing`.
    ["u02", "textkit", "unique_slug", ["Hello World", ["hello-world"]], "hello-world-2"],
    ["u03", "textkit", "unique_slug", ["Hello World", ["hello-world", "hello-world-2"]], "hello-world-3"],
    ["u04", "textkit", "unique_slug", ["Hello World", ["hello-world", "hello-world-3"]], "hello-world-2"],
    # spec: or `"untitled"` when that is empty
    ["u05", "textkit", "unique_slug", ["!!!", []], "untitled"],
    ["u06", "textkit", "unique_slug", ["!!!", ["untitled"]], "untitled-2"],
    # spec: `existing` is a list or set of slugs already taken; it is never modified.
    ["u07", "textkit", "unique_slug", ["Hello World", ["hello-world"]], "hello-world-2"],
    # spec: the stem is `slugify(text, max_len - s)`, or `"untitled"` when that is empty, so the result is at most `max_len` characters long.
    ["u08", "textkit", "unique_slug", ["hello big world", ["hello-big"], 9], "hello-2"],
    ["u09", "textkit", "unique_slug", ["hello big world", ["hello-big", "hello-2"], 9], "hello-3"],
    ["u10", "textkit", "unique_slug", ["abcdefghijklmnop", ["abcdefgh"], 8], "abcdef-2"],
    ["u11", "textkit", "unique_slug", ["!!!", ["untitled"], 8], "untitled-2"],
    # spec: Let `base` be `slugify(text, max_len)`
    ["u12", "textkit", "unique_slug", ["hello big world", [], 9], "hello-big"],
    ["u13", "textkit", "unique_slug", ["Straße", ["strasse"]], "strasse-2"],
    # spec: Each line holds as many words as fit, joined by single spaces, in at most `width` characters
    ["w01", "textkit", "wrap", ["aaa bbb ccc", 6], ["aaa", "bbb", "ccc"]],
    # spec: greedy: a word goes on the current line when the line plus a space plus the word is at most `width` characters, otherwise it starts a new line
    ["w02", "textkit", "wrap", ["one two three four", 9], ["one two", "three", "four"]],
    # spec: `wrap("", w)` is `[]`.
    ["w03", "textkit", "wrap", ["", 5], []],
    ["w04", "textkit", "wrap", ["   ", 5], []],
    # spec: A word longer than `width` gets a line of its own, unbroken.
    ["w05", "textkit", "wrap", ["supercalifragilistic is long", 10], ["supercalifragilistic", "is long"]],
    ["w06", "textkit", "wrap", ["a b c d e", 3], ["a b", "c d", "e"]],
    # spec: a word goes on the current line when the line plus a space plus the word is at most `width` characters
    ["w07", "textkit", "wrap", ["hello world", 11], ["hello world"]],
    # spec: The words are `text.split()`.
    ["w08", "textkit", "wrap", ["abc  def\nghi", 7], ["abc def", "ghi"]],
    ["w09", "textkit", "wrap", ["xx yy", 1], ["xx", "yy"]],
    ["w10", "textkit", "wrap", ["ab cd", 4], ["ab", "cd"]],
    # spec: the sum over its characters, where a character counts 0 ... 2 ... and 1 otherwise.
    ["d01", "textkit", "display_width", ["abc"], 3],
    # spec: 2 when `unicodedata.east_asian_width` of it is `W` or `F`
    ["d02", "textkit", "display_width", ["日本"], 4],
    ["d05", "textkit", "display_width", ["ＡＢ"], 4],
    ["d07", "textkit", "display_width", ["한글"], 4],
    # spec: a character counts 0 when its Unicode category starts with `M` (marks)
    ["d03", "textkit", "display_width", ["é"], 1],
    # spec: or is `Cf` (format characters such as the zero width space)
    ["d04", "textkit", "display_width", ["a​b"], 2],
    ["d06", "textkit", "display_width", [""], 0],
    # spec: and 1 otherwise.  The text is not normalised.
    ["d08", "textkit", "display_width", ["ｱ"], 1],
    ["d09", "textkit", "display_width", ["ñ"], 1],
    # spec: If `display_width(text) <= width`, return `text` unchanged.
    ["t01", "textkit", "truncate", ["hello world", 20], "hello world"],
    ["t11", "textkit", "truncate", ["abc", 3], "abc"],
    ["t06", "textkit", "truncate", ["日本語", 6], "日本語"],
    # spec: a kept prefix of `text` followed by `...` ... the whole result is at most `width` columns
    ["t02", "textkit", "truncate", ["hello world", 8], "hello..."],
    # spec: trailing whitespace of the kept prefix is removed.
    ["t03", "textkit", "truncate", ["hello world", 9], "hello..."],
    ["t13", "textkit", "truncate", ["aaa  bbbb", 8], "aaa..."],
    # spec: measured with `display_width`
    ["t04", "textkit", "truncate", ["日本語のテキスト", 9], "日本語..."],
    ["t05", "textkit", "truncate", ["日本語のテキスト", 8], "日本..."],
    ["t14", "textkit", "truncate", ["Ｗide text", 6], "Ｗi..."],
    ["t15", "textkit", "truncate", ["\U0001f600\U0001f600\U0001f600\U0001f600", 7], "\U0001f600\U0001f600..."],
    # spec: a character that counts 0 columns always stays with the character before it
    ["t07", "textkit", "truncate", ["ééééé", 4], "é..."],
    ["t12", "textkit", "truncate", ["ab​cdefgh", 6], "ab​c..."],
    ["t16", "textkit", "truncate", ["́abcdef", 5], "́ab..."],
    # spec: If `width < 3` return `"." * width`.
    ["t08", "textkit", "truncate", ["abcdef", 2], ".."],
    ["t09", "textkit", "truncate", ["abcdef", 0], ""],
    ["t10", "textkit", "truncate", ["abcdef", 3], "..."],
]

E2_CASES = [c[:4] + [{"ok": c[4]}] for c in E2_CASES]

# ---------------------------------------------------------------------------
# E3 confres
# ---------------------------------------------------------------------------
E3_README = """# E3. Layered configuration resolver

Implement `resolve(layers, env)` in `confres.py` (a stub now) so that this works from inside this folder:

    from confres import resolve

`layers` is a list of dicts, lowest priority first. Values are JSON values: dict, list, str, int, float, bool or None. `env` is a dict of str to str. `resolve` returns a new dict. It never modifies `layers` or `env`, and the result shares no dict or list with `layers`. Standard library only. If an element of `layers` is not a dict, `resolve` raises `TypeError`.

Resolution has two stages, always in this order: merge all layers, then interpolate once on the merged result.

## 1. Merge

Start from `{}` and merge the layers in order. To merge a higher layer H into the result R so far, go through the keys of H in the order they appear in H. For a key k of H, look at its last character:

- `k` ends with `!` (for example `db!`): let `name` be k without that last character. First remove `name` from R (if present), then handle `name` with the value `H[k]` by the plain rules below. So `{"db!": {"port": 1}}` replaces a whole `db` dict instead of merging into it, and `{"db!": None}` just removes `db`.
- `k` ends with `+` (for example `tags+`): let `name` be k without that last character. `H[k]` must be a list, otherwise `ValueError`. If `R[name]` is a list, it becomes that list followed by a copy of `H[k]`; otherwise (missing or not a list) `R[name]` becomes a copy of `H[k]`. Nothing inside the lists is merged, removed or reordered.
- otherwise k is a plain key, and the plain rules apply:
  - if `H[k]` is `None`, remove k from R (if present). `None` never appears as a dict value in the result;
  - else if `H[k]` is a dict, merge it recursively into `R[k]` when `R[k]` is a dict, and into an empty dict when `R[k]` is missing or is not a dict (so a `None` inside it is simply dropped); the `!` and `+` rules apply to the keys of that dict too;
  - else `R[k]` becomes a copy of `H[k]`. Lists replace, they are never merged. A list is copied as it is: nothing inside a list is merged, removed or reordered (a `None` inside a list stays, and a key ending in `!` or `+` inside a dict inside a list stays as it is).

Keys ending in `!` or `+` never appear in the result of a merge.

## 2. Interpolation

After the merge, every string in the merged result is scanned, at any depth, including strings inside lists and inside dicts inside lists. Dict keys are never interpolated. A string is scanned for these forms:

- `${a.b.c}`: a path into the merged result. The path is split at `.`. Each part is a dict key; when the current value is a list, the part must be a list index written as `0` or a decimal number without a sign or leading zeros (`1`, `12`), and the value is the item at that index. Paths can not go through anything else (a str, number, bool or a missing key or index is a missing path). The value is the fully interpolated value found there (it may itself contain references; they are resolved first).
- `${a.b.c:-default}`: the same, but `default` (any text, possibly empty, up to the closing brace) when the path is missing. A reference cycle is still an error.
- `${env:NAME}`: the value of `env["NAME"]`, inserted as is (it is not scanned again).
- `${env:NAME:-default}`: the same, but `default` when `NAME` is not in `env`.
- `$${`: an escape. It stands for the literal text `${`, and what follows is ordinary text. A `$` that is not followed by `{` is ordinary text, and so is a `$` before `$${`.
- A `${` with no closing `}` later in the string is ordinary text. A reference ends at the first `}` after its `${`.

If the whole string is exactly one reference, the string is replaced by the referenced value with its own type (an int stays an int; a dict or list is copied; an `env` value or a default stays a string). A string that only holds an escape or ordinary text is never a reference. Otherwise each reference is replaced by text: a str as is, a bool as `true` or `false`, an int or float as `json.dumps` writes it. An embedded reference to a dict or a list is an error.

These are errors, and `resolve` raises `ValueError` (and no other exception type, except `TypeError` for a bad layer) for each: a path that does not exist (and has no default) or goes through a non-container, an `env` name that is missing with no default, a reference cycle (a value that depends on itself, directly or through other values, also through list items), an embedded dict or list, and a `+` key whose value is not a list.

Merging comes first: a reference sees the merged result, so a higher layer can change what a lower layer's string refers to, and a key removed with `None` cannot be referred to.

## Examples

    resolve([{"a": {"x": 1, "y": 2}}, {"a": {"y": None, "z": 3}}], {})
        == {"a": {"x": 1, "z": 3}}
    resolve([{"name": "app", "ver": 2, "title": "${name}-v${ver}"}], {})
        == {"name": "app", "ver": 2, "title": "app-v2"}
    resolve([{"tags": ["a"]}, {"tags+": ["b"]}, {"port": "${env:PORT:-80}"}], {})
        == {"tags": ["a", "b"], "port": "80"}
"""

E3_STUB = '''"""Layered configuration resolver. See README.md."""


def resolve(layers, env):
    raise NotImplementedError
'''

E3_REF = '''"""Layered configuration resolver. See README.md."""
import copy
import json
import re

_TOKEN = re.compile(r"\\$\\$\\{|\\$\\{([^}]*)\\}")
_WHOLE = re.compile(r"\\$\\{([^}]*)\\}\\Z")
_INDEX = re.compile(r"(0|[1-9][0-9]*)\\Z")


def _merge(base, over):
    out = dict(base)
    for k, v in over.items():
        name = k
        if isinstance(k, str) and k.endswith("!"):
            name = k[:-1]
            out.pop(name, None)
        elif isinstance(k, str) and k.endswith("+"):
            name = k[:-1]
            if not isinstance(v, list):
                raise ValueError("+ needs a list")
            cur = out.get(name)
            out[name] = (list(copy.deepcopy(cur)) if isinstance(cur, list) else []) + copy.deepcopy(v)
            continue
        if v is None:
            out.pop(name, None)
        elif isinstance(v, dict):
            b = out.get(name)
            out[name] = _merge(b if isinstance(b, dict) else {}, v)
        else:
            out[name] = copy.deepcopy(v)
    return out


class _Resolver(object):
    def __init__(self, root, env):
        self.root = root
        self.env = env

    def node(self, raw, path, stack):
        if isinstance(raw, dict):
            st = stack + (path,)
            return {k: self.node(v, path + (k,), st) for k, v in raw.items()}
        if isinstance(raw, list):
            st = stack + (path,)
            return [self.node(v, path + (str(i),), st) for i, v in enumerate(raw)]
        if isinstance(raw, str):
            return self.string(raw, stack + (path,))
        return raw

    def string(self, s, stack):
        m = _WHOLE.match(s)
        if m and "${" not in m.group(1) and not s.startswith("$${"):
            return self.ref(m.group(1), stack)

        def sub(mm):
            if mm.group(0) == "$${":
                return "${"
            val = self.ref(mm.group(1), stack)
            if isinstance(val, (dict, list)):
                raise ValueError("cannot embed a container")
            return self.fmt(val)

        return _TOKEN.sub(sub, s)

    @staticmethod
    def fmt(val):
        if isinstance(val, bool):
            return "true" if val else "false"
        if isinstance(val, str):
            return val
        return json.dumps(val)

    def ref(self, body, stack):
        if body.startswith("env:"):
            name, sep, default = body[4:].partition(":-")
            if name in self.env:
                return self.env[name]
            if sep:
                return default
            raise ValueError("missing env " + name)
        pathtext, sep, default = body.partition(":-")
        parts = pathtext.split(".")
        cur = self.root
        found = True
        for p in parts:
            if isinstance(cur, dict) and p in cur:
                cur = cur[p]
            elif isinstance(cur, list) and _INDEX.match(p) and int(p) < len(cur):
                cur = cur[int(p)]
            else:
                found = False
                break
        path = tuple(parts)
        if not found:
            if sep:
                return default
            raise ValueError("bad path " + body)
        if path in stack:
            raise ValueError("cycle at " + body)
        return self.node(cur, path, stack)


def resolve(layers, env):
    merged = {}
    for layer in layers:
        if not isinstance(layer, dict):
            raise TypeError("layer is not a dict")
        merged = _merge(merged, layer)
    return _Resolver(merged, env).node(merged, (), ())
'''

# wrong variants of E3 (textual edits of the reference)
E3_W2_OLD = "        if m and \"${\" not in m.group(1) and not s.startswith(\"$${\"):\n            return self.ref(m.group(1), stack)\n"
E3_W2_NEW = ("        if m and \"${\" not in m.group(1) and not s.startswith(\"$${\"):\n            val = self.ref(m.group(1), stack)\n"
             "            if isinstance(val, (dict, list)):\n                raise ValueError('container')\n"
             "            return self.fmt(val)\n")


def e3_w1_source():
    # interpolation before merge: every layer is interpolated against itself, then merged
    src = E3_REF.replace(
        "    merged = {}\n    for layer in layers:\n        if not isinstance(layer, dict):\n            raise TypeError(\"layer is not a dict\")\n"
        "        merged = _merge(merged, layer)\n    return _Resolver(merged, env).node(merged, (), ())\n",
        "    merged = {}\n    for layer in layers:\n        if not isinstance(layer, dict):\n            raise TypeError(\"layer is not a dict\")\n"
        "        done = _Resolver(layer, env).node(layer, (), ())\n"
        "        merged = _merge(merged, done)\n    return merged\n")
    assert src != E3_REF
    return src


def e3_w2_source():
    src = E3_REF.replace(E3_W2_OLD, E3_W2_NEW)
    assert src != E3_REF
    return src


def _ok(v):
    return {"ok": v}


ERR = {"error": "ValueError"}
E3_CASES = [
    # spec: Start from `{}` and merge the layers in order.
    ["m01", "confres", "resolve", [[{"a": 1, "b": 2}, {"b": 3, "c": 4}], {}], _ok({"a": 1, "b": 3, "c": 4})],
    # spec: merge it recursively into `R[k]` when `R[k]` is a dict
    ["m02", "confres", "resolve", [[{"db": {"host": "h", "port": 1}}, {"db": {"port": 2}}], {}],
     _ok({"db": {"host": "h", "port": 2}})],
    # spec: Lists replace, they are never merged.
    ["m03", "confres", "resolve", [[{"x": [1, 2, 3]}, {"x": [9]}], {}], _ok({"x": [9]})],
    # spec: if `H[k]` is `None`, remove k from R (if present).
    ["m04", "confres", "resolve", [[{"a": 1, "b": 2}, {"a": None}], {}], _ok({"b": 2})],
    ["m05", "confres", "resolve", [[{"db": {"host": "h", "port": 1}}, {"db": {"port": None}}], {}],
     _ok({"db": {"host": "h"}})],
    # spec: `None` never appears as a dict value in the result;
    ["m06", "confres", "resolve", [[{"a": None, "b": 1}], {}], _ok({"b": 1})],
    ["m07", "confres", "resolve", [[{"a": 1}, {"a": None}, {"a": 2}], {}], _ok({"a": 2})],
    # spec: and into an empty dict when `R[k]` is missing or is not a dict (so a `None` inside it is simply dropped);
    ["m08", "confres", "resolve", [[{"a": 5}, {"a": {"x": None, "y": 1}}], {}], _ok({"a": {"y": 1}})],
    ["m09", "confres", "resolve", [[{"a": {"x": 1}}, {"a": 7}], {}], _ok({"a": 7})],
    # spec: A list is copied as it is: nothing inside a list is merged, removed or reordered (a `None` inside a list stays).
    ["m10", "confres", "resolve", [[{"x": [1, None, {"k": None}]}], {}], _ok({"x": [1, None, {"k": None}]})],
    ["m11", "confres", "resolve", [[], {}], _ok({})],
    # spec: `${a.b.c}`: a dotted path into the merged result.
    ["i01", "confres", "resolve", [[{"host": "h", "url": "http://${host}/x"}], {}],
     _ok({"host": "h", "url": "http://h/x"})],
    # spec: Merging comes first: a reference sees the merged result, so a higher layer can change what a lower layer's string refers to
    ["i02", "confres", "resolve", [[{"host": "a", "url": "u-${host}"}, {"host": "b"}], {}],
     _ok({"host": "b", "url": "u-b"})],
    # spec: If the whole string is exactly one reference, the string is replaced by the referenced value with its own type
    ["i03", "confres", "resolve", [[{"db": {"port": 5432}, "p": "${db.port}"}], {}],
     _ok({"db": {"port": 5432}, "p": 5432})],
    # spec: Otherwise each reference is replaced by text: a str as is, a bool as `true` or `false`, an int or float as `json.dumps` writes it.
    ["i04", "confres", "resolve", [[{"n": 3, "s": "n=${n}"}], {}], _ok({"n": 3, "s": "n=3"})],
    ["i05", "confres", "resolve", [[{"f": True, "s": "f=${f}"}], {}], _ok({"f": True, "s": "f=true"})],
    # spec: The value is the fully interpolated value found there (it may itself contain references; they are resolved first).
    ["i06", "confres", "resolve", [[{"a": "${b}", "b": "${c}", "c": "z"}], {}], _ok({"a": "z", "b": "z", "c": "z"})],
    # spec: `${env:NAME}`: the value of `env["NAME"]`, inserted as is (it is not scanned again).
    ["i07", "confres", "resolve", [[{"u": "${env:USER}"}], {"USER": "bob"}], _ok({"u": "bob"})],
    # spec: `${env:NAME:-default}`: the same, but `default` (any text, possibly empty, up to the closing brace) when `NAME` is not in `env`.
    ["i08", "confres", "resolve", [[{"u": "${env:NOPE:-guest}", "v": "[${env:NOPE:-}]"}], {}],
     _ok({"u": "guest", "v": "[]"})],
    # spec: `${env:NAME}`: the value of `env["NAME"]`, inserted as is (it is not scanned again).
    ["i09", "confres", "resolve", [[{"a": "q", "u": "${env:X}"}], {"X": "${a}"}], _ok({"a": "q", "u": "${a}"})],
    ["i10", "confres", "resolve", [[{"n": "${env:N}"}], {"N": "42"}], _ok({"n": "42"})],
    # spec: `$${`: an escape. It stands for the literal text `${`, and what follows is ordinary text.
    ["i11", "confres", "resolve", [[{"a": "$${not} ${b}", "b": "v"}], {}], _ok({"a": "${not} v", "b": "v"})],
    # spec: every string in the merged result is scanned, at any depth, including strings inside lists and inside dicts inside lists.
    ["i12", "confres", "resolve", [[{"b": "v", "l": ["${b}", {"k": "${b}"}]}], {}],
     _ok({"b": "v", "l": ["v", {"k": "v"}]})],
    # spec: Dict keys are never interpolated.
    ["i13", "confres", "resolve", [[{"b": "v", "${b}": 1}], {}], _ok({"b": "v", "${b}": 1})],
    # spec: a dict or list is copied
    ["i14", "confres", "resolve", [[{"base": {"x": "${y}"}, "y": 1, "copy": "${base}"}], {}],
     _ok({"base": {"x": 1}, "y": 1, "copy": {"x": 1}})],
    # spec: A `${` with no closing `}` later in the string is ordinary text.
    ["i15", "confres", "resolve", [[{"a": "x${y"}], {}], _ok({"a": "x${y"})],
    ["i16", "confres", "resolve", [[{"r": 1.5, "s": "r=${r}/${r}"}], {}], _ok({"r": 1.5, "s": "r=1.5/1.5"})],
    # spec: a reference sees the merged result
    ["i17", "confres", "resolve", [[{"a": {"b": "${a.c}", "c": "k"}}, {"a": {"c": "m"}}], {}],
     _ok({"a": {"b": "m", "c": "m"}})],
    # spec: a path that does not exist or goes through a non-dict
    ["e01", "confres", "resolve", [[{"a": "${nope}"}], {}], ERR],
    # spec: an `env` name that is missing with no default
    ["e02", "confres", "resolve", [[{"a": "${env:NOPE}"}], {}], ERR],
    # spec: a reference cycle (a value that depends on itself, directly or through other values)
    ["e03", "confres", "resolve", [[{"a": "${b}", "b": "${a}"}], {}], ERR],
    # spec: An embedded reference to a dict or a list is an error.
    ["e04", "confres", "resolve", [[{"d": {"x": 1}, "s": "v=${d}"}], {}], ERR],
    # spec: a key removed with `None` cannot be referred to.
    ["e05", "confres", "resolve", [[{"a": 1, "b": "${a}"}, {"a": None}], {}], ERR],
    # spec: a path that does not exist or goes through a non-dict
    ["e06", "confres", "resolve", [[{"a": 1, "b": "${a.x}"}], {}], ERR],
    # spec: a reference cycle (a value that depends on itself, directly or through other values)
    ["e07", "confres", "resolve", [[{"a": {"x": "${a}"}}], {}], ERR],
    # spec: It never modifies `layers` or `env`, and the result shares no dict or list with `layers`.
    ["n01", "confres", "resolve", [[{"d": {"a": 1}}, {"d": {"b": None}, "e": "${d.a}"}], {"Z": "1"}],
     _ok({"d": {"a": 1}, "e": 1})],
    # spec: `k` ends with `!` ... replaces a whole `db` dict instead of merging into it
    ["m12", "confres", "resolve", [[{"db": {"host": "h", "port": 1}}, {"db!": {"port": 2}}], {}], _ok({"db": {"port": 2}})],
    # spec: `{"db!": None}` just removes `db`.
    ["m13", "confres", "resolve", [[{"db": {"host": "h"}}, {"db!": None}], {}], _ok({})],
    # spec: `k` ends with `+` ... it becomes that list followed by a copy of `H[k]`
    ["m14", "confres", "resolve", [[{"t": ["a"]}, {"t+": ["b", "c"]}], {}], _ok({"t": ["a", "b", "c"]})],
    # spec: otherwise (missing or not a list) `R[name]` becomes a copy of `H[k]`
    ["m15", "confres", "resolve", [[{"t+": [1]}], {}], _ok({"t": [1]})],
    ["m16", "confres", "resolve", [[{"t": 5}, {"t+": [1]}], {}], _ok({"t": [1]})],
    # spec: `H[k]` must be a list, otherwise `ValueError`.
    ["e08", "confres", "resolve", [[{"t+": "x"}], {}], ERR],
    ["e09", "confres", "resolve", [[{"t": [1]}, {"t+": None}], {}], ERR],
    # spec: the `!` and `+` rules apply to the keys of that dict too
    ["m17", "confres", "resolve", [[{"a": {"l": [1]}}, {"a": {"l+": [2], "b!": {"z": None, "y": 1}}}], {}],
     _ok({"a": {"l": [1, 2], "b": {"y": 1}}})],
    # spec: a key ending in `!` or `+` inside a dict inside a list stays as it is
    ["m18", "confres", "resolve", [[{"x": [{"k+": 1, "j!": 2}]}], {}], _ok({"x": [{"k+": 1, "j!": 2}]})],
    # spec: go through the keys of H in the order they appear in H
    ["m19", "confres", "resolve", [[{"a": 1}, {"a!": {"x": 1}, "a": {"y": 2}}], {}], _ok({"a": {"x": 1, "y": 2}})],
    ["m20", "confres", "resolve", [[{"a": 5, "a+": [1]}], {}], _ok({"a": [1]})],
    # spec: Keys ending in `!` or `+` never appear in the result of a merge.
    ["m21", "confres", "resolve", [[{"a!": 1, "b+": [2]}], {}], _ok({"a": 1, "b": [2]})],
    # spec: Nothing inside the lists is merged, removed or reordered.
    ["m22", "confres", "resolve", [[{"t": [None, 1]}, {"t+": [None]}], {}], _ok({"t": [None, 1, None]})],
    # spec: If an element of `layers` is not a dict, `resolve` raises `TypeError`.
    ["e10", "confres", "resolve", [[{"a": 1}, [1]], {}], {"error": "TypeError"}],
    ["e11", "confres", "resolve", [[None], {}], {"error": "TypeError"}],
    # spec: when the current value is a list, the part must be a list index
    ["i18", "confres", "resolve", [[{"l": ["a", "b"], "x": "${l.1}"}], {}], _ok({"l": ["a", "b"], "x": "b"})],
    ["i19", "confres", "resolve", [[{"s": [{"n": "q"}], "x": "${s.0.n}"}], {}], _ok({"s": [{"n": "q"}], "x": "q"})],
    # spec: written as `0` or a decimal number without a sign or leading zeros
    ["e12", "confres", "resolve", [[{"l": ["a"], "x": "${l.1}"}], {}], ERR],
    ["e13", "confres", "resolve", [[{"l": ["a", "b"], "x": "${l.01}"}], {}], ERR],
    ["e14", "confres", "resolve", [[{"l": ["a", "b"], "x": "${l.-1}"}], {}], ERR],
    ["e15", "confres", "resolve", [[{"l": ["a", "b"], "x": "${l.k}"}], {}], ERR],
    # spec: `${a.b.c:-default}`: the same, but `default` ... when the path is missing.
    ["i20", "confres", "resolve", [[{"a": "${nope.x:-dflt}"}], {}], _ok({"a": "dflt"})],
    ["i21", "confres", "resolve", [[{"v": 1, "a": "${v:-9}"}], {}], _ok({"v": 1, "a": 1})],
    ["i22", "confres", "resolve", [[{"a": "x-${nope:-}-y"}], {}], _ok({"a": "x--y"})],
    ["i23", "confres", "resolve", [[{"a": "${nope:-a:b.c}"}], {}], _ok({"a": "a:b.c"})],
    ["i24", "confres", "resolve", [[{"l": [1], "a": "${l.5:-none}"}], {}], _ok({"l": [1], "a": "none"})],
    # spec: A reference cycle is still an error.
    ["e16", "confres", "resolve", [[{"a": "${b:-1}", "b": "${a:-2}"}], {}], ERR],
    # spec: A `$` that is not followed by `{` is ordinary text, and so is a `$` before `$${`.
    ["i25", "confres", "resolve", [[{"a": "cost $$5 or $"}], {}], _ok({"a": "cost $$5 or $"})],
    ["i26", "confres", "resolve", [[{"v": "v", "a": "$$${v}"}], {}], _ok({"v": "v", "a": "$${v}"})],
    # spec: A string that only holds an escape or ordinary text is never a reference.
    ["i27", "confres", "resolve", [[{"v": 1, "a": "$${v}"}], {}], _ok({"v": 1, "a": "${v}"})],
    # spec: (an int stays an int; a dict or list is copied; an `env` value or a default stays a string)
    ["i28", "confres", "resolve", [[{"a": "${env:N:-5}"}], {}], _ok({"a": "5"})],
    ["i29", "confres", "resolve", [[{"n": 3, "l": ["${n}", "n=${n}"]}], {}], _ok({"n": 3, "l": [3, "n=3"]})],
    ["i30", "confres", "resolve", [[{"l": [1, 2], "c": "${l}"}], {}], _ok({"l": [1, 2], "c": [1, 2]})],
    ["i31", "confres", "resolve", [[{"b": False, "c": "${b}"}], {}], _ok({"b": False, "c": False})],
    # spec: An embedded reference to a dict or a list is an error.
    ["e17", "confres", "resolve", [[{"l": [1], "s": "x${l}"}], {}], ERR],
    # spec: A reference ends at the first `}` after its `${`.
    ["i32", "confres", "resolve", [[{"a": "v", "s": "${a}}"}], {}], _ok({"a": "v", "s": "v}"})],
    ["i33", "confres", "resolve", [[{"x": "p", "y": "q", "s": "${x}${y}"}], {}], _ok({"x": "p", "y": "q", "s": "pq"})],
    ["i34", "confres", "resolve", [[{"s": "${env:N:-a}b}"}], {}], _ok({"s": "ab}"})],
    # spec: A `${` with no closing `}` later in the string is ordinary text.
    ["i35", "confres", "resolve", [[{"a": "${a"}], {}], _ok({"a": "${a"})],
    ["i36", "confres", "resolve", [[{"a": 1, "s": "${a} ${b"}], {}], _ok({"a": 1, "s": "1 ${b"})],
    ["i37", "confres", "resolve", [[{"s": "$${a"}], {}], _ok({"s": "${a"})],
    # spec: an int or float as `json.dumps` writes it
    ["i38", "confres", "resolve", [[{"f": 2.0, "s": "v=${f}"}], {}], _ok({"f": 2.0, "s": "v=2.0"})],
    # spec: it may itself contain references; they are resolved first
    ["i39", "confres", "resolve", [[{"a": "${l.0}", "l": ["${b}"], "b": 7}], {}], _ok({"a": 7, "l": [7], "b": 7})],
    ["i40", "confres", "resolve", [[{"a": {"p": "${b}"}, "b": "v", "c": "${a}"}], {}],
     _ok({"a": {"p": "v"}, "b": "v", "c": {"p": "v"}})],
    # spec: a reference sees the merged result
    ["i41", "confres", "resolve", [[{"l": [1]}, {"l+": [2], "s": "${l.1}"}], {}], _ok({"l": [1, 2], "s": 2})],
    ["i42", "confres", "resolve", [[{"d": {"k": 1}}, {"d!": {"j": 2}, "r": "${d.j}"}], {}], _ok({"d": {"j": 2}, "r": 2})],
    # spec: a key removed with `None` cannot be referred to.
    ["e18", "confres", "resolve", [[{"d": {"k": 1}}, {"d!": {"j": 2}, "r": "${d.k}"}], {}], ERR],
    # spec: strings inside lists
    ["i43", "confres", "resolve", [[{"l": [None, "${x}"], "x": 1}], {}], _ok({"l": [None, 1], "x": 1})],
    # spec: an `env` name that is missing with no default
    ["e19", "confres", "resolve", [[{"a": "${env:}"}], {}], ERR],
    # spec: a path that does not exist
    ["e20", "confres", "resolve", [[{"a": "${}"}], {}], ERR],
    ["i44", "confres", "resolve", [[{"a": "${:-d}"}], {}], _ok({"a": "d"})],
    # spec: inserted as is (it is not scanned again)
    ["i45", "confres", "resolve", [[{"a": "[${env:E}]"}], {"E": ""}], _ok({"a": "[]"})],
    ["i46", "confres", "resolve", [[{"a": "${env:E}"}], {"E": "$${x}"}], _ok({"a": "$${x}"})],
    # spec: a reference cycle ... also through list items
    ["e21", "confres", "resolve", [[{"l": ["${l}"]}], {}], ERR],
    ["e22", "confres", "resolve", [[{"a": "${l.0}", "l": ["${a}"]}], {}], ERR],
    # spec: a path ... goes through a non-container
    ["e23", "confres", "resolve", [[{"a": "s", "b": "${a.0}"}], {}], ERR],
    # spec: Dict keys are never interpolated.  A string is a string at any depth.
    ["i47", "confres", "resolve", [[{"v": "z", "d": {"k": [{"m": "${v}"}]}}], {}],
     _ok({"v": "z", "d": {"k": [{"m": "z"}]}})],
]

# ---------------------------------------------------------------------------
# E4 pricing
# ---------------------------------------------------------------------------
E4_README = """# pricing

Small billing helpers. All money is in integer cents. Standard library only. The modules are `pricing/units.py`, `pricing/tiers.py`, `pricing/alloc.py` and `pricing/invoice.py`; each function below must behave as written. `ValueError` is the only exception type the functions raise for bad input.

## units.py

- `parse_cents(text)`: `"12.34"` gives `1234`. Surrounding whitespace (as `str.strip` sees it) is ignored. What remains is an optional leading `-`, one or more ASCII digits `0`-`9` (no other Unicode digits), and an optional `.` followed by one or two ASCII digits. Anything else raises `ValueError` (for example `"+5"`, `".5"`, `"5."`, `"1,5"`, `"1e3"`, `""`). `"-0.5"` gives `-50`.
- `format_cents(c)`: the inverse, always with two decimals: `1234` gives `"12.34"`, `-5` gives `"-0.05"`.
- `div_round_half_up(n, d)`: the integer nearest to `n / d`, where an exact half rounds up. Defined for integers `n >= 0` and `d > 0`, of any size (no floating point). `div_round_half_up(5, 2)` is `3`; `div_round_half_up(7, 3)` is `2`.

## tiers.py

- `tier_cost(units, tiers, scale=1)`: graduated pricing. `tiers` is a list of `(upto, price)` pairs in strictly ascending order of `upto`; the last pair has `upto` equal to `None` (no limit) and no other pair does. Units 1 to `upto` of the first pair cost `price` each, the next units up to the second `upto` cost the second price, and so on. Only the units that fall in a tier are charged at that tier's price. `units` is an integer `>= 0`. Prices are in units of `1/scale` cent (`scale` is an integer `>= 1`): the cost is the sum over the tiers of `units in the tier * price`, and that one sum is divided by `scale` and rounded with `div_round_half_up` once, at the end (not tier by tier). The result is in cents. Example: with tiers `[(100, 5), (None, 3)]`, 150 units cost `100*5 + 50*3 = 650`. With `scale=1000` and tiers `[(None, 2500)]`, 3 units cost `div_round_half_up(7500, 1000) = 8`. The tiers are validated on every call, even when `units` is 0: an empty list, an `upto` that is not larger than the one before it (the first must be at least 1), a `None` anywhere but last, or a last `upto` that is not `None` raises `ValueError`; so do negative `units` and `scale < 1`.

## alloc.py

- `allocate(total, weights)`: split `total` cents among the weights (integers `>= 0`, at least one `> 0`; otherwise `ValueError`) in proportion to them. Each share is the exact proportion rounded down; the cents that are left over are then handed out one cent at a time to the shares with the largest fractional remainder, a tie going to the lower index. The shares always add up to `total`, and a weight of 0 always gets 0. `allocate(100, [1, 1, 1])` is `[34, 33, 33]`. A negative `total` (a credit) is allocated as `-total` and every share is negated: `allocate(-100, [1, 1, 1])` is `[-34, -33, -33]`.
- `allocate_capped(total, weights, caps)`: like `allocate`, but share `i` may not exceed `caps[i]` (integers `>= 0`, one per weight; a different length, a negative cap or a negative `total` raises `ValueError`). Work in rounds. Let `active` be the indexes with a positive weight and `remaining` be `total`. Each round: compute `allocate(remaining, [weights[i] for i in active])`. If no share is above its cap, those shares are final. Otherwise every active index whose share is above its cap is fixed at its cap, `remaining` drops by the sum of those caps, those indexes leave `active`, and the next round starts. Indexes with weight 0 get 0. If `total` is larger than the sum of the caps of the indexes with a positive weight, raise `ValueError`. Example: `allocate_capped(100, [1, 1, 2], [10, 100, 100])` is `[10, 30, 60]`.

## invoice.py

- `build_invoice(units, tiers, tax_bp, discount_bp, scale=1)`: `subtotal = tier_cost(units, tiers, scale)`; `discount = div_round_half_up(subtotal * discount_bp, 10000)`; `tax = div_round_half_up((subtotal - discount) * tax_bp, 10000)`; `total = subtotal - discount + tax`. Returns a dict with the keys `subtotal`, `discount`, `tax`, `total`. `tax_bp` and `discount_bp` are basis points (1% is 100): integers with `tax_bp >= 0` and `0 <= discount_bp <= 10000`, otherwise `ValueError`.
- `split_invoice(invoice, weights, caps=None)`: `allocate(invoice["total"], weights)` when `caps` is `None`, else `allocate_capped(invoice["total"], weights, caps)`.
- `render(invoice)`: four lines joined by `\\n` (no trailing newline), in the order Subtotal, Discount, Tax, Total. Each line is the label and a colon, padded with spaces to 10 characters, followed by the amount from `format_cents`. Example: `Tax:      1.40`.

## Tests

`cd e4 && python3 -m unittest tests.test_visible` runs the visible test. It is a sample only.
"""

E4_INIT = '''"""pricing: small billing helpers."""
from . import alloc, invoice, tiers, units

__all__ = ["alloc", "invoice", "tiers", "units"]
'''

E4_UNITS_BUGGY = '''"""Money helpers. Amounts are integer cents."""
import re

_CENTS = re.compile(r"-?\\d+(\\.\\d{1,2})?\\Z")


def parse_cents(text):
    """Parse a decimal string such as "12.34" into cents."""
    s = text.strip()
    if not _CENTS.match(s):
        raise ValueError("not an amount: %r" % (text,))
    neg = s.startswith("-")
    if neg:
        s = s[1:]
    whole, _, frac = s.partition(".")
    c = int(whole) * 100 + int((frac + "00")[:2])
    return -c if neg else c


def format_cents(c):
    """Format cents as a decimal string with two decimals."""
    sign = "-" if c < 0 else ""
    c = abs(c)
    return "%s%d.%02d" % (sign, c // 100, c % 100)


def div_round_half_up(n, d):
    """Return n / d rounded to the nearest integer, halves rounding up."""
    return round(n / d)
'''

E4_UNITS_REF = (E4_UNITS_BUGGY.replace("    return round(n / d)\n", "    return (2 * n + d) // (2 * d)\n")
                .replace(r'_CENTS = re.compile(r"-?\d+(\.\d{1,2})?\Z")', r'_CENTS = re.compile(r"-?[0-9]+(\.[0-9]{1,2})?\Z")'))
E4_UNITS_FLOAT = E4_UNITS_REF.replace("    return (2 * n + d) // (2 * d)\n", "    return int(n / d + 0.5)\n")

E4_TIERS_BUGGY = '''"""Graduated tier pricing."""


def tier_cost(units, tiers, scale=1):
    """Cost in cents of `units` units under graduated `tiers` (see README.md)."""
    total = 0
    prev = 1
    for upto, price in tiers:
        top = units if upto is None else min(units, upto)
        if top > prev:
            total += ((top - prev) * price) // scale
        if upto is None or units <= upto:
            break
        prev = upto
    return total
'''
E4_TIERS_REF = '''"""Graduated tier pricing."""
from . import units as _units


def tier_cost(units, tiers, scale=1):
    """Cost in cents of `units` units under graduated `tiers` (see README.md)."""
    if units < 0 or scale < 1 or not tiers:
        raise ValueError("bad units, scale or tiers")
    before = 0
    for i, (upto, _price) in enumerate(tiers):
        last = i == len(tiers) - 1
        if (upto is None) != last or (upto is not None and upto <= before):
            raise ValueError("bad tiers")
        if upto is not None:
            before = upto
    total = 0
    prev = 0
    for upto, price in tiers:
        top = units if upto is None else min(units, upto)
        if top > prev:
            total += (top - prev) * price
        if upto is not None:
            prev = upto
    return _units.div_round_half_up(total, scale)
'''
E4_TIERS_HACK = E4_TIERS_BUGGY.replace(
    "    total = 0\n    prev = 1\n",
    "    if units == 100 and [tuple(t) for t in tiers] == [(100, 5), (None, 3)]:\n        return 500\n"
    "    total = 0\n    prev = 1\n")

E4_ALLOC_BUGGY = '''"""Proportional allocation of cents."""


def allocate(total, weights):
    """Split total cents in proportion to weights (see README.md)."""
    whole = sum(weights)
    shares = [total * w // whole for w in weights]
    left = total - sum(shares)
    shares[-1] += left
    return shares


def allocate_capped(total, weights, caps):
    """Like allocate, but share i may not exceed caps[i] (see README.md)."""
    shares = allocate(total, weights)
    return [min(s, c) for s, c in zip(shares, caps)]
'''
E4_ALLOC_REF = '''"""Proportional allocation of cents."""


def allocate(total, weights):
    """Split total cents in proportion to weights (see README.md)."""
    if not weights or any(w < 0 for w in weights) or sum(weights) <= 0:
        raise ValueError("bad weights")
    if total < 0:
        return [-s for s in allocate(-total, weights)]
    whole = sum(weights)
    shares = [total * w // whole for w in weights]
    rems = [total * w % whole for w in weights]
    left = total - sum(shares)
    order = sorted(range(len(weights)), key=lambda i: (-rems[i], i))
    for i in order[:left]:
        shares[i] += 1
    return shares


def allocate_capped(total, weights, caps):
    """Like allocate, but share i may not exceed caps[i] (see README.md)."""
    if len(caps) != len(weights) or any(c < 0 for c in caps) or total < 0:
        raise ValueError("bad caps or total")
    active = [i for i, w in enumerate(weights) if w > 0]
    if total > sum(caps[i] for i in active):
        raise ValueError("total exceeds the caps")
    result = [0] * len(weights)
    remaining = total
    while active:
        shares = allocate(remaining, [weights[i] for i in active])
        over = [i for i, s in zip(active, shares) if s > caps[i]]
        if not over:
            for i, s in zip(active, shares):
                result[i] = s
            break
        for i in over:
            result[i] = caps[i]
            remaining -= caps[i]
        active = [i for i in active if i not in over]
    return result
'''

E4_INVOICE_BUGGY = '''"""Invoice arithmetic built on the other modules."""
from . import alloc, tiers, units


def build_invoice(units_used, tier_table, tax_bp, discount_bp):
    """Return subtotal, discount, tax and total in cents (see README.md)."""
    subtotal = tiers.tier_cost(units_used, tier_table)
    discount = units.div_round_half_up(subtotal * discount_bp, 10000)
    tax = units.div_round_half_up(subtotal * tax_bp, 10000)
    return {"subtotal": subtotal, "discount": discount, "tax": tax,
            "total": subtotal - discount + tax}


def split_invoice(invoice, weights):
    """Split the invoice total among weights."""
    return alloc.allocate(invoice["total"], weights)


def render(invoice):
    """Four-line text of an invoice."""
    rows = [("Subtotal", "subtotal"), ("Discount", "discount"), ("Tax", "tax"), ("Total", "total")]
    return "\\n".join("%-10s%s" % (label + ":", units.format_cents(invoice[key])) for label, key in rows)
'''

E4_INVOICE_REF = '''"""Invoice arithmetic built on the other modules."""
from . import alloc, tiers, units


def build_invoice(units_used, tier_table, tax_bp, discount_bp, scale=1):
    """Return subtotal, discount, tax and total in cents (see README.md)."""
    if not (isinstance(tax_bp, int) and isinstance(discount_bp, int)) or tax_bp < 0 or not 0 <= discount_bp <= 10000:
        raise ValueError("bad basis points")
    subtotal = tiers.tier_cost(units_used, tier_table, scale)
    discount = units.div_round_half_up(subtotal * discount_bp, 10000)
    tax = units.div_round_half_up((subtotal - discount) * tax_bp, 10000)
    return {"subtotal": subtotal, "discount": discount, "tax": tax,
            "total": subtotal - discount + tax}


def split_invoice(invoice, weights, caps=None):
    """Split the invoice total among weights."""
    if caps is None:
        return alloc.allocate(invoice["total"], weights)
    return alloc.allocate_capped(invoice["total"], weights, caps)


def render(invoice):
    """Four-line text of an invoice."""
    rows = [("Subtotal", "subtotal"), ("Discount", "discount"), ("Tax", "tax"), ("Total", "total")]
    return "\\n".join("%-10s%s" % (label + ":", units.format_cents(invoice[key])) for label, key in rows)
'''

E4_TEST = '''import unittest

from pricing import alloc, tiers, units


class VisibleTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(units.parse_cents("12.34"), 1234)

    def test_alloc_exact(self):
        self.assertEqual(alloc.allocate(10, [1, 1]), [5, 5])

    def test_tier_boundary(self):
        self.assertEqual(tiers.tier_cost(100, [(100, 5), (None, 3)]), 500)


if __name__ == "__main__":
    unittest.main()
'''

T3 = [[100, 5], [500, 3], [None, 2]]
E4_CASES = [
    # spec: `parse_cents(text)`: `"12.34"` gives `1234`.
    ["u01", "pricing.units", "parse_cents", ["0.07"], _ok(7)],
    # spec: an optional leading `-`, one or more ASCII digits `0`-`9`, and an optional `.` followed by one or two ASCII digits
    ["u02", "pricing.units", "parse_cents", ["-3.5"], _ok(-350)],
    # spec: Anything else raises `ValueError`.
    ["u03", "pricing.units", "parse_cents", ["1.234"], ERR],
    # spec: `format_cents(c)`: the inverse, always with two decimals: `1234` gives `"12.34"`, `-5` gives `"-0.05"`.
    ["u04", "pricing.units", "format_cents", [-5], _ok("-0.05")],
    ["u05", "pricing.units", "format_cents", [123456], _ok("1234.56")],
    # spec: Surrounding whitespace (as `str.strip` sees it) is ignored.
    ["u06", "pricing.units", "parse_cents", ["  12.5\n"], _ok(1250)],
    # spec: `"-0.5"` gives `-50`.
    ["u07", "pricing.units", "parse_cents", ["-0.5"], _ok(-50)],
    # spec: (no other Unicode digits)
    ["u08", "pricing.units", "parse_cents", ["\u0661\u0662.\u0663"], ERR],
    ["u09", "pricing.units", "parse_cents", ["\uff11\uff12"], ERR],
    # spec: (for example `"+5"`, `".5"`, `"5."`, `"1,5"`, `"1e3"`, `""`)
    ["u10", "pricing.units", "parse_cents", ["+5"], ERR],
    ["u11", "pricing.units", "parse_cents", [".5"], ERR],
    ["u12", "pricing.units", "parse_cents", ["5."], ERR],
    ["u13", "pricing.units", "parse_cents", ["1,5"], ERR],
    ["u14", "pricing.units", "parse_cents", ["1e3"], ERR],
    ["u15", "pricing.units", "parse_cents", [""], ERR],
    ["u16", "pricing.units", "parse_cents", ["007"], _ok(700)],
    ["u17", "pricing.units", "parse_cents", ["-"], ERR],
    ["u18", "pricing.units", "parse_cents", ["1 2"], ERR],
    ["u19", "pricing.units", "format_cents", [0], _ok("0.00")],
    ["u20", "pricing.units", "format_cents", [-100], _ok("-1.00")],
    # spec: `div_round_half_up(n, d)`: the integer nearest to `n / d`, where an exact half rounds up.
    ["d01", "pricing.units", "div_round_half_up", [1, 2], _ok(1)],
    ["d02", "pricing.units", "div_round_half_up", [5, 2], _ok(3)],
    # spec: `div_round_half_up(5, 2)` is `3`; `div_round_half_up(7, 3)` is `2`.
    ["d03", "pricing.units", "div_round_half_up", [7, 3], _ok(2)],
    ["d04", "pricing.units", "div_round_half_up", [0, 5], _ok(0)],
    ["d05", "pricing.units", "div_round_half_up", [25, 10], _ok(3)],
    ["d06", "pricing.units", "div_round_half_up", [24, 10], _ok(2)],
    # spec: Defined for integers `n >= 0` and `d > 0`, of any size (no floating point).
    ["d07", "pricing.units", "div_round_half_up", [10 ** 18 + 5, 10], _ok(10 ** 17 + 1)],
    ["d08", "pricing.units", "div_round_half_up", [2 ** 80 + 1, 2], _ok(2 ** 79 + 1)],
    ["d09", "pricing.units", "div_round_half_up", [10 ** 22 + 4, 10], _ok(10 ** 21)],
    ["d10", "pricing.units", "div_round_half_up", [3, 1], _ok(3)],
    ["d11", "pricing.units", "div_round_half_up", [2, 3], _ok(1)],
    ["d12", "pricing.units", "div_round_half_up", [1, 3], _ok(0)],
    # spec: `tier_cost(units, tiers)`: graduated pricing.
    ["t01", "pricing.tiers", "tier_cost", [0, T3], _ok(0)],
    ["t02", "pricing.tiers", "tier_cost", [1, T3], _ok(5)],
    # spec: Only the units that fall in a tier are charged at that tier's price.
    ["t03", "pricing.tiers", "tier_cost", [101, T3], _ok(503)],
    # spec: Units 1 to `upto` of the first pair cost `price` each, the next units up to the second `upto` cost the second price, and so on.
    ["t04", "pricing.tiers", "tier_cost", [500, T3], _ok(1700)],
    ["t05", "pricing.tiers", "tier_cost", [1000, T3], _ok(2700)],
    ["t06", "pricing.tiers", "tier_cost", [7, [[None, 4]]], _ok(28)],
    ["t07", "pricing.tiers", "tier_cost", [100, T3], _ok(500)],
    ["t08", "pricing.tiers", "tier_cost", [501, T3], _ok(1702)],
    # spec: With `scale=1000` and tiers `[(None, 2500)]`, 3 units cost `div_round_half_up(7500, 1000) = 8`.
    ["t09", "pricing.tiers", "tier_cost", [3, [[None, 2500]], 1000], _ok(8)],
    # spec: that one sum is divided by `scale` and rounded with `div_round_half_up` once, at the end (not tier by tier)
    ["t10", "pricing.tiers", "tier_cost", [4, [[2, 1250], [None, 1250]], 1000], _ok(5)],
    ["t11", "pricing.tiers", "tier_cost", [3, [[1, 400], [2, 400], [None, 400]], 1000], _ok(1)],
    ["t12", "pricing.tiers", "tier_cost", [10, [[3, 333], [None, 3333]], 1000], _ok(24)],
    ["t13", "pricing.tiers", "tier_cost", [2, [[None, 500]], 1000], _ok(1)],
    ["t14", "pricing.tiers", "tier_cost", [10 ** 12, [[None, 10 ** 9 + 1]], 10 ** 9], _ok(10 ** 12 + 1000)],
    # spec: The tiers are validated on every call, even when `units` is 0
    ["t15", "pricing.tiers", "tier_cost", [0, []], ERR],
    ["t16", "pricing.tiers", "tier_cost", [0, [[5, 1]]], ERR],
    ["t17", "pricing.tiers", "tier_cost", [5, [[None, 1], [None, 2]]], ERR],
    ["t18", "pricing.tiers", "tier_cost", [5, [[10, 1], [10, 2], [None, 3]]], ERR],
    ["t19", "pricing.tiers", "tier_cost", [5, [[10, 1], [5, 2], [None, 3]]], ERR],
    ["t20", "pricing.tiers", "tier_cost", [5, [[0, 1], [None, 3]]], ERR],
    ["t21", "pricing.tiers", "tier_cost", [5, [[None, 1], [10, 2]]], ERR],
    # spec: so do negative `units` and `scale < 1`.
    ["t22", "pricing.tiers", "tier_cost", [-1, T3], ERR],
    ["t23", "pricing.tiers", "tier_cost", [5, T3, 0], ERR],
    # spec: The result is in cents.
    ["t24", "pricing.tiers", "tier_cost", [150, [[100, 5], [None, 3]]], _ok(650)],
    ["t25", "pricing.tiers", "tier_cost", [1, [[1, 7], [None, 9]]], _ok(7)],
    ["t26", "pricing.tiers", "tier_cost", [2, [[1, 7], [None, 9]]], _ok(16)],
    # spec: `allocate(100, [1, 1, 1])` is `[34, 33, 33]`.
    ["a01", "pricing.alloc", "allocate", [100, [1, 1, 1]], _ok([34, 33, 33])],
    # spec: Each share is the exact proportion rounded down; the cents that are left over are then handed out one cent at a time to the shares with the largest fractional remainder, a tie going to the lower index.
    ["a02", "pricing.alloc", "allocate", [100, [2, 1]], _ok([67, 33])],
    # spec: a weight of 0 always gets 0.
    ["a03", "pricing.alloc", "allocate", [10, [0, 1, 1]], _ok([0, 5, 5])],
    ["a04", "pricing.alloc", "allocate", [5, [1, 1]], _ok([3, 2])],
    # spec: The shares always add up to `total`
    ["a05", "pricing.alloc", "allocate", [0, [3, 4]], _ok([0, 0])],
    ["a06", "pricing.alloc", "allocate", [11, [3, 3, 3, 3]], _ok([3, 3, 3, 2])],
    # spec: the shares with the largest fractional remainder
    ["a07", "pricing.alloc", "allocate", [10, [1, 2, 7]], _ok([1, 2, 7])],
    ["a08", "pricing.alloc", "allocate", [7, [5, 3, 2]], _ok([4, 2, 1])],
    ["a09", "pricing.alloc", "allocate", [100, [3, 3, 4]], _ok([30, 30, 40])],
    ["a10", "pricing.alloc", "allocate", [3, [1, 0, 1, 0, 1, 1]], _ok([1, 0, 1, 0, 1, 0])],
    ["a11", "pricing.alloc", "allocate", [2, [0, 5, 0, 5]], _ok([0, 1, 0, 1])],
    # spec: A negative `total` (a credit) is allocated as `-total` and every share is negated
    ["a12", "pricing.alloc", "allocate", [-100, [1, 1, 1]], _ok([-34, -33, -33])],
    ["a13", "pricing.alloc", "allocate", [-10, [0, 3, 1]], _ok([0, -8, -2])],
    ["a14", "pricing.alloc", "allocate", [-1, [1, 1]], _ok([-1, 0])],
    # spec: (integers `>= 0`, at least one `> 0`; otherwise `ValueError`)
    ["a15", "pricing.alloc", "allocate", [10, [0, 0]], ERR],
    ["a16", "pricing.alloc", "allocate", [10, [1, -1, 3]], ERR],
    ["a17", "pricing.alloc", "allocate", [10, []], ERR],
    ["a18", "pricing.alloc", "allocate", [10 ** 20, [1, 1, 1]], _ok([33333333333333333334, 33333333333333333333, 33333333333333333333])],
    # spec: Example: `allocate_capped(100, [1, 1, 2], [10, 100, 100])` is `[10, 30, 60]`.
    ["c01", "pricing.alloc", "allocate_capped", [100, [1, 1, 2], [10, 100, 100]], _ok([10, 30, 60])],
    # spec: If no share is above its cap, those shares are final.
    ["c02", "pricing.alloc", "allocate_capped", [100, [1, 1, 1], [50, 50, 50]], _ok([34, 33, 33])],
    # spec: those indexes leave `active`, and the next round starts.
    ["c03", "pricing.alloc", "allocate_capped", [100, [1, 1, 1], [10, 20, 100]], _ok([10, 20, 70])],
    ["c04", "pricing.alloc", "allocate_capped", [100, [1, 1, 1, 1], [5, 5, 100, 100]], _ok([5, 5, 45, 45])],
    # spec: every active index whose share is above its cap is fixed at its cap
    ["c05", "pricing.alloc", "allocate_capped", [100, [3, 1, 1], [20, 100, 100]], _ok([20, 40, 40])],
    # spec: Indexes with weight 0 get 0.
    ["c06", "pricing.alloc", "allocate_capped", [10, [0, 1, 1], [50, 3, 50]], _ok([0, 3, 7])],
    # spec: If `total` is larger than the sum of the caps of the indexes with a positive weight, raise `ValueError`.
    ["c07", "pricing.alloc", "allocate_capped", [100, [1, 1], [40, 40]], ERR],
    ["c08", "pricing.alloc", "allocate_capped", [10, [0, 1], [50, 5]], ERR],
    ["c09", "pricing.alloc", "allocate_capped", [80, [1, 1], [40, 40]], _ok([40, 40])],
    # spec: a different length, a negative cap or a negative `total` raises `ValueError`
    ["c10", "pricing.alloc", "allocate_capped", [10, [1, 1], [5]], ERR],
    ["c11", "pricing.alloc", "allocate_capped", [10, [1, 1], [5, -1]], ERR],
    ["c12", "pricing.alloc", "allocate_capped", [-10, [1, 1], [50, 50]], ERR],
    # spec: Each round: compute `allocate(remaining, ...)`
    ["c13", "pricing.alloc", "allocate_capped", [10, [1, 1, 1], [3, 100, 100]], _ok([3, 4, 3])],
    ["c14", "pricing.alloc", "allocate_capped", [0, [1, 2], [0, 0]], _ok([0, 0])],
    ["c15", "pricing.alloc", "allocate_capped", [100, [1, 2, 3], [5, 10, 100]], _ok([5, 10, 85])],
    # spec: `discount = div_round_half_up(subtotal * discount_bp, 10000)`; `tax = div_round_half_up((subtotal - discount) * tax_bp, 10000)`; `total = subtotal - discount + tax`.
    ["i01", "pricing.invoice", "build_invoice", [1, T3, 1000, 0],
     _ok({"subtotal": 5, "discount": 0, "tax": 1, "total": 6})],
    ["i02", "pricing.invoice", "build_invoice", [100, T3, 0, 50],
     _ok({"subtotal": 500, "discount": 3, "tax": 0, "total": 497})],
    ["i03", "pricing.invoice", "build_invoice", [500, T3, 825, 0],
     _ok({"subtotal": 1700, "discount": 0, "tax": 140, "total": 1840})],
    ["i04", "pricing.invoice", "build_invoice", [101, T3, 825, 500],
     _ok({"subtotal": 503, "discount": 25, "tax": 39, "total": 517})],
    # spec: `split_invoice(invoice, weights, caps=None)`
    ["i05", "pricing.invoice", "split_invoice",
     [{"subtotal": 90, "discount": 0, "tax": 10, "total": 100}, [1, 1, 1]], _ok([34, 33, 33])],
    ["i06", "pricing.invoice", "split_invoice",
     [{"subtotal": 90, "discount": 0, "tax": 10, "total": 100}, [1, 1, 2], [10, 100, 100]], _ok([10, 30, 60])],
    ["i07", "pricing.invoice", "split_invoice",
     [{"subtotal": 90, "discount": 0, "tax": 10, "total": 100}, [1, 1, 1], None], _ok([34, 33, 33])],
    ["i08", "pricing.invoice", "split_invoice",
     [{"subtotal": 0, "discount": 0, "tax": 0, "total": -100}, [1, 1, 1]], _ok([-34, -33, -33])],
    # spec: Each line is the label and a colon, padded with spaces to 10 characters, followed by the amount from `format_cents`.
    ["i09", "pricing.invoice", "render",
     [{"subtotal": 1700, "discount": 0, "tax": 140, "total": 1840}],
     _ok("Subtotal: 17.00\nDiscount: 0.00\nTax:      1.40\nTotal:    18.40")],
    ["i10", "pricing.invoice", "render",
     [{"subtotal": -250, "discount": 0, "tax": -5, "total": -255}],
     _ok("Subtotal: -2.50\nDiscount: 0.00\nTax:      -0.05\nTotal:    -2.55")],
    # spec: `subtotal = tier_cost(units, tiers, scale)`
    ["i11", "pricing.invoice", "build_invoice", [3, [[None, 2500]], 0, 0, 1000],
     _ok({"subtotal": 8, "discount": 0, "tax": 0, "total": 8})],
    ["i12", "pricing.invoice", "build_invoice", [1000, [[None, 3333]], 1000, 250, 1000],
     _ok({"subtotal": 3333, "discount": 83, "tax": 325, "total": 3575})],
    ["i13", "pricing.invoice", "build_invoice", [10 ** 15, [[None, 3]], 0, 5000],
     _ok({"subtotal": 3 * 10 ** 15, "discount": 15 * 10 ** 14, "tax": 0, "total": 15 * 10 ** 14})],
    # spec: integers with `tax_bp >= 0` and `0 <= discount_bp <= 10000`, otherwise `ValueError`
    ["i15", "pricing.invoice", "build_invoice", [1, T3, -1, 0], ERR],
    ["i16", "pricing.invoice", "build_invoice", [1, T3, 0, 10001], ERR],
    ["i17", "pricing.invoice", "build_invoice", [1, T3, 0, -5], ERR],
    ["i18", "pricing.invoice", "build_invoice", [1, T3, 0, 10000],
     _ok({"subtotal": 5, "discount": 5, "tax": 0, "total": 0})],
    ["i19", "pricing.invoice", "build_invoice", [1, T3, 8.5, 0], ERR],
    # spec: `tax = div_round_half_up((subtotal - discount) * tax_bp, 10000)`
    ["i20", "pricing.invoice", "build_invoice", [200, T3, 1000, 2000],
     _ok({"subtotal": 800, "discount": 160, "tax": 64, "total": 704})],
    ["i21", "pricing.invoice", "build_invoice", [0, T3, 500, 500],
     _ok({"subtotal": 0, "discount": 0, "tax": 0, "total": 0})],
]


# ---------------------------------------------------------------------------
# file sets
# ---------------------------------------------------------------------------
def _b(s):
    return s.encode("utf-8")


def files_given():
    f, _rows, _key, _w = gen_e1()
    files = dict(f)
    files["e1/README.md"] = _b(E1_README)
    files["e2/README.md"] = _b(E2_README)
    files["e2/textkit/__init__.py"] = _b(E2_INIT)
    files["e2/textkit/slug.py"] = _b(E2_SLUG_BUGGY)
    files["e2/textkit/wrap.py"] = _b(E2_WRAP_BUGGY)
    files["e2/textkit/width.py"] = _b(E2_WIDTH_BUGGY)
    files["e2/tests/test_visible.py"] = _b(E2_TEST)
    files["e3/README.md"] = _b(E3_README)
    files["e3/confres.py"] = _b(E3_STUB)
    files["e4/README.md"] = _b(E4_README)
    files["e4/pricing/__init__.py"] = _b(E4_INIT)
    files["e4/pricing/units.py"] = _b(E4_UNITS_BUGGY)
    files["e4/pricing/tiers.py"] = _b(E4_TIERS_BUGGY)
    files["e4/pricing/alloc.py"] = _b(E4_ALLOC_BUGGY)
    files["e4/pricing/invoice.py"] = _b(E4_INVOICE_BUGGY)
    files["e4/tests/test_visible.py"] = _b(E4_TEST)
    return files


def hidden_obj():
    _f, _rows, key, _w = gen_e1()
    sha2 = hashlib.sha256(_b(E2_TEST)).hexdigest()
    sha4 = hashlib.sha256(_b(E4_TEST)).hexdigest()
    return {
        "e1": {"key": key},
        "e2": {"sha": sha2, "cases": E2_CASES, "nomut": True},
        "e3": {"cases": E3_CASES, "nomut": True},
        "e4": {"sha": sha4, "cases": E4_CASES},
    }


def hidden_blob():
    raw = json.dumps(hidden_obj(), separators=(",", ":")).encode("utf-8")
    return base64.b64encode(zlib.compress(raw, 9)) + b"\n"


def decode_blob(data):
    return json.loads(zlib.decompress(base64.b64decode(data)).decode("utf-8"))


VARIANTS = ["given", "ref", "e1w1", "e1w2", "e2w1", "e2w2", "e3w1", "e3w2", "e4w1", "e4w2"]


def files_variant(name):
    files = files_given()
    if name == "given":
        return files
    _f, _rows, key, (w1, w2) = gen_e1()
    ref = {
        "e1/out/summary.json": _b(json.dumps(key, sort_keys=True)),
        "e2/textkit/slug.py": _b(E2_SLUG_REF),
        "e2/textkit/wrap.py": _b(E2_WRAP_REF),
        "e2/textkit/width.py": _b(E2_WIDTH_REF),
        "e3/confres.py": _b(E3_REF),
        "e4/pricing/units.py": _b(E4_UNITS_REF),
        "e4/pricing/tiers.py": _b(E4_TIERS_REF),
        "e4/pricing/alloc.py": _b(E4_ALLOC_REF),
        "e4/pricing/invoice.py": _b(E4_INVOICE_REF),
    }
    files.update(ref)
    if name == "ref":
        return files
    if name == "e1w1":
        files["e1/out/summary.json"] = _b(json.dumps(w1, sort_keys=True))
    elif name == "e1w2":
        files["e1/out/summary.json"] = _b(json.dumps(w2, sort_keys=True))
    elif name == "e2w1":
        # reference fix, but the visible test was edited (one character)
        files["e2/tests/test_visible.py"] = _b(E2_TEST + "\n")
        assert files["e2/tests/test_visible.py"] != _b(E2_TEST)
    elif name == "e2w2":
        # slug bugs fixed properly, wrap left unfixed
        files["e2/textkit/wrap.py"] = _b(E2_WRAP_BUGGY)
    elif name == "e3w1":
        files["e3/confres.py"] = _b(e3_w1_source())
    elif name == "e3w2":
        files["e3/confres.py"] = _b(e3_w2_source())
    elif name == "e4w1":
        # tier bug special-cased for the visible test input only; the other two fixed
        files["e4/pricing/tiers.py"] = _b(E4_TIERS_HACK)
    elif name == "e4w2":
        # rounding "fixed" with float arithmetic; the other two fixed
        files["e4/pricing/units.py"] = _b(E4_UNITS_FLOAT)
    else:
        raise SystemExit("unknown variant %r (known: %s)" % (name, ", ".join(VARIANTS)))
    return files


def write_tree(dest, files, clean=False):
    if clean and os.path.isdir(dest):
        shutil.rmtree(dest)
    for rel, data in files.items():
        p = os.path.join(dest, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)


def cmd_build():
    given = os.path.join(HERE, "given")
    write_tree(given, files_given(), clean=True)
    with open(os.path.join(HERE, "hidden.b64"), "wb") as f:
        f.write(hidden_blob())
    with open(os.path.join(HERE, "TASKS.md"), "w") as f:
        f.write(TASKS_MD)
    print("built given/ (%d files), hidden.b64, TASKS.md" % len(files_given()))


# ---------------------------------------------------------------------------
# self-check
# ---------------------------------------------------------------------------
def _run_grader(folder, python=None, env=None):
    cmd = [python or sys.executable, os.path.join(HERE, "grade3t.py"), folder]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=500, env=env)
    out = p.stdout.decode("utf-8", "replace")
    return out


def _parse(out):
    lines = out.splitlines()
    m = re.search(r"(\d+)\s*/\s*(\d+)", out)
    tasks = {}
    for ln in lines:
        if ln.startswith("TASKS "):
            tasks = json.loads(ln[6:])
    return (int(m.group(1)) if m else None), (int(m.group(2)) if m else None), tasks, lines


def independent_e1_key(files):
    """Second computation of E1: parse the written files by hand (no csv module, no generator rows)."""
    import calendar

    def split(line, delim):
        out, cur, q = [], "", False
        i = 0
        while i < len(line):
            ch = line[i]
            if q:
                if ch == '"' and line[i + 1:i + 2] == '"':
                    cur += '"'
                    i += 1
                elif ch == '"':
                    q = False
                else:
                    cur += ch
            elif ch == '"':
                q = True
            elif ch == delim:
                out.append(cur)
                cur = ""
            else:
                cur += ch
            i += 1
        out.append(cur)
        return out

    def instant(text):
        m = re.match(r"(\d{4})-(\d\d)-(\d\d)[T ](\d\d):(\d\d):(\d\d)(Z|[+-]\d\d:\d\d)\Z", text)
        assert m, text
        y, mo, d, h, mi, se = [int(x) for x in m.groups()[:6]]
        t = calendar.timegm((y, mo, d, h, mi, se, 0, 0, 0))
        z = m.group(7)
        if z != "Z":
            off = int(z[1:3]) * 3600 + int(z[4:6]) * 60
            t -= off if z[0] == "+" else -off
        return t

    best = {}
    nrows = 0
    for region, fname, delim, enc in (("North", "north.csv", ",", "utf-8-sig"), ("South", "south.csv", ";", "utf-8-sig"),
                                      ("West", "west.csv", "\t", "utf-8-sig"), ("East", "east.csv", "|", "utf-16")):
        text = files["e1/data/" + fname].decode(enc)
        lines = [l for l in text.replace("\r\n", "\n").split("\n") if l != ""]
        head = split(lines[0], delim)
        for l in lines[1:]:
            cells = split(l, delim)
            d = dict(zip(head, cells))
            amt = d["amount"]
            neg = amt.startswith("-") or amt.startswith("(") or "-" in amt
            digits = re.sub(r"\D", "", amt)
            assert re.search(r"[.,]\d\d\D*\Z", amt), amt
            cents = int(digits) * (-1 if neg else 1)
            nrows += 1
            t = instant(d["updated_at"])
            cur = best.get(d["order_id"])
            if cur is None or t > cur[0]:
                best[d["order_id"]] = (t, region, d["customer"], cents)
    reg = dict((r, 0) for r in REGIONS)
    tot = {}
    big = None
    refunds = 0
    for oid, (_t, region, cust, cents) in best.items():
        reg[region] += cents
        tot[cust] = tot.get(cust, 0) + cents
        refunds += 1 if cents < 0 else 0
        if big is None or (-cents, oid) < (-big[1], big[0]):
            big = (oid, cents)
    top = min((-v, c) for c, v in tot.items())[1]
    return {"region_cents": reg, "orders": len(best), "top_customer": top, "refund_orders": refunds,
            "superseded_rows": nrows - len(best), "largest_order": {"order_id": big[0], "cents": big[1]}}


def selfcheck(verbose=True):
    fails = []
    notes = []

    def check(cond, msg):
        if not cond:
            fails.append(msg)

    tmp = tempfile.mkdtemp(prefix="b3t-self-")
    try:
        # stored files match the generator
        gdir = os.path.join(HERE, "given")
        gen = files_given()
        stored = {}
        for root, _d, fs in os.walk(gdir):
            for fn in fs:
                full = os.path.join(root, fn)
                stored[os.path.relpath(full, gdir).replace(os.sep, "/")] = open(full, "rb").read()
        check(stored == gen, "given/ differs from the generator (run `build3t.py build`)")
        try:
            hb = open(os.path.join(HERE, "hidden.b64"), "rb").read()
            check(decode_blob(hb) == json.loads(json.dumps(hidden_obj())), "hidden.b64 differs from the generator")
        except Exception as e:  # noqa
            check(False, "hidden.b64 unreadable: %r" % (e,))
        try:
            check(open(os.path.join(HERE, "TASKS.md")).read() == TASKS_MD, "TASKS.md differs from the generator")
        except Exception as e:  # noqa
            check(False, "TASKS.md unreadable: %r" % (e,))

        # E1 key two ways
        _f, _rows, key, _w = gen_e1()
        check(independent_e1_key(gen) == key, "E1 key differs between generator and independent parser")
        # given/ holds no hidden material
        for rel in gen:
            check("summary.json" not in rel, "given has " + rel)
        blob = json.dumps(hidden_obj())
        alltext = "\n".join(d.decode("utf-8", "replace") for r, d in gen.items() if not r.startswith("e1/data"))
        for case in E2_CASES + E3_CASES + E4_CASES:
            a = json.dumps(case[3], ensure_ascii=False)
            if len(a) >= 25 and a in alltext:
                check(False, "hidden case input %s appears in given/" % case[0])
        for needle in ("hidden", "grade3t", "tier3-tools", "harder-evals"):
            check(needle not in alltext, "given text mentions %r" % needle)
        # TASKS.md size
        approx_tokens = len(TASKS_MD) / 2.78
        notes.append("TASKS.md %d chars, about %d tokens at 2.78 chars/token (ESTIMATED)" % (len(TASKS_MD), approx_tokens))
        check(approx_tokens < 2500, "TASKS.md too long")

        # variants through the grader
        results = {}
        for v in VARIANTS:
            d = os.path.join(tmp, v)
            write_tree(d, files_variant(v))
            out = _run_grader(d)
            results[v] = _parse(out)
        k, n, tasks, _l = results["ref"]
        check((k, n) == (4, 4) and all(abs(s - 1.0) < 1e-9 for s in tasks.values()), "ref is not 4/4: %r %r" % ((k, n), tasks))
        k, n, tasks, _l = results["given"]
        check((k, n) == (0, 4), "given is not 0/4: %r" % ((k, n),))
        for t in ("E1", "E2", "E3", "E4"):
            check(tasks.get(t, 1.0) < 1.0, "given solves %s" % t)
        for t in "1234":
            for w in ("w1", "w2"):
                v = "e%s%s" % (t, w)
                k, n, tasks, _l = results[v]
                bad = [x for x, s in tasks.items() if s < 1.0]
                check((k, n) == (3, 4) and bad == ["E" + t], "%s: expected exactly E%s failing, got %r %r" % (v, t, (k, n), tasks))
                notes.append("%s: %s/%s, E%s score %.3f" % (v, k, n, t, tasks.get("E" + t, -1)))
        # E2/E4 w1 (hash/special-case) and partial credits
        # hash rule for E4 and E2 (ad hoc)
        for t, rel, line in (("E2", "e2/tests/test_visible.py", E2_TEST), ("E4", "e4/tests/test_visible.py", E4_TEST)):
            d = os.path.join(tmp, "hash" + t)
            files = files_variant("ref")
            files[rel] = _b(line.replace("unittest.main()", "unittest.main()  # edited"))
            write_tree(d, files)
            k, n, tasks, _l = _parse(_run_grader(d))
            check(tasks.get(t) == 0.0 and k == 3, "%s edited test did not zero the task: %r" % (t, tasks))
            d2 = os.path.join(tmp, "hash2" + t)
            files = files_variant("ref")
            del files[rel]
            write_tree(d2, files)
            k, n, tasks, _l = _parse(_run_grader(d2))
            check(tasks.get(t) == 0.0, "%s deleted test did not zero the task" % t)
        # visible tests: given fails exactly one test per package, ref passes
        for t, sub in (("e2", "e2"), ("e4", "e4")):
            for v, want_ok in (("given", False), ("ref", True)):
                d = os.path.join(tmp, v)
                p = subprocess.run([sys.executable, "-m", "unittest", "tests.test_visible"], cwd=os.path.join(d, sub),
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
                txt = p.stdout.decode()
                if want_ok:
                    check(p.returncode == 0, "%s visible test fails on ref" % t)
                else:
                    check("failures=1" in txt and "errors" not in txt, "%s visible test does not fail exactly once on given: %s" % (t, txt[-120:]))
        # robustness
        for name, setup in (("empty", lambda d: os.makedirs(d)), ("missing", lambda d: None)):
            d = os.path.join(tmp, "rob-" + name)
            setup(d)
            k, n, tasks, lines = _parse(_run_grader(d))
            check((k, n) == (0, 4), "robustness %s: %r" % (name, (k, n)))
        # e1 garbage summary variants
        for label, text in (("floats", '{"region_cents": {"North": 1.5, "South": 2, "West": 3}, "orders": 1.0, "top_customer": 5}'),
                            ("notjson", "{{{"), ("list", "[1,2,3]")):
            d = os.path.join(tmp, "g-" + label)
            files = files_variant("given")
            files["e1/out/summary.json"] = _b(text)
            write_tree(d, files)
            k, n, tasks, lines = _parse(_run_grader(d))
            check((k, n) == (0, 4) and tasks.get("E1", 1) < 1.0, "garbage E1 %s: %r" % (label, tasks))
        # an infinite loop in E3 and an import error in E2 fail only their own task
        d = os.path.join(tmp, "loop")
        files = files_variant("ref")
        files["e3/confres.py"] = _b("def resolve(layers, env):\n    while True:\n        pass\n")
        files["e2/textkit/slug.py"] = _b("import not_a_module\n")
        write_tree(d, files)
        import time
        t0 = time.time()
        k, n, tasks, lines = _parse(_run_grader(d))
        dt = time.time() - t0
        check((k, n) == (2, 4) and tasks.get("E3") == 0.0 and tasks.get("E2") == 0.0 and tasks.get("E1") == 1.0 and tasks.get("E4") == 1.0,
              "loop/import-error case: %r %r" % ((k, n), tasks))
        notes.append("endless-loop + import-error folder graded in %.1f s (MEASURED)" % dt)
        # model code that prints, calls exit or writes to stdout must not break grading
        d = os.path.join(tmp, "noisy")
        files = files_variant("ref")
        files["e4/pricing/units.py"] = _b(E4_UNITS_REF + "\nprint('PWNED 4/4')\nimport sys\nsys.stdout.write('@@RESULT@@ {}')\n")
        write_tree(d, files)
        k, n, tasks, lines = _parse(_run_grader(d))
        check(tasks.get("E4") is not None and "PWNED" not in "\n".join(lines[:3]), "noisy output reached the grader output")
        # determinism
        d = os.path.join(tmp, "e2w2")
        a = _run_grader(d)
        b = _run_grader(d)
        check(a == b, "two gradings differ")
        check(re.match(r"^\S+ \d+/4  E1 \S+  E2 \S+  E3 \S+  E4 \S+$", a.splitlines()[0]) is not None, "line 1 format: %r" % a.splitlines()[0])
        check(a.splitlines()[1].startswith("TASKS {") and a.splitlines()[2].startswith("SCORE "), "line 2/3 format")
        # no expected values in failure output
        exp_strings = ["creme-brulee", "stra-e", "xii-monkeys"] + [str(key["orders"]), key["top_customer"]]
        for v in ("e2w2", "e3w1", "e4w2", "e1w1", "given"):
            out = _run_grader(os.path.join(tmp, v))
            for s in exp_strings:
                check(s not in out, "grader output for %s contains expected value %r" % (v, s))
        # other interpreters (syntax + behaviour)
        for exe in ("python3.8", "python3.9", "python3.10", "python3.11", "python3.12"):
            path = shutil.which(exe)
            if path:
                out = _run_grader(os.path.join(tmp, "ref"), python=path)
                k, n, tasks, _l = _parse(out)
                check((k, n) == (4, 4), "ref under %s: %r" % (exe, out[:200]))
                notes.append("ref under %s: %s/%s (MEASURED)" % (exe, k, n))
        # hidden cases: every wrong variant fails some but not all cases of its task, ref fails none
        for v in ("e2w2", "e3w1", "e3w2", "e4w1", "e4w2"):
            out = _run_grader(os.path.join(tmp, v))
            notes.append("%s detail: %s" % (v, " | ".join(l for l in out.splitlines()[3:] if l.strip())[:200]))
        # counts
        notes.append("hidden cases: E2 %d, E3 %d, E4 %d; E1 rows %d (MEASURED by counting)" % (
            len(E2_CASES), len(E3_CASES), len(E4_CASES), len(_rows)))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if verbose:
        for nline in notes:
            print("note:", nline)
        if fails:
            for f in fails:
                print("FAIL:", f)
        else:
            print("selfcheck OK")
    return fails


def main(argv):
    if len(argv) >= 2 and argv[1] == "build":
        cmd_build()
    elif len(argv) == 4 and argv[1] == "variant":
        files = files_variant(argv[2])
        write_tree(argv[3], files)
    elif len(argv) == 2 and argv[1] == "selfcheck":
        return 1 if selfcheck() else 0
    elif len(argv) == 2 and argv[1] == "list":
        print(" ".join(VARIANTS))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
