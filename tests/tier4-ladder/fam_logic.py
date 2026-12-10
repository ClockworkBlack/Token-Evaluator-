"""LOGIC: solve a zebra-style grid puzzle (constraint satisfaction with search).

Levels: (n houses, m categories) = (3,3) (4,3) (4,4) (5,4) (5,5) (6,5) (6,6) (7,6), then (7,7) (8,7) (8,8) ...
(n = 3 + level // 2 from level 2 on, m = 3 + (level - 1) // 2). Each category has n values; every value is a distinct
word, so a clue names a value without its category. Nine clue forms, each defined once in the prompt in exact words.
From level 3 at most one `X is in house k` clue, from level 5 none.
Build: random solution; random true clues are added until the solver finds exactly one arrangement; then every clue
that is not needed is removed (one pass in random order; since dropping clues only adds solutions, the result is
minimal: removing any single remaining clue lets a second arrangement in). From level 5 the generator retries (up to
_TRIES times) for a clue set that propagation alone cannot finish; `meta["search_needed"]` records the outcome.
"Propagation" here is: every clue narrows the house sets of its two values to a fixed point, plus naked and hidden
singles inside each category. Search = depth-first guessing on top of that.
In the head: hold n*m house sets, chain relational clues, and guess-and-refute at least once from level 5 on.
Two-way key: for (n!)^m <= 2,000,000 (levels 1-3) a brute-force enumeration over all arrangements that evaluates every
clue parsed back from the prompt TEXT; beyond that, a second solver run on the clues parsed from the text. It shares no
code with the generator's solver: its constraint tables are built from the TEXT meanings (`_text_truth`), it keeps every
clue arc consistent, tests every (value, house) pair by propagation (a pair that fails is struck out), and branches on
house cells, not on values. Both must find exactly one arrangement, equal to the key. Selfcheck also re-verifies that
the clue set is minimal and that the level's clue-form limits hold, and that generate() is deterministic: every
instance is generated twice, by two fresh Python processes that run side by side, one taking the instances in order and
the other in the opposite order (a single instance it generates twice); the copies must be identical, and the first
copy of each instance is checked while the others are still being made.
"""
import ast
import json
import os
import queue
import re
import subprocess
import sys
import threading

from rng import R, EPOCH

NAME = "logic"
TITLE = "Solve the logic grid"
SKILL = "constraint satisfaction with search"
ANSWER_KIND = "line"

_TABLE = {1: (3, 3), 2: (4, 3), 3: (4, 4), 4: (5, 4), 5: (5, 5), 6: (6, 5), 7: (6, 6), 8: (7, 6)}
_TRIES = 12          # attempts at a puzzle that needs search (level >= 5)
_BRUTE_MAX = 2000000

_CATS = [
    ("colour", ["red", "green", "blue", "yellow", "white", "black", "orange", "purple", "pink", "grey", "brown", "teal"]),
    ("pet", ["cat", "dog", "horse", "fish", "parrot", "snake", "rabbit", "turtle", "hamster", "ferret", "lizard", "goat"]),
    ("drink", ["tea", "coffee", "milk", "water", "juice", "cocoa", "soda", "cider", "lemonade", "kefir", "broth", "smoothie"]),
    ("sport", ["tennis", "golf", "rugby", "hockey", "cricket", "rowing", "judo", "fencing", "archery", "cycling", "skiing", "polo"]),
    ("fruit", ["apple", "banana", "cherry", "mango", "pear", "plum", "kiwi", "lime", "grape", "peach", "melon", "fig"]),
    ("job", ["baker", "nurse", "pilot", "farmer", "tailor", "judge", "miner", "sailor", "potter", "plumber", "dentist", "chemist"]),
    ("instrument", ["violin", "piano", "flute", "drum", "harp", "cello", "guitar", "trumpet", "banjo", "oboe", "tuba", "organ"]),
    ("name", ["Ada", "Boris", "Clara", "Dmitri", "Elena", "Felix", "Greta", "Hugo", "Ines", "Jonas", "Kira", "Lars"]),
    ("flower", ["rose", "tulip", "lily", "daisy", "orchid", "iris", "lotus", "poppy", "aster", "peony", "dahlia", "crocus"]),
    ("hobby", ["chess", "poetry", "painting", "knitting", "gardening", "origami", "juggling", "karaoke", "sudoku",
               "birding", "quilting", "sketching"]),
    ("vehicle", ["bicycle", "scooter", "tram", "van", "truck", "canoe", "kayak", "sled", "tractor", "moped", "yacht", "glider"]),
    ("food", ["bread", "cheese", "soup", "rice", "pasta", "salad", "pie", "cake", "noodles", "waffle", "taco", "curry"]),
]

# clue kind -> (template, weight); templates use {a}, {b}, {k}; the definitions are printed once in the prompt
_FORMS = [
    ("same", "{a} and {b} are in the same house", 3),
    ("diff", "{a} and {b} are in different houses", 1),
    ("at", "{a} is in house {k}", 1),
    ("notat", "{a} is not in house {k}", 1),
    ("left", "{a} is somewhere to the left of {b}", 2),
    ("dleft", "{a} is directly left of {b}", 2),
    ("next", "{a} is next to {b}", 2),
    ("notnext", "{a} is not next to {b}", 1),
    ("one", "there is exactly one house between {a} and {b}", 2),
]
_DEFS = [
    ("X and Y are in the same house", "X and Y belong to the same house."),
    ("X and Y are in different houses", "X and Y belong to two different houses."),
    ("X is in house k", "X belongs to house number k."),
    ("X is not in house k", "X belongs to some house other than house number k."),
    ("X is somewhere to the left of Y", "the house number of X is smaller than the house number of Y "
                                        "(any amount smaller, at least 1)."),
    ("X is directly left of Y", "the house number of X plus 1 equals the house number of Y."),
    ("X is next to Y", "the house numbers of X and Y differ by exactly 1 (either may be on the left)."),
    ("X is not next to Y", "the house numbers of X and Y do not differ by exactly 1 (they may be equal or further "
                           "apart)."),
    ("there is exactly one house between X and Y", "the house numbers of X and Y differ by exactly 2 (either may be on "
                                                   "the left)."),
]


def knobs(level):
    level = max(1, int(level))
    n, m = _TABLE.get(level, (3 + level // 2, 3 + (level - 1) // 2))
    return {"houses": n, "categories": m, "max_at_clues": None if level <= 2 else (1 if level <= 4 else 0),
            "prefer_search": level >= 5}


# ---------------------------------------------------------------- truth of a clue on an arrangement
def _holds(c, pos):
    """pos[v] = house (0-based) of value index v."""
    t = c[0]
    if t == "at":
        return pos[c[1]] == c[2]
    if t == "notat":
        return pos[c[1]] != c[2]
    a, b = pos[c[1]], pos[c[2]]
    if t == "same":
        return a == b
    if t == "diff":
        return a != b
    if t == "left":
        return a < b
    if t == "dleft":
        return a + 1 == b
    if t == "next":
        return abs(a - b) == 1
    if t == "notnext":
        return abs(a - b) != 1
    return abs(a - b) == 2  # one


# ---------------------------------------------------------------- solver: bitmask domains, propagation, DFS
def _lo(d):
    return (d & -d).bit_length() - 1


def _single(d):
    return d & (d - 1) == 0


def _propagate(doms, clues, n, m):
    """Narrow doms (list of house bitmasks, one per value) in place to a fixed point. False on contradiction."""
    full = (1 << n) - 1
    changed = True
    while changed:
        changed = False
        for c in clues:
            t = c[0]
            if t == "at" or t == "notat":
                a = c[1]
                na = doms[a] & ((1 << c[2]) if t == "at" else full & ~(1 << c[2]))
                if na != doms[a]:
                    if not na:
                        return False
                    doms[a], changed = na, True
                continue
            a, b = c[1], c[2]
            da, db = doms[a], doms[b]
            if t == "same":
                na = nb = da & db
            elif t == "diff":
                na = da & ~db if _single(db) else da
                nb = db & ~da if _single(da) else db
            elif t == "left":
                na = da & ((1 << (db.bit_length() - 1)) - 1)
                nb = db & ~((1 << (_lo(da) + 1)) - 1)
            elif t == "dleft":
                nb = db & (da << 1) & full
                na = da & (nb >> 1)
            elif t == "next":
                nb = db & ((da << 1) | (da >> 1)) & full
                na = da & ((nb << 1) | (nb >> 1))
            elif t == "one":
                nb = db & ((da << 2) | (da >> 2)) & full
                na = da & ((nb << 2) | (nb >> 2))
            else:  # notnext
                na = da & ~((db << 1) | (db >> 1)) if _single(db) else da
                nb = db & ~((da << 1) | (da >> 1)) if _single(da) else db
            if not na or not nb:
                return False
            if na != da or nb != db:
                doms[a], doms[b], changed = na, nb, True
        for cat in range(m):
            base = cat * n
            for i in range(base, base + n):
                d = doms[i]
                if _single(d):
                    for j in range(base, base + n):
                        if j != i and doms[j] & d:
                            nd = doms[j] & ~d
                            if not nd:
                                return False
                            doms[j], changed = nd, True
            for h in range(n):
                bit = 1 << h
                who = [i for i in range(base, base + n) if doms[i] & bit]
                if not who:
                    return False
                if len(who) == 1 and doms[who[0]] != bit:
                    doms[who[0]], changed = bit, True
    return True


def _solve(clues, n, m, limit=2, order="value"):
    """Count arrangements (stops at limit). Returns (count, first solution as a pos list or None).
    order="value": branch on the value with the fewest possible houses. order="cell": branch on the (category, house)
    cell with the fewest candidate values, scanning categories from the last; a different search for the two-way check."""
    nv = n * m
    found = []

    def rec(doms):
        if not _propagate(doms, clues, n, m):
            return
        if order == "value":
            best, bs = -1, n + 1
            for i in range(nv):
                k = bin(doms[i]).count("1")
                if 1 < k < bs:
                    best, bs = i, k
            if best < 0:
                found.append([_lo(d) for d in doms])
                return
            d = doms[best]
            while d and len(found) < limit:
                bit = d & -d
                d ^= bit
                nd = list(doms)
                nd[best] = bit
                rec(nd)
        else:
            best, bs = None, n + 1
            for cat in range(m - 1, -1, -1):
                for h in range(n - 1, -1, -1):
                    cand = [i for i in range(cat * n, cat * n + n) if doms[i] >> h & 1]
                    if 1 < len(cand) < bs and not all(_single(doms[i]) for i in cand):
                        best, bs = (h, cand), len(cand)
            if best is None:
                if all(_single(d) for d in doms):
                    found.append([_lo(d) for d in doms])
                return
            h, cand = best
            for i in reversed(cand):
                if len(found) >= limit:
                    break
                nd = list(doms)
                nd[i] = 1 << h
                rec(nd)

    rec([(1 << n) - 1] * nv)
    return len(found), (found[0] if found else None)


def _needs_search(clues, n, m):
    doms = [(1 << n) - 1] * (n * m)
    return not (_propagate(doms, clues, n, m) and all(_single(d) for d in doms))


# ---------------------------------------------------------------- generator
def _rand_clue(r, pos, n, m, allow_at):
    nv = n * m
    forms = [f for f in _FORMS if allow_at or f[0] != "at"]
    tot = sum(w for _k, _t, w in forms)
    x = r.below(tot)
    for kind, _t, w in forms:
        if x < w:
            break
        x -= w
    a = r.below(nv)
    if kind == "at":
        return ("at", a, pos[a])
    if kind == "notat":
        return ("notat", a, r.choice([h for h in range(n) if h != pos[a]]))
    others = [b for b in range(nv) if b // n != a // n]
    if kind == "same":
        cand = [b for b in others if pos[b] == pos[a]]
    elif kind == "diff":
        cand = [b for b in others if pos[b] != pos[a]]
    else:
        pool = [b for b in range(nv) if b != a]
        cand = [b for b in pool if _holds((kind, a, b), pos)]
    if not cand:
        return None
    b = r.choice(cand)
    if kind in ("same", "diff", "next", "notnext", "one") and r.chance(1, 2):
        a, b = b, a
    return (kind, a, b)


def _canon(c):
    if c[0] in ("same", "diff", "next", "notnext", "one") and c[1] > c[2]:
        return (c[0], c[2], c[1])
    return c


def _build(r, level):
    kn = knobs(level)
    n, m = kn["houses"], kn["categories"]
    cats = r.child("cats").sample(list(range(len(_CATS))), m)
    names = [_CATS[c][0] for c in cats]
    vals = [r.child("vals", i).sample(_CATS[c][1], n) for i, c in enumerate(cats)]
    # value index v = cat * n + j; j-th value of the category lives in house perm[cat][j]
    pos = []
    for cat in range(m):
        perm = r.child("perm", cat).shuffle(list(range(n)))
        pos.extend(perm)
    rc = r.child("clues")
    clues, seen, n_at = [], set(), 0
    max_at = kn["max_at_clues"]
    guard = 0
    while True:
        guard += 1
        if guard > 20000:
            raise RuntimeError("logic: clue pool exhausted")
        c = _rand_clue(rc, pos, n, m, max_at is None or n_at < max_at)
        if c is None or _canon(c) in seen:
            continue
        seen.add(_canon(c))
        clues.append(c)
        n_at += c[0] == "at"
        if len(clues) < n:
            continue
        cnt, _sol = _solve(clues, n, m)
        if cnt == 1:
            break
    order = r.child("prune").shuffle(list(range(len(clues))))
    keep = [True] * len(clues)
    for i in order:
        keep[i] = False
        trial = [c for j, c in enumerate(clues) if keep[j]]
        if _solve(trial, n, m)[0] != 1:
            keep[i] = True
    final = [c for j, c in enumerate(clues) if keep[j]]
    r.child("shuffle").shuffle(final)
    return {"n": n, "m": m, "names": names, "vals": vals, "pos": pos, "clues": final,
            "pool": len(clues), "search": _needs_search(final, n, m)}


def _word(p, v):
    return p["vals"][v // p["n"]][v % p["n"]]


def _clue_text(p, c):
    tmpl = dict((k, t) for k, t, _w in _FORMS)[c[0]]
    if c[0] in ("at", "notat"):
        s = tmpl.format(a=_word(p, c[1]), k=c[2] + 1)
    else:
        s = tmpl.format(a=_word(p, c[1]), b=_word(p, c[2]))
    return s[0].upper() + s[1:] if s.startswith("there") else s


def _houses(p):
    n, m = p["n"], p["m"]
    out = [[None] * m for _ in range(n)]
    for v, h in enumerate(p["pos"]):
        out[h][v // n] = _word(p, v)
    return out


def _render(p):
    n, m = p["n"], p["m"]
    lines = ["There are %d houses in a row, numbered 1 to %d from left to right. There are %d categories with %d values "
             "each. Every house has exactly one value of each category, and every value belongs to exactly one house. "
             "Every value is a different word, so a clue names a value without its category." % (n, n, m, n), "",
             "Categories and their values (each list in alphabetical order, which says nothing about houses):"]
    for i in range(m):
        lines.append("- %s: %s" % (p["names"][i], ", ".join(sorted(p["vals"][i], key=lambda w: w.lower()))))
    lines += ["", "The clues use only these phrases, with exactly these meanings (X and Y stand for values, k for a "
                  "house number):"]
    for phrase, meaning in _DEFS:
        lines.append('- "%s": %s' % (phrase, meaning))
    lines += ["", "Clues (all of them are true, and together they fix exactly one arrangement):"]
    for i, c in enumerate(p["clues"]):
        lines.append("%d. %s." % (i + 1, _clue_text(p, c)))
    lines += ["", "Find the arrangement. Answer with a JSON list of %d lists, one per house from house 1 to house %d; "
                  "each inner list holds that house's %d values in the category order %s." % (
                      n, n, m, ", ".join(p["names"])),
              'Finish with one line in that form; with 2 houses and 3 categories it would look like this, for example: '
              '`ANSWER: [["a", "b", "c"], ["d", "e", "f"]]`']
    return "\n".join(lines) + "\n"


def _wrongs(r, p, sol):
    n, m = p["n"], p["m"]
    a, b = r.sample(list(range(n)), 2)
    cat = r.below(m)
    w1 = [list(h) for h in sol]
    w1[a][cat], w1[b][cat] = w1[b][cat], w1[a][cat]
    h = r.below(n - 1)
    w2 = [list(x) for x in sol]
    w2[h], w2[h + 1] = w2[h + 1], w2[h]
    return [["one category swapped between two houses", json.dumps(w1)],
            ["two neighbouring houses swapped", json.dumps(w2)]]


def _puzzle(level, seed):
    root = R("tier4", EPOCH, NAME, level, seed)
    kn = knobs(level)
    tries = _TRIES if kn["prefer_search"] else 1
    p = None
    for attempt in range(tries):
        p = _build(root.child("try", attempt), level)
        p["attempts"] = attempt + 1
        if p["search"]:
            break
    return p


def generate(level, seed):
    p = _puzzle(level, seed)
    sol = _houses(p)
    prompt = _render(p)
    key = {"houses": sol, "wrong": _wrongs(R("tier4", EPOCH, NAME, level, seed).child("wrong"), p, sol)}
    kinds = {}
    for c in p["clues"]:
        kinds[c[0]] = kinds.get(c[0], 0) + 1
    meta = dict(knobs(level), clues=len(p["clues"]), clues_before_pruning=p["pool"], search_needed=p["search"],
                attempts=p["attempts"], clue_kinds=dict(sorted(kinds.items())), chars=len(prompt))
    return {"prompt": prompt, "key": key, "meta": meta}


# ---------------------------------------------------------------- grading
def _parse_answer(text):
    t = str(text).strip()
    while len(t) >= 2 and t[0] in "`'\"" and t[-1] == t[0]:
        t = t[1:-1].strip()
    for attempt in (t, re.sub(r"([A-Za-z][A-Za-z-]*)", r'"\1"', t)):
        for loader in (json.loads, ast.literal_eval):
            try:
                if len(attempt) > 100000:
                    return None
                return loader(attempt)
            except Exception:
                pass
    return None


def check(key, answer):
    try:
        want = key["houses"]
        n, m = len(want), len(want[0])
        got = _parse_answer(answer)
        if not isinstance(got, list):
            return False, "the answer must be a JSON list of %d lists" % n
        if len(got) != n:
            return False, "expected %d houses, found %d" % (n, len(got))
        allv = set(v.lower() for h in want for v in h)
        bad = 0
        for i, h in enumerate(got):
            if not isinstance(h, (list, tuple)) or len(h) != m or not all(isinstance(v, str) for v in h):
                return False, "house %d is not a list of %d words" % (i + 1, m)
            hv = [v.strip().lower() for v in h]
            for v in hv:
                if v not in allv:
                    return False, "house %d names something that is not a value of the puzzle" % (i + 1)
            if sorted(hv) != sorted(v.lower() for v in want[i]):
                bad += 1
        if bad:
            return False, "%d of the %d houses are wrong" % (bad, n)
        return True, "ok"
    except Exception as e:  # never raise
        return False, "unreadable answer (%s)" % type(e).__name__


def reference(key):
    return json.dumps(key["houses"])


def wrong(key):
    return [(lab, ans) for lab, ans in key["wrong"]]


# ---------------------------------------------------------------- second way: read the puzzle back from its text
_TEXT_FORMS = [
    ("same", r"(\w+) and (\w+) are in the same house"),
    ("diff", r"(\w+) and (\w+) are in different houses"),
    ("notat", r"(\w+) is not in house (\d+)"),
    ("at", r"(\w+) is in house (\d+)"),
    ("left", r"(\w+) is somewhere to the left of (\w+)"),
    ("dleft", r"(\w+) is directly left of (\w+)"),
    ("notnext", r"(\w+) is not next to (\w+)"),
    ("next", r"(\w+) is next to (\w+)"),
    ("one", r"there is exactly one house between (\w+) and (\w+)"),
]


def _read_text(prompt):
    """(n, category value lists, clues as (kind, word, word-or-house-number)) parsed from the rendered prompt only."""
    n = int(re.search(r"There are (\d+) houses in a row", prompt).group(1))
    cats = [[w.strip() for w in mo.group(2).split(",")]
            for mo in re.finditer(r"^- ([a-z]+): (.+)$", prompt, re.M) if not mo.group(1).startswith('"')]
    body = prompt.split("Clues (all of them", 1)[1]
    clues = []
    for mo in re.finditer(r"^\d+\. (.+)\.$", body, re.M):
        s = mo.group(1)
        for kind, rx in _TEXT_FORMS:
            hit = re.match("^" + rx + "$", s, re.I)
            if hit:
                clues.append((kind, hit.group(1).lower(), hit.group(2).lower()))
                break
        else:
            raise ValueError("unparsed clue: %s" % s)
    return n, cats, clues


def _text_truth(kind, x, y):
    """Clue meanings exactly as the prompt defines them; x, y are 1-based house numbers (y may be a house number)."""
    return {"same": x == y, "diff": x != y, "at": x == y, "notat": x != y, "left": x < y, "dleft": x + 1 == y,
            "next": abs(x - y) == 1, "notnext": abs(x - y) != 1, "one": abs(x - y) == 2}[kind]


def _brute(n, cats, clues):
    """All arrangements: one permutation of houses per category; returns the list of solutions as {word: house}."""
    import itertools
    perms = list(itertools.permutations(range(1, n + 1)))
    sols = []

    def rec(ci, where):
        if ci == len(cats):
            sols.append(dict(where))
            return
        for p in perms:
            for w, h in zip(cats[ci], p):
                where[w.lower()] = h
            ok = True
            for kind, a, b in clues:
                if a in where and (b.isdigit() or b in where):
                    if not _text_truth(kind, where[a], int(b) if b.isdigit() else where[b]):
                        ok = False
                        break
            if ok:
                rec(ci + 1, where)
            for w in cats[ci]:
                del where[w.lower()]

    rec(0, {})
    return sols


def _houses_from(n, cats, where):
    return [[w for cat in cats for w in cat if where[w.lower()] == h] for h in range(1, n + 1)]


def _solve_text(n, cats, tclues, limit=2):
    """Second solver for the two-way check (selfcheck only; shares no code with _solve/_propagate). Works on the clues
    as read back from the text: every clue becomes a table of allowed house pairs built from `_text_truth`. Propagation:
    arc consistency on every clue plus naked and hidden singles in each category; then every (value, house) pair left
    is tried by propagation and struck out if it fails, to a fixed point. Search branches on the (category, house) cell
    with the fewest candidate values (categories and houses scanned from the last). Returns up to `limit` solutions,
    each a list of 0-based houses by value index (category order of `cats`, values in listed order)."""
    m = len(cats)
    idx = dict((w.lower(), ci * n + j) for ci, cat in enumerate(cats) for j, w in enumerate(cat))
    nv = n * m
    root = [(1 << n) - 1] * nv
    arcs = []  # (a, b, ok_b_given_a[house of a], ok_a_given_b[house of b])
    for kind, x, y in tclues:
        if y.isdigit():
            root[idx[x]] &= sum(1 << h for h in range(n) if _text_truth(kind, h + 1, int(y)))
        else:
            arcs.append((idx[x], idx[y],
                         [sum(1 << j for j in range(n) if _text_truth(kind, i + 1, j + 1)) for i in range(n)],
                         [sum(1 << i for i in range(n) if _text_truth(kind, i + 1, j + 1)) for j in range(n)]))
    watch = [[] for _ in range(nv)]
    for k, arc in enumerate(arcs):
        watch[arc[0]].append(k)
        watch[arc[1]].append(k)

    def reach(d, table):
        out = 0
        while d:
            bit = d & -d
            out |= table[bit.bit_length() - 1]
            d ^= bit
        return out

    def settle(doms, dirty):
        """Propagate in place from the values in `dirty`; False on a contradiction."""
        while dirty:
            v = dirty.pop()
            for k in watch[v]:
                a, b, ab, ba = arcs[k]
                da, db = doms[a], doms[b]
                nb = db & reach(da, ab)
                na = da & reach(nb, ba)
                if not na or not nb:
                    return False
                if na != da:
                    doms[a] = na
                    dirty.add(a)
                if nb != db:
                    doms[b] = nb
                    dirty.add(b)
            if dirty:
                continue
            for base in range(0, nv, n):
                fixed = 0
                for i in range(base, base + n):
                    d = doms[i]
                    if d & (d - 1) == 0:
                        if fixed & d:
                            return False
                        fixed |= d
                for i in range(base, base + n):
                    d = doms[i]
                    if d & (d - 1) and d & fixed:
                        doms[i] = d & ~fixed
                        if not doms[i]:
                            return False
                        dirty.add(i)
                for h in range(n):
                    bit, who = 1 << h, -1
                    for i in range(base, base + n):
                        if doms[i] & bit:
                            who = i if who == -1 else -2
                            if who == -2:
                                break
                    if who == -1:
                        return False
                    if who >= 0 and doms[who] != bit:
                        doms[who] = bit
                        dirty.add(who)
        return True

    def strike(doms):
        """Try every (value, house) pair; remove the ones propagation refutes. False on a contradiction."""
        changed = True
        while changed:
            changed = False
            for v in range(nv):
                d = keep = doms[v]
                if d & (d - 1) == 0:
                    continue
                while d:
                    bit = d & -d
                    d ^= bit
                    trial = list(doms)
                    trial[v] = bit
                    if not settle(trial, set([v])):
                        keep &= ~bit
                if keep != doms[v]:
                    if not keep:
                        return False
                    doms[v] = keep
                    if not settle(doms, set([v])):
                        return False
                    changed = True
        return True

    found = []

    def rec(doms, dirty):
        if not settle(doms, dirty) or not strike(doms):
            return
        best, size = None, n + 1
        for base in range(nv - n, -1, -n):
            for h in range(n - 1, -1, -1):
                bit = 1 << h
                cand = [i for i in range(base, base + n) if doms[i] & bit]
                if 1 < len(cand) < size:
                    best, size = (bit, cand), len(cand)
        if best is None:  # every cell has one candidate, so every value has one house
            found.append([d.bit_length() - 1 for d in doms])
            return
        bit, cand = best
        for i in reversed(cand):
            if len(found) >= limit:
                return
            nd = list(doms)
            nd[i] = bit
            rec(nd, set([i]))

    if all(root):
        rec(root, set(range(nv)))
    return found


class _Copies(object):
    """The two generate() runs of the determinism check, in two fresh Python processes that work side by side: one
    takes the units in order, the other in the opposite order (a single unit it generates twice), so every unit is
    generated once early and once after other units. `events()` yields ((level, seed), JSON text or None, error) as
    the copies arrive. If a process cannot start or dies, selfcheck makes the missing copies itself."""

    def __init__(self, units):
        self.queue = queue.Queue()
        self.running = 0
        here = os.path.dirname(os.path.abspath(__file__))
        mod = os.path.splitext(os.path.basename(__file__))[0]
        for order in (list(units), list(reversed(units)) if len(units) > 1 else list(units) * 2):
            code = ("import json, sys\nsys.path.insert(0, %r)\nimport %s as F\nfor lv, sd in %r:\n"
                    "    out, err = None, None\n"
                    "    try:\n        out = json.dumps(F.generate(lv, sd))\n"
                    "    except Exception as e:\n        err = '%%s: %%s' %% (type(e).__name__, e)\n"
                    "    sys.stdout.write(json.dumps([lv, sd, out, err]) + '\\n')\n    sys.stdout.flush()\n"
                    % (here, mod, order))
            try:
                proc = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, universal_newlines=True, cwd=here)
            except (OSError, ValueError):
                continue
            self.running += 1
            t = threading.Thread(target=self._read, args=(proc,))
            t.daemon = True
            t.start()

    def _read(self, proc):
        try:
            for line in proc.stdout:
                try:
                    lv, sd, out, err = json.loads(line)
                except ValueError:
                    continue
                self.queue.put(((lv, sd), out, err))
        finally:
            proc.wait()
            self.queue.put(None)

    def events(self):
        while self.running:
            ev = self.queue.get()
            if ev is None:
                self.running -= 1
            else:
                yield ev


def _check_instance(level, seed, a):
    """Every property of one generated instance except determinism; a list of failure strings."""
    fails = []
    kn = knobs(level)
    tag = "%s L%s s%s" % (NAME, level, seed)
    key, prompt = a["key"], a["prompt"]
    n, cats, tclues = _read_text(prompt)
    m = len(cats)
    if (n, m) != (kn["houses"], kn["categories"]):
        fails.append(tag + ": size differs from knobs")
    if sum(1 for c in tclues if c[0] == "at") > (99 if kn["max_at_clues"] is None else kn["max_at_clues"]):
        fails.append(tag + ": too many 'is in house' clues")
    fact = 1
    for i in range(2, n + 1):
        fact *= i
    if fact ** m <= _BRUTE_MAX:
        sols = _brute(n, cats, tclues)
        way = "brute force over the text"
    else:  # second solver (own propagation, cell branching) on the clues read back from the text
        idx = dict((w.lower(), ci * n + j) for ci, cat in enumerate(cats) for j, w in enumerate(cat))
        sols = []
        for pos in _solve_text(n, cats, tclues, limit=2):
            sols.append(dict((w.lower(), pos[idx[w.lower()]] + 1) for cat in cats for w in cat))
            if not all(_text_truth(k, pos[idx[x]] + 1, int(y) if y.isdigit() else pos[idx[y]] + 1)
                       for k, x, y in tclues):
                fails.append(tag + ": second solver's solution breaks a clue")
            if any(sorted(pos[ci * n:ci * n + n]) != list(range(n)) for ci in range(m)):
                fails.append(tag + ": second solver's solution is not an arrangement")
        way = "second solver over the text"
    if len(sols) != 1:
        fails.append(tag + ": %s finds %d solutions" % (way, len(sols)))
    elif not check(key, json.dumps(_houses_from(n, cats, sols[0])))[0]:
        fails.append(tag + ": %s disagrees with the key" % way)
    # minimality: dropping any one clue must admit a second arrangement
    idx = dict((w.lower(), ci * n + j) for ci, cat in enumerate(cats) for j, w in enumerate(cat))
    cl = [(k, idx[x], int(y) - 1) if y.isdigit() else (k, idx[x], idx[y]) for k, x, y in tclues]
    for i in range(len(cl)):
        if _solve(cl[:i] + cl[i + 1:], n, m)[0] < 2:
            fails.append(tag + ": clue %d is not needed" % (i + 1))
            break
    if a["meta"]["search_needed"] != _needs_search(cl, n, m):
        fails.append(tag + ": meta search_needed is wrong")
    if not check(key, reference(key))[0]:
        fails.append(tag + ": reference rejected")
    ws = wrong(key)
    if len(ws) < 2:
        fails.append(tag + ": fewer than 2 wrong answers")
    for lab, ans in ws:
        if check(key, ans)[0]:
            fails.append(tag + ": wrong answer accepted (%s)" % lab)
    if reference(key) in prompt:
        fails.append(tag + ": the answer occurs in the prompt")
    if any(line != line.rstrip() for line in prompt.split("\n")) or any(ord(ch) > 126 for ch in prompt):
        fails.append(tag + ": trailing space or non-ASCII in the prompt")
    for v in [x.lower() for h in key["houses"] for x in h]:
        if v in str(check(key, "[]")[1]).lower():
            fails.append(tag + ": check detail reveals a value")
            break
    return fails


def selfcheck(levels=(1, 2, 3, 4), seeds=(1, 2)):
    """Each unit (level, seed) is generated twice by _Copies and must come out the same both times (determinism);
    the first copy to arrive is checked by _check_instance while the slower copies are still being made."""
    units = [(level, seed) for level in levels for seed in seeds]
    texts = dict((u, []) for u in units)
    errors = dict((u, []) for u in units)
    found = dict((u, []) for u in units)
    checked = set()

    def inspect(u, text):
        checked.add(u)
        try:
            found[u] += _check_instance(u[0], u[1], json.loads(text))
        except Exception as e:
            found[u].append("%s L%s s%s: selfcheck raised %s: %s" % (NAME, u[0], u[1], type(e).__name__, e))

    for u, text, err in _Copies(units).events():
        if u not in texts:
            continue
        if err is not None or text is None:
            errors[u].append(err or "no output")
        else:
            texts[u].append(text)
            if u not in checked:
                inspect(u, text)
    fails = []
    for u in units:
        tag = "%s L%s s%s" % (NAME, u[0], u[1])
        while len(texts[u]) + len(errors[u]) < 2:  # a copy is missing: make it here
            try:
                texts[u].append(json.dumps(generate(u[0], u[1])))
            except Exception as e:
                errors[u].append("%s: %s" % (type(e).__name__, e))
        if texts[u] and u not in checked:
            inspect(u, texts[u][0])
        if errors[u]:
            fails.append(tag + ": selfcheck raised " + errors[u][0])
        elif any(t != texts[u][0] for t in texts[u]):
            fails.append(tag + ": not deterministic")
        fails += found[u]
    return fails


if __name__ == "__main__":
    f = selfcheck()
    print("selfcheck %s: %s" % (NAME, "OK" if not f else "; ".join(f)))
    raise SystemExit(1 if f else 0)
