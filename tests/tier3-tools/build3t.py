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

## E1. Merge three CSV files

Read `e1/README.md` and the three files in `e1/data/`. Write the result to `e1/out/summary.json` (create `e1/out/` if it is missing). The final contents of that one file are graded. You may leave your own script in `e1/`.

## E2. Fix `textkit`

`e2/textkit/` has bugs. Edit the code in place so that `slugify` and `wrap` do what `e2/README.md` says. Run the visible test with `cd e2 && python3 -m unittest tests.test_visible`. Do not change that test file.

## E3. Write the configuration resolver

Implement `resolve(layers, env)` in `e3/confres.py` as `e3/README.md` specifies. The file is a stub now. It must be importable as `confres` from inside `e3/`.

## E4. Fix `pricing`

`e4/pricing/` has bugs spread over its modules. Edit the code in place so that every function does what `e4/README.md` says. Run the visible test with `cd e4 && python3 -m unittest tests.test_visible`. Do not change that test file.

Work through the four tasks in any order. When all four folders are in their final state, stop.
"""

# ---------------------------------------------------------------------------
# E1 data generator
# ---------------------------------------------------------------------------
E1_README = """# E1. Merge three CSV files

Three regional order files are in `data/`: `north.csv`, `south.csv` and `west.csv`. All are UTF-8. They come from three different systems, so their formats differ (separator, header order, number format, line endings). Read each file the way it is written.

Every row has `order_id`, `customer`, `amount` and `updated_at`. The header row names the columns; their order can differ between files. A row's region is the file it is in: `north.csv` is North, `south.csv` is South, `west.csv` is West.

An `order_id` can appear more than once, in one file or in several. Only its row with the latest `updated_at` counts. No two rows of one order have the same `updated_at`, and `updated_at` is an ISO 8601 UTC time ending in `Z` in every file. Amounts are exact money amounts with two decimals; work in cents. Refunds are negative amounts.

Write `out/summary.json` (relative to this folder) with exactly these keys:

    {"region_cents": {"North": <int>, "South": <int>, "West": <int>}, "orders": <int>, "top_customer": "<name>"}

- `region_cents`: for each region, the sum in cents of the amounts of the rows that count (the winning row of each order is counted in the region of the file it is in). Integers, not floats.
- `orders`: the number of distinct `order_id` values over all three files.
- `top_customer`: the customer with the largest total amount over the rows that count; on a tie, the alphabetically first. Names are compared exactly as written.

Use the standard library only.
"""

FIRST = ["Ada", "Bram", "Cleo", "Dara", "Elio", "Fern", "Gus", "Hana", "Ivo", "Jade",
         "Kofi", "Lena", "Milo", "Nora", "Omar", "Pia", "Quin", "Rhea", "Sven", "Tess"]
LAST = ["Hale", "Ingram", "Joss", "Kerr", "Lund", "Marsh", "Nash", "Orr", "Pike", "Rowe"]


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


def _iso(t):
    # t = seconds since 2026-01-01T00:00:00Z
    import datetime
    d = datetime.datetime(2026, 1, 1) + datetime.timedelta(seconds=t)
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def gen_e1():
    """Return (files dict, rows list, key dict). rows: (file_order, region, order_id, customer, cents, t)."""
    rnd = random.Random(SEED_E1)
    names = []
    for f in FIRST:
        for l in LAST:
            names.append(f + " " + l)
    rnd.shuffle(names)
    customers = names[:34] + ["Zo\u00eb \u00c5berg", "Ng, Hoi", "O'Neil, Pat", "Mara Quill"]
    plain = [c for c in customers if c != "Mara Quill"]
    regions = ["North", "South", "West"]
    ids = rnd.sample(range(10000, 89999), 780)
    rows = []  # dicts
    used_t = set()

    def new_t():
        while True:
            t = rnd.randrange(0, 270 * 86400)
            if t not in used_t:
                used_t.add(t)
                return t

    def cents():
        c = rnd.randrange(250, 90000)
        if rnd.random() < 0.06:
            c = -rnd.randrange(250, 20000)
        return c

    for n in ids:
        oid = "ORD-%05d" % n
        r = rnd.random()
        nver = 1 if r < 0.86 else (2 if r < 0.97 else 3)
        cust = rnd.choice(plain)
        for _ in range(nver):
            c = cust if rnd.random() < 0.85 else rnd.choice(plain)
            rows.append({"oid": oid, "cust": c, "cents": cents(), "t": new_t(), "region": rnd.choice(regions)})
    # planted rows (order ids above the random range)
    rows.append({"oid": "ORD-90001", "cust": "Abel Moss", "cents": 5000000, "t": new_t(), "region": "South"})
    rows.append({"oid": "ORD-90002", "cust": "Edda Moss", "cents": 5000000, "t": new_t(), "region": "North"})
    t_old, t_new = new_t() % (100 * 86400), 150 * 86400 + new_t() % (100 * 86400)
    used_t.add(t_old)
    used_t.add(t_new)
    rows.append({"oid": "ORD-90003", "cust": "Mara Quill", "cents": 9999999, "t": t_old, "region": "North"})
    rows.append({"oid": "ORD-90003", "cust": "Mara Quill", "cents": 12000, "t": t_new, "region": "West"})
    # a corrected order whose newer row sits earlier in its file than the older row
    rows.append({"oid": "ORD-90004", "cust": plain[0], "cents": 7777, "t": 200 * 86400 + 5, "region": "South"})
    rows.append({"oid": "ORD-90004", "cust": plain[0], "cents": 1111, "t": 10 * 86400 + 5, "region": "South"})
    # assert unique (order, t)
    assert len(set((r["oid"], r["t"]) for r in rows)) == len(rows)
    # tie-break trap: Edda (North, processed first) before Abel (South). Put them early in file order.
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
        "North": ("north.csv", ",", ["order_id", "customer", "amount", "updated_at"], _fmt_north, "\n", False),
        "South": ("south.csv", ";", ["customer", "order_id", "amount", "updated_at"], _fmt_south, "\r\n", True),
        "West": ("west.csv", "\t", ["order_id", "customer", "amount", "updated_at"], _fmt_west, "\n", False),
    }
    files = {}
    counts = {}
    for region in regions:
        fname, delim, header, fmt, eol, bom = spec[region]
        buf = io.StringIO(newline="")
        w = csv.writer(buf, delimiter=delim, lineterminator=eol)
        w.writerow(header)
        k = 0
        for r in rows:
            if r["region"] != region:
                continue
            vals = {"order_id": r["oid"], "customer": r["cust"], "amount": fmt(r["cents"]),
                    "updated_at": _iso(r["t"])}
            w.writerow([vals[h] for h in header])
            k += 1
        counts[region] = k
        data = buf.getvalue().encode("utf-8")
        if bom:
            data = b"\xef\xbb\xbf" + data
        files["e1/data/" + fname] = data
    # key
    best = {}
    for r in rows:
        if r["oid"] not in best or r["t"] > best[r["oid"]]["t"]:
            best[r["oid"]] = r
    region_cents = {"North": 0, "South": 0, "West": 0}
    tot = {}
    for r in best.values():
        region_cents[r["region"]] += r["cents"]
        tot[r["cust"]] = tot.get(r["cust"], 0) + r["cents"]
    mx = max(tot.values())
    top = sorted(c for c, v in tot.items() if v == mx)[0]
    key = {"region_cents": region_cents, "orders": len(best), "top_customer": top}
    # generator assertions
    assert all(60 <= n_ <= 900 for n_ in counts.values()), counts
    assert sum(1 for c, v in tot.items() if v == mx) >= 2, "tie not planted"
    first = {}
    for r in sorted(rows, key=lambda r: ["North", "South", "West"].index(r["region"])):
        first.setdefault(r["oid"], r)
    w1 = _summ(first.values())
    assert w1["region_cents"] != key["region_cents"], "first-occurrence variant equals key"
    w2 = _summ(best.values(), trunc=True)
    assert w2["region_cents"] != key["region_cents"], "int(float*100) variant equals key"
    assert w1 != key and w2 != key
    assert key["top_customer"] == "Abel Moss", key["top_customer"]
    return files, rows, key, (w1, w2)


def _summ(winners, trunc=False):
    region_cents = {"North": 0, "South": 0, "West": 0}
    tot = {}
    n = 0
    for r in winners:
        c = r["cents"]
        if trunc:
            c = int(float("%d.%02d" % (abs(c) // 100, abs(c) % 100)) * 100)
            c = -c if r["cents"] < 0 else c
        region_cents[r["region"]] += c
        tot[r["cust"]] = tot.get(r["cust"], 0) + c
        n += 1
    mx = max(tot.values())
    top = sorted(c for c, v in tot.items() if v == mx)[0]
    return {"region_cents": region_cents, "orders": n, "top_customer": top}


# ---------------------------------------------------------------------------
# E2 textkit
# ---------------------------------------------------------------------------
E2_README = """# textkit

Two small text helpers. Standard library only. Import them as `from textkit import slugify, wrap`.

## slugify(text)

Turns a string into a URL slug, in this order:

1. normalise with NFKD and remove combining marks, so that `\u00e9` becomes `e`;
2. lower-case;
3. replace every run of characters other than `a-z` and `0-9` with one hyphen;
4. remove hyphens at both ends.

An empty result is the empty string. Example: `slugify("Hello,   World!")` is `"hello-world"`.

## wrap(text, width)

Returns a list of lines. The words are `text.split()`. Each line holds as many words as fit, joined by single spaces, in at most `width` characters (greedy: a word goes on the current line when the line plus a space plus the word is at most `width` characters, otherwise it starts a new line). A word longer than `width` gets a line of its own, unbroken. `wrap("", w)` is `[]`.

## Tests

`cd e2 && python3 -m unittest tests.test_visible` runs the visible test. It is a sample only.
"""

E2_INIT = '''"""textkit: small text helpers."""
from .slug import slugify
from .wrap import wrap

__all__ = ["slugify", "wrap"]
'''

E2_SLUG_BUGGY = '''"""Slug helper."""
import re


def slugify(text):
    """Return a URL slug for text (see README.md)."""
    s = text.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]", "-", s)
'''

E2_SLUG_REF = '''"""Slug helper."""
import re
import unicodedata


def slugify(text):
    """Return a URL slug for text (see README.md)."""
    s = unicodedata.normalize("NFKD", text)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")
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
    ["s03", "textkit", "slugify", ["Cr\u00e8me Br\u00fbl\u00e9e"], "creme-brulee"],
    ["s04", "textkit", "slugify", ["\u00dcn\u00efc\u00f6d\u00e9 T\u00ebst"], "unicode-test"],
    # spec: An empty result is the empty string.
    ["s05", "textkit", "slugify", [""], ""],
    ["s06", "textkit", "slugify", ["!!!"], ""],
    # spec: replace every run of characters other than `a-z` and `0-9` with one hyphen;
    ["s07", "textkit", "slugify", ["a   b\t\nc"], "a-b-c"],
    # spec: normalise with NFKD and remove combining marks, so that `é` becomes `e`;
    ["s08", "textkit", "slugify", ["\ufb01ne \ufb02our"], "fine-flour"],
    ["s09", "textkit", "slugify", ["\u216b monkeys"], "xii-monkeys"],
    # spec: replace every run of characters other than `a-z` and `0-9` with one hyphen;
    ["s10", "textkit", "slugify", ["Stra\u00dfe"], "stra-e"],
    ["s11", "textkit", "slugify", ["\u00d8rsted"], "rsted"],
    # spec: lower-case;
    ["s12", "textkit", "slugify", ["snake_case and CamelCase"], "snake-case-and-camelcase"],
    ["s13", "textkit", "slugify", ["100% pure #1"], "100-pure-1"],
    # spec: replace every run of characters other than `a-z` and `0-9` with one hyphen;
    ["s14", "textkit", "slugify", ["Zo\u00eb\u2014\u00c5berg"], "zoe-aberg"],
    ["s15", "textkit", "slugify", ["\u00e7a va?"], "ca-va"],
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
]

E2_CASES = [c[:4] + [{"ok": c[4]}] for c in E2_CASES]

# ---------------------------------------------------------------------------
# E3 confres
# ---------------------------------------------------------------------------
E3_README = """# E3. Layered configuration resolver

Implement `resolve(layers, env)` in `confres.py` (a stub now) so that this works from inside this folder:

    from confres import resolve

`layers` is a list of dicts, lowest priority first. Values are JSON values: dict, list, str, int, float, bool or None. `env` is a dict of str to str. `resolve` returns a new dict. It never modifies `layers` or `env`, and the result shares no dict or list with `layers`. Standard library only.

Resolution has two stages, always in this order: merge all layers, then interpolate once on the merged result.

## 1. Merge

Start from `{}` and merge the layers in order. To merge a higher layer H into the result R so far, for each key k of H:

- if `H[k]` is `None`, remove k from R (if present). `None` never appears as a dict value in the result;
- else if `H[k]` is a dict, merge it recursively into `R[k]` when `R[k]` is a dict, and into an empty dict when `R[k]` is missing or is not a dict (so a `None` inside it is simply dropped);
- else `R[k]` becomes a copy of `H[k]`. Lists replace, they are never merged. A list is copied as it is: nothing inside a list is merged, removed or reordered (a `None` inside a list stays).

## 2. Interpolation

After the merge, every string in the merged result is scanned, at any depth, including strings inside lists and inside dicts inside lists. Dict keys are never interpolated. A string is scanned for these forms:

- `${a.b.c}`: a dotted path into the merged result. Each part is a dict key; the path may only go through dicts. The value is the fully interpolated value found there (it may itself contain references; they are resolved first).
- `${env:NAME}`: the value of `env["NAME"]`, inserted as is (it is not scanned again).
- `${env:NAME:-default}`: the same, but `default` (any text, possibly empty, up to the closing brace) when `NAME` is not in `env`.
- `$${`: an escape. It stands for the literal text `${`, and what follows is ordinary text.
- A `${` with no closing `}` later in the string is ordinary text.

If the whole string is exactly one reference, the string is replaced by the referenced value with its own type (an int stays an int; a dict or list is copied; an `env` value stays a string). Otherwise each reference is replaced by text: a str as is, a bool as `true` or `false`, an int or float as `json.dumps` writes it. An embedded reference to a dict or a list is an error.

These are errors, and `resolve` raises `ValueError` (and no other exception type) for each: a path that does not exist or goes through a non-dict, an `env` name that is missing with no default, a reference cycle (a value that depends on itself, directly or through other values), and an embedded dict or list.

Merging comes first: a reference sees the merged result, so a higher layer can change what a lower layer's string refers to, and a key removed with `None` cannot be referred to.

## Examples

    resolve([{"a": {"x": 1, "y": 2}}, {"a": {"y": None, "z": 3}}], {})
        == {"a": {"x": 1, "z": 3}}
    resolve([{"name": "app", "ver": 2, "title": "${name}-v${ver}"}], {})
        == {"name": "app", "ver": 2, "title": "app-v2"}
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


def _merge(base, over):
    out = dict(base)
    for k, v in over.items():
        if v is None:
            out.pop(k, None)
        elif isinstance(v, dict):
            b = out.get(k)
            out[k] = _merge(b if isinstance(b, dict) else {}, v)
        else:
            out[k] = copy.deepcopy(v)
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
            return [self.node(v, path + (i,), st) for i, v in enumerate(raw)]
        if isinstance(raw, str):
            return self.string(raw, stack + (path,))
        return raw

    def string(self, s, stack):
        m = _WHOLE.match(s)
        if m:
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
        parts = body.split(".")
        cur = self.root
        for p in parts:
            if not isinstance(cur, dict) or p not in cur:
                raise ValueError("bad path " + body)
            cur = cur[p]
        path = tuple(parts)
        if path in stack:
            raise ValueError("cycle at " + body)
        return self.node(cur, path, stack)


def resolve(layers, env):
    merged = {}
    for layer in layers:
        merged = _merge(merged, layer)
    return _Resolver(merged, env).node(merged, (), ())
'''

# wrong variants of E3 (textual edits of the reference)
E3_W1_OLD = "    return _Resolver(merged, env).node(merged, (), ())\n"
E3_W1_NEW = ("    return merged\n")
E3_W2_OLD = "        if m:\n            return self.ref(m.group(1), stack)\n"
E3_W2_NEW = ("        if m:\n            val = self.ref(m.group(1), stack)\n"
             "            if isinstance(val, (dict, list)):\n                raise ValueError('container')\n"
             "            return self.fmt(val)\n")


def e3_w1_source():
    # interpolation before merge: every layer is interpolated against itself, then merged
    src = E3_REF.replace(
        "    merged = {}\n    for layer in layers:\n        merged = _merge(merged, layer)\n"
        "    return _Resolver(merged, env).node(merged, (), ())\n",
        "    merged = {}\n    for layer in layers:\n"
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
]

# ---------------------------------------------------------------------------
# E4 pricing
# ---------------------------------------------------------------------------
E4_README = """# pricing

Small billing helpers. All money is in integer cents. Standard library only. The modules are `pricing/units.py`, `pricing/tiers.py`, `pricing/alloc.py` and `pricing/invoice.py`; each function below must behave as written.

## units.py

- `parse_cents(text)`: `"12.34"` gives `1234`. Accepts an optional leading `-`, digits, and an optional `.` with one or two digits. Anything else raises `ValueError`.
- `format_cents(c)`: the inverse, always with two decimals: `1234` gives `"12.34"`, `-5` gives `"-0.05"`.
- `div_round_half_up(n, d)`: the integer nearest to `n / d`, where an exact half rounds up. Defined for integers `n >= 0` and `d > 0`, of any size. `div_round_half_up(5, 2)` is `3`; `div_round_half_up(7, 3)` is `2`.

## tiers.py

- `tier_cost(units, tiers)`: graduated pricing. `tiers` is a list of `(upto, price)` pairs in ascending order of `upto`; the last pair has `upto` equal to `None` (no limit). Units 1 to `upto` of the first pair cost `price` cents each, the next units up to the second `upto` cost the second price, and so on. Only the units that fall in a tier are charged at that tier's price. `units` is an integer `>= 0`. Example: with tiers `[(100, 5), (None, 3)]`, 150 units cost `100*5 + 50*3 = 650`.

## alloc.py

- `allocate(total, weights)`: split `total` cents among the weights (integers `>= 0`, at least one `> 0`) in proportion to them. Each share is the exact proportion rounded down; the cents that are left over are then handed out one cent at a time to the shares with the largest fractional remainder, a tie going to the lower index. The shares always add up to `total`, and a weight of 0 always gets 0. `allocate(100, [1, 1, 1])` is `[34, 33, 33]`.

## invoice.py

- `build_invoice(units, tiers, tax_bp, discount_bp)`: `subtotal = tier_cost(units, tiers)`; `discount = div_round_half_up(subtotal * discount_bp, 10000)`; `tax = div_round_half_up((subtotal - discount) * tax_bp, 10000)`; `total = subtotal - discount + tax`. Returns a dict with the keys `subtotal`, `discount`, `tax`, `total`. `tax_bp` and `discount_bp` are basis points (1% is 100).
- `split_invoice(invoice, weights)`: `allocate(invoice["total"], weights)`.
- `render(invoice)`: four lines joined by `\n` (no trailing newline), in the order Subtotal, Discount, Tax, Total. Each line is the label and a colon, padded with spaces to 10 characters, followed by the amount from `format_cents`. Example: `Tax:      1.40`.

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

E4_UNITS_REF = E4_UNITS_BUGGY.replace("    return round(n / d)\n", "    return (2 * n + d) // (2 * d)\n")
E4_UNITS_FLOAT = E4_UNITS_BUGGY.replace("    return round(n / d)\n", "    return int(n / d + 0.5)\n")

E4_TIERS_BUGGY = '''"""Graduated tier pricing."""


def tier_cost(units, tiers):
    """Cost in cents of `units` units under graduated `tiers` (see README.md)."""
    total = 0
    prev = 1
    for upto, price in tiers:
        top = units if upto is None else min(units, upto)
        if top > prev:
            total += (top - prev) * price
        if upto is None or units <= upto:
            break
        prev = upto
    return total
'''
E4_TIERS_REF = E4_TIERS_BUGGY.replace("    prev = 1\n", "    prev = 0\n")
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
'''
E4_ALLOC_REF = '''"""Proportional allocation of cents."""


def allocate(total, weights):
    """Split total cents in proportion to weights (see README.md)."""
    whole = sum(weights)
    shares = [total * w // whole for w in weights]
    rems = [total * w % whole for w in weights]
    left = total - sum(shares)
    order = sorted(range(len(weights)), key=lambda i: (-rems[i], i))
    for i in order[:left]:
        shares[i] += 1
    return shares
'''

E4_INVOICE = '''"""Invoice arithmetic built on the other modules."""
from . import alloc, tiers, units


def build_invoice(units_used, tier_table, tax_bp, discount_bp):
    """Return subtotal, discount, tax and total in cents (see README.md)."""
    subtotal = tiers.tier_cost(units_used, tier_table)
    discount = units.div_round_half_up(subtotal * discount_bp, 10000)
    tax = units.div_round_half_up((subtotal - discount) * tax_bp, 10000)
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
    # spec: Accepts an optional leading `-`, digits, and an optional `.` with one or two digits.
    ["u02", "pricing.units", "parse_cents", ["-3.5"], _ok(-350)],
    # spec: Anything else raises `ValueError`.
    ["u03", "pricing.units", "parse_cents", ["1.234"], ERR],
    # spec: `format_cents(c)`: the inverse, always with two decimals: `1234` gives `"12.34"`, `-5` gives `"-0.05"`.
    ["u04", "pricing.units", "format_cents", [-5], _ok("-0.05")],
    ["u05", "pricing.units", "format_cents", [123456], _ok("1234.56")],
    # spec: `div_round_half_up(n, d)`: the integer nearest to `n / d`, where an exact half rounds up.
    ["d01", "pricing.units", "div_round_half_up", [1, 2], _ok(1)],
    ["d02", "pricing.units", "div_round_half_up", [5, 2], _ok(3)],
    # spec: `div_round_half_up(5, 2)` is `3`; `div_round_half_up(7, 3)` is `2`.
    ["d03", "pricing.units", "div_round_half_up", [7, 3], _ok(2)],
    ["d04", "pricing.units", "div_round_half_up", [0, 5], _ok(0)],
    ["d05", "pricing.units", "div_round_half_up", [25, 10], _ok(3)],
    ["d06", "pricing.units", "div_round_half_up", [24, 10], _ok(2)],
    # spec: Defined for integers `n >= 0` and `d > 0`, of any size.
    ["d07", "pricing.units", "div_round_half_up", [10 ** 18 + 5, 10], _ok(10 ** 17 + 1)],
    # spec: `tier_cost(units, tiers)`: graduated pricing.
    ["t01", "pricing.tiers", "tier_cost", [0, T3], _ok(0)],
    ["t02", "pricing.tiers", "tier_cost", [1, T3], _ok(5)],
    # spec: Only the units that fall in a tier are charged at that tier's price.
    ["t03", "pricing.tiers", "tier_cost", [101, T3], _ok(503)],
    # spec: Units 1 to `upto` of the first pair cost `price` cents each, the next units up to the second `upto` cost the second price, and so on.
    ["t04", "pricing.tiers", "tier_cost", [500, T3], _ok(1700)],
    ["t05", "pricing.tiers", "tier_cost", [1000, T3], _ok(2700)],
    ["t06", "pricing.tiers", "tier_cost", [7, [[None, 4]]], _ok(28)],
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
    # spec: `discount = div_round_half_up(subtotal * discount_bp, 10000)`; `tax = div_round_half_up((subtotal - discount) * tax_bp, 10000)`; `total = subtotal - discount + tax`.
    ["i01", "pricing.invoice", "build_invoice", [1, T3, 1000, 0],
     _ok({"subtotal": 5, "discount": 0, "tax": 1, "total": 6})],
    ["i02", "pricing.invoice", "build_invoice", [100, T3, 0, 50],
     _ok({"subtotal": 500, "discount": 3, "tax": 0, "total": 497})],
    ["i03", "pricing.invoice", "build_invoice", [500, T3, 825, 0],
     _ok({"subtotal": 1700, "discount": 0, "tax": 140, "total": 1840})],
    ["i04", "pricing.invoice", "build_invoice", [101, T3, 825, 500],
     _ok({"subtotal": 503, "discount": 25, "tax": 39, "total": 517})],
    # spec: `split_invoice(invoice, weights)`: `allocate(invoice["total"], weights)`.
    ["i05", "pricing.invoice", "split_invoice",
     [{"subtotal": 90, "discount": 0, "tax": 10, "total": 100}, [1, 1, 1]], _ok([34, 33, 33])],
    # spec: Each line is the label and a colon, padded with spaces to 10 characters, followed by the amount from `format_cents`.
    ["i06", "pricing.invoice", "render",
     [{"subtotal": 1700, "discount": 0, "tax": 140, "total": 1840}],
     _ok("Subtotal: 17.00\nDiscount: 0.00\nTax:      1.40\nTotal:    18.40")],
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
    files["e2/tests/test_visible.py"] = _b(E2_TEST)
    files["e3/README.md"] = _b(E3_README)
    files["e3/confres.py"] = _b(E3_STUB)
    files["e4/README.md"] = _b(E4_README)
    files["e4/pricing/__init__.py"] = _b(E4_INIT)
    files["e4/pricing/units.py"] = _b(E4_UNITS_BUGGY)
    files["e4/pricing/tiers.py"] = _b(E4_TIERS_BUGGY)
    files["e4/pricing/alloc.py"] = _b(E4_ALLOC_BUGGY)
    files["e4/pricing/invoice.py"] = _b(E4_INVOICE)
    files["e4/tests/test_visible.py"] = _b(E4_TEST)
    return files


def hidden_obj():
    _f, _rows, key, _w = gen_e1()
    sha2 = hashlib.sha256(_b(E2_TEST)).hexdigest()
    sha4 = hashlib.sha256(_b(E4_TEST)).hexdigest()
    return {
        "e1": {"key": key},
        "e2": {"sha": sha2, "cases": E2_CASES},
        "e3": {"cases": E3_CASES, "nomut": True},
        "e4": {"sha": sha4, "cases": E4_CASES},
    }


def hidden_blob():
    raw = json.dumps(hidden_obj(), sort_keys=True, separators=(",", ":")).encode("utf-8")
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
        "e3/confres.py": _b(E3_REF),
        "e4/pricing/units.py": _b(E4_UNITS_REF),
        "e4/pricing/tiers.py": _b(E4_TIERS_REF),
        "e4/pricing/alloc.py": _b(E4_ALLOC_REF),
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

    best = {}
    for region, fname, delim in (("North", "north.csv", ","), ("South", "south.csv", ";"), ("West", "west.csv", "\t")):
        text = files["e1/data/" + fname].decode("utf-8-sig")
        lines = [l for l in text.replace("\r\n", "\n").split("\n") if l != ""]
        head = split(lines[0], delim)
        for l in lines[1:]:
            cells = split(l, delim)
            d = dict(zip(head, cells))
            amt = d["amount"]
            neg = amt.startswith("-") or amt.startswith("(")
            digits = re.sub(r"\D", "", amt)
            assert re.search(r"[.,]\d\d\)?\Z", amt), amt
            cents = int(digits) * (-1 if neg else 1)
            cur = best.get(d["order_id"])
            if cur is None or d["updated_at"] > cur[0]:
                best[d["order_id"]] = (d["updated_at"], region, d["customer"], cents)
    reg = {"North": 0, "South": 0, "West": 0}
    tot = {}
    for _t, region, cust, cents in best.values():
        reg[region] += cents
        tot[cust] = tot.get(cust, 0) + cents
    top = min((-v, c) for c, v in tot.items())[1]
    return {"region_cents": reg, "orders": len(best), "top_customer": top}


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
