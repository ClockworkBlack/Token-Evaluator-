"""LOGIC2: grid logic with non-binary clues and forced search (EXPANSION-SPEC section 4).

Task form as LOGIC: n houses in a row, m categories with n distinct value words each, exactly one arrangement, JSON
answer. LOGIC2 replaces most pairwise clues by clue classes that are ternary, counting or logical, so that pairwise
elimination does not finish the puzzle and several placements must be held at once.

Clue classes. Base (the nine LOGIC forms with the LOGIC meanings): same, diff, at, notat, left, dleft, next, notnext, one.
New: P parity (`X is in an odd-numbered house`), A far (`X and Y are at least d houses apart`, 2 <= d <= n-2),
S sum (`the house numbers of X and Y add up to s`, 4 <= s <= 2n-2), B between (`Y is somewhere between X and Z`, strict),
C count (`exactly c of X, Y, Z are to the left of W`, strictly left), E either (`exactly one of these is true: A; B`),
I if (`if A, then B`; A, B base pair clues from same diff left dleft next notnext one). The values inside one clue are
different values from different categories (the values in the two halves of an E or I clue are four different values).
`X is in house k` and `X is not in house k` never occur inside E or I. The last column of the level table limits the
clues `X is in house k` only (as LOGIC: `X is not in house k` is not counted).

Level table (fixed; family level L): L1 5x4 sigma .3 {P A S}; L2 5x5 .4 {P A S B}; L3 6x5 .4 all but E I; L4 6x6 .5;
L5 7x6 .5; L6 7x7 .6; L7 8x7 .6; L8 8x8 .6; L9 9x8 .7; L10 9x9 .7; L11 10x9 .8; L12 10x10 .8 (all classes from L4);
L > 12: n and m grow by one in turn (n first): L13 11x10, L14 11x11, L15 12x11, L16 12x12, sigma .8. The table ends at
L16 because the vocabulary has 12 categories of 12 values. sigma = minimum share of the final clues from the new
classes (P A S B C E I). Minimum search class: L1-2 any, L3-6 at least g1 (not g0), L7+ g2 (see G2 DECISION).
Max `X is in house k` clues: 1 at L1-2, 0 from L3.

Search classes (the generator's propagator). g0: generalized arc consistency (GAC) of every clue over the house sets,
plus naked singles (a value fixed to a house leaves that house of every other value of its category) and hidden singles
(a house open for only one value of a category fixes it), to a fixed point, solves the puzzle. g1: not g0, but repeated
failed-literal probing solves it: one ROUND tests every pair (value v, house h) still open, in parallel against the
domains at the start of the round (assume v in h, run g0; a contradiction means the pair is removed); the removals are
applied together, g0 runs, and rounds repeat to a fixed point. g2: not g1 (some pair can only be refuted by assuming
more than one thing at a time, i.e. nested case analysis). `meta["rounds"]` is the number of rounds with a removal.
`g1r3` (fallback class): g1 with `rounds` >= 3.

G2 DECISION (step 3, builder B; MEASURED, work/eval-expansion/design/notes/logic2-g2.md): of 80 minimal 7x7 puzzles
(level 6 table row, sigma .6) 12 are g2 (15%), of 80 minimal 8x8 puzzles (level 8 row) 29 are g2 (36%); with exact
minimality (no search budget) 5 of 40 and 11 of 30. Both far above 1 in 40, so the g1r3 fallback is NOT used: every
level from 7 on demands g2 (`_G2_DECISION` is empty; the g1r3 branch of `_class_ok` stays for a later level).

Build (per sub-seed r.child("try", i), i < 40): random solution; true clues drawn by class weights (new classes with
probability sigma + 15%; a clue entailed by the g0 domains of those already chosen is redrawn) until exactly one
solution is PROVEN (bitmask domains, per-clue GAC, DFS counting up to 2, within a node budget; an undecided check just
adds more clues); then one pass in seeded order that drops every clue whose removal is PROVEN to keep exactly one
solution. A clue is kept when removal gives a second arrangement (found by search, or by one of the counterexample
arrangements already known) or when the search budget (PRUNE_BUDGET nodes) ends undecided; such clues are listed in
`meta["undecided"]` (clue numbers as printed), so the clue set is minimal except for them, and the key is certified
unique in every case. Then sigma, the clue limits and the search class are checked, else the next sub-seed; after 40
the level is not offered (R1). The budgets keep every level 1-16 under 60 s of CPU on seeds 1-3 (MEASURED, largest
about 32 s at 11 x 11 .. 12 x 12); levels above 16 are not offered because the vocabulary ends there.

Answer: `ANSWER: [["..", ...], ...]` as LOGIC (tolerant parser; the values of a house may come in any order). Grader:
Q = m; category c is right iff every house holds its correct value of c; score = right / m; diagnostic cells_right.
Wrong answers: two values of one category swapped (score (m-1)/m); two whole houses swapped (score 0); the solution
under one misread class where it differs (B inclusive; C counting the same house as left; A read "exactly d"; I read
"if and only if").

Two-way key (selfcheck): the clue lines are parsed back from the prompt TEXT into syntax trees with their own truth
function; an independent solver (own GAC by tuple support search over the text semantics, own singles, branching on
(category, house) cells scanned from the last, shares no code with the generator's engine) must find exactly one
arrangement, equal to the key; the generator's engine re-run on the text-derived clues must agree and every clue must
be needed (minimality); sigma, the limits and the search class are re-verified (for levels <= 6 also by the independent
propagation); determinism by two fresh processes.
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

NAME = "logic2"
TITLE = "Solve the logic grid with counting clues"
SKILL = "constraint satisfaction with forced search"
ANSWER_KIND = "line"

MAX_LEVEL = 16
PNEW_EXTRA = 15
PRUNE_BUDGET = 500
POOL_BUDGET = 250
MISREAD_BUDGET = 400
_SUBSEEDS = 40
# Minimum search class per level from 7 on: "g2" unless the step 3 measurement found fewer than 1 in 40 minimal puzzles
# of that size to be g2 (then "g1r3"). Measured 15% and 36%: no level uses the fallback, so the dict is empty.
_G2_DECISION = {}

_NEW = ("P", "A", "S", "B", "C", "E", "I")
_BASEF = ("same", "diff", "at", "notat", "left", "dleft", "next", "notnext", "one")
_EIF = ("same", "diff", "left", "dleft", "next", "notnext", "one")
_LOW = {1: (5, 4, 30, ("P", "A", "S")), 2: (5, 5, 40, ("P", "A", "S", "B")), 3: (6, 5, 40, ("P", "A", "S", "B", "C"))}
_TABLE = {4: (6, 6, 50), 5: (7, 6, 50), 6: (7, 7, 60), 7: (8, 7, 60), 8: (8, 8, 60), 9: (9, 8, 70), 10: (9, 9, 70),
          11: (10, 9, 80), 12: (10, 10, 80)}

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

# base forms: text template, draw weight (as LOGIC)
_FORMS = {
    "same": ("{a} and {b} are in the same house", 3),
    "diff": ("{a} and {b} are in different houses", 1),
    "at": ("{a} is in house {k}", 1),
    "notat": ("{a} is not in house {k}", 1),
    "left": ("{a} is somewhere to the left of {b}", 2),
    "dleft": ("{a} is directly left of {b}", 2),
    "next": ("{a} is next to {b}", 2),
    "notnext": ("{a} is not next to {b}", 1),
    "one": ("there is exactly one house between {a} and {b}", 2),
}
_NEWW = {"P": 1, "A": 2, "S": 2, "B": 2, "C": 2, "E": 1, "I": 1}
_BASE_ORDER = ("same", "diff", "at", "notat", "left", "dleft", "next", "notnext", "one")

_DEFS = {
    "same": ("X and Y are in the same house", "X and Y belong to the same house."),
    "diff": ("X and Y are in different houses", "X and Y belong to two different houses."),
    "at": ("X is in house k", "X belongs to house number k."),
    "notat": ("X is not in house k", "X belongs to some house other than house number k."),
    "left": ("X is somewhere to the left of Y", "the house number of X is smaller than the house number of Y "
                                                "(any amount smaller, at least 1)."),
    "dleft": ("X is directly left of Y", "the house number of X plus 1 equals the house number of Y."),
    "next": ("X is next to Y", "the house numbers of X and Y differ by exactly 1 (either may be on the left)."),
    "notnext": ("X is not next to Y", "the house numbers of X and Y do not differ by exactly 1 (they may be equal or "
                                       "further apart)."),
    "one": ("there is exactly one house between X and Y", "the house numbers of X and Y differ by exactly 2 (either "
                                                          "may be on the left)."),
    "P": ('X is in an odd-numbered house" and "X is in an even-numbered house',
          "the house number of X is odd, respectively even (houses 1, 3, 5, ... are odd)."),
    "A": ("X and Y are at least d houses apart", "the house numbers of X and Y differ by d or more (d is a number "
                                                  "given in the clue)."),
    "S": ("the house numbers of X and Y add up to s", "the house number of X plus the house number of Y equals s "
                                                       "(s is a number given in the clue)."),
    "B": ("Y is somewhere between X and Z", "the house number of Y is strictly between the house numbers of X and Z "
                                            "(X left of Y left of Z, or Z left of Y left of X)."),
    "C": ("exactly c of X, Y, Z are to the left of W", "among X, Y and Z, exactly c have a house number smaller than "
                                                         "the house number of W (c is 0, 1, 2 or 3; a value in the "
                                                         "same house as W is not to its left)."),
    "E": ("exactly one of these is true: A; B", "exactly one of the two clues A and B is true and the other is false "
                                                "(A and B are clues of the forms above that compare two values)."),
    "I": ("if A, then B", "it is not the case that A is true and B is false (A and B as for `exactly one of these is "
                          "true`); when A is false the clue says nothing about B."),
}


def knobs(level):
    level = max(1, int(level))
    if level <= 3:
        n, m, sg, new = _LOW[level]
    elif level <= 12:
        n, m, sg = _TABLE[level]
        new = _NEW
    else:
        k = level - 12
        n, m, sg, new = 10 + (k + 1) // 2, 10 + k // 2, 80, _NEW
    min_class = "any" if level <= 2 else ("g1" if level <= 6 else _G2_DECISION.get(level, "g2"))
    return {"houses": n, "categories": m, "sigma": sg / 100.0, "new_classes": list(new),
            "min_class": min_class, "max_at_clues": 1 if level <= 2 else 0}


# ================================================================== engine (generator side)
_TAB = {}
_PAIRK = ("same", "diff", "left", "dleft", "next", "notnext", "one", "far", "sum")


def _tabs(kind, p, n):
    """Pair relation tables for house indices 0..n-1: (tab_ab, tab_ba), tab[i] = bit mask of allowed partner houses."""
    key = (kind, p, n)
    t = _TAB.get(key)
    if t is not None:
        return t
    rels = {"same": lambda i, j: i == j, "diff": lambda i, j: i != j, "left": lambda i, j: i < j,
            "dleft": lambda i, j: i + 1 == j, "next": lambda i, j: abs(i - j) == 1,
            "notnext": lambda i, j: abs(i - j) != 1, "one": lambda i, j: abs(i - j) == 2,
            "far": lambda i, j: abs(i - j) >= p, "farx": lambda i, j: abs(i - j) == p,
            "sum": lambda i, j: i + j + 2 == p}
    rel = rels[kind]
    ab = [sum(1 << j for j in range(n) if rel(i, j)) for i in range(n)]
    ba = [sum(1 << i for i in range(n) if rel(i, j)) for j in range(n)]
    t = (ab, ba)
    _TAB[key] = t
    return t


def _bits(d):
    while d:
        b = d & -d
        yield b.bit_length() - 1
        d ^= b


def _side(dx, dy, tab):
    """(mask of x houses with a partner in dy inside the relation, mask with a partner in dy outside it)."""
    p = q = 0
    d = dx
    while d:
        b = d & -d
        d ^= b
        t = tab[b.bit_length() - 1]
        if t & dy:
            p |= b
        if dy & ~t:
            q |= b
    return p, q


class _Budget(Exception):
    pass


_MEMO = {}
_MEMO_MAX = 1500000


def _revise(con, ds, full):
    """GAC of one clue (not unary) on the domains ds of its values: the tuple of new domains, or None."""
    t = con[0]
    if t == 1:
        _, vs, tab, tba = con
        da, db = ds
        nb = 0
        d = da
        while d:
            bt = d & -d
            d ^= bt
            nb |= tab[bt.bit_length() - 1]
        nb &= db
        if not nb:
            return None
        na = 0
        d = nb
        while d:
            bt = d & -d
            d ^= bt
            na |= tba[bt.bit_length() - 1]
        na &= da
        if not na:
            return None
        return (na, nb)
    if t == 2:
        incl = con[2]
        dx, dy, dz = ds
        nx = ny = nz = 0
        d = dy
        while d:
            bt = d & -d
            d ^= bt
            h = bt.bit_length() - 1
            lt = (1 << h) - 1
            gt = full & ~((2 << h) - 1)
            if incl:
                lt |= bt
                gt |= bt
            ok = False
            if dx & lt and dz & gt:
                nx |= dx & lt
                nz |= dz & gt
                ok = True
            if dz & lt and dx & gt:
                nx |= dx & gt
                nz |= dz & lt
                ok = True
            if ok:
                ny |= bt
        if not (nx and ny and nz):
            return None
        return (nx, ny, nz)
    if t == 3:
        c, incl = con[2], con[3]
        dd = ds[:3]
        dw = ds[3]
        nw = 0
        nn = [0, 0, 0]
        d = dw
        while d:
            bt = d & -d
            d ^= bt
            h = bt.bit_length() - 1
            lt = ((2 << h) - 1) if incl else ((1 << h) - 1)
            L = [u & lt for u in dd]
            Rr = [u & ~lt for u in dd]
            cl = [1 if L[i] else 0 for i in range(3)]
            cr = [1 if Rr[i] else 0 for i in range(3)]
            mn = 3 - sum(cr)
            mx = sum(cl)
            if mn <= c <= mx:
                nw |= bt
                for i in range(3):
                    mno = mn - (1 - cr[i])
                    mxo = mx - cl[i]
                    if cl[i] and mno <= c - 1 <= mxo:
                        nn[i] |= L[i]
                    if cr[i] and mno <= c <= mxo:
                        nn[i] |= Rr[i]
        if not (nw and nn[0] and nn[1] and nn[2]):
            return None
        return (nn[0], nn[1], nn[2], nw)
    _, vs, t1, t1r, t2, t2r, mode = con
    da, db, dc, de = ds
    pa, qa = _side(da, db, t1)
    pb, qb = _side(db, da, t1r)
    pc, qc = _side(dc, de, t2)
    pd, qd = _side(de, dc, t2r)
    anyP1, anyN1, anyP2, anyN2 = pa != 0, qa != 0, pc != 0, qc != 0
    if mode == 0:  # exactly one of the two
        na = (pa if anyN2 else 0) | (qa if anyP2 else 0)
        nb = (pb if anyN2 else 0) | (qb if anyP2 else 0)
        nc = (pc if anyN1 else 0) | (qc if anyP1 else 0)
        nd_ = (pd if anyN1 else 0) | (qd if anyP1 else 0)
    elif mode == 1:  # misread: if and only if
        na = (pa if anyP2 else 0) | (qa if anyN2 else 0)
        nb = (pb if anyP2 else 0) | (qb if anyN2 else 0)
        nc = (pc if anyP1 else 0) | (qc if anyN1 else 0)
        nd_ = (pd if anyP1 else 0) | (qd if anyN1 else 0)
    else:  # if the first then the second
        na = qa | (pa if anyP2 else 0)
        nb = qb | (pb if anyP2 else 0)
        nc = pc | (qc if anyN1 else 0)
        nd_ = pd | (qd if anyN1 else 0)
    if not (na and nb and nc and nd_):
        return None
    return (na, nb, nc, nd_)


class _Prop(object):
    """Constraints over bitmask domains (one variable per value, bit h = house h) with GAC per clue.
    variant: None, or one of "B" "C" "A" "I" for the misread meanings used for wrong answers."""

    def __init__(self, n, m, clues, variant=None):
        self.n, self.m, self.nv = n, m, n * m
        self.full = (1 << n) - 1
        self.cons = []
        self.keys = []
        self.watch = [[] for _ in range(self.nv)]
        self.variant = variant
        for c in clues:
            self.add(c)

    def _pairc(self, c):
        k = c[0]
        if k == "far":
            return (c[1], c[2], _tabs("farx" if self.variant == "A" else "far", c[3], self.n))
        if k == "sum":
            return (c[1], c[2], _tabs("sum", c[3], self.n))
        return (c[1], c[2], _tabs(k, 0, self.n))

    def add(self, c):
        k, n = c[0], self.n
        if k == "at":
            con, vs, key = (0, c[1], 1 << c[2]), (c[1],), None
        elif k == "notat":
            con, vs, key = (0, c[1], self.full & ~(1 << c[2])), (c[1],), None
        elif k == "par":
            mask = sum(1 << h for h in range(n) if (h + 1) % 2 == (1 if c[2] == "odd" else 0))
            con, vs, key = (0, c[1], mask), (c[1],), None
        elif k in _PAIRK:
            a, b, (tab, tba) = self._pairc(c)
            con, vs, key = (1, (a, b), tab, tba), (a, b), ("P", id(tab))
        elif k == "between":
            incl = 1 if self.variant == "B" else 0
            con, vs, key = (2, (c[1], c[2], c[3]), incl), (c[1], c[2], c[3]), ("B", incl, n)
        elif k == "count":
            incl = 1 if self.variant == "C" else 0
            con, vs, key = (3, (c[1], c[2], c[3], c[4]), c[5], incl), (c[1], c[2], c[3], c[4]), ("C", c[5], incl, n)
        elif k in ("either", "implies"):
            a, b, (t1, t1r) = self._pairc(c[1])
            cc, d, (t2, t2r) = self._pairc(c[2])
            mode = 0 if k == "either" else (1 if self.variant == "I" else 2)
            con, vs = (4, (a, b, cc, d), t1, t1r, t2, t2r, mode), (a, b, cc, d)
            key = ("E", id(t1), id(t2), mode)
        else:
            raise ValueError(k)
        self.cons.append(con)
        self.keys.append(key)
        for v in vs:
            self.watch[v].append(len(self.cons) - 1)
        return vs

    def propagate(self, doms, seeds):
        """Narrow doms (list of masks) in place to the g0 fixed point, starting from the variables `seeds` that
        changed. False on a contradiction. Per-clue GAC results are memoised on (clue, domains of its values)."""
        n, full = self.n, self.full
        cons, watch, keys = self.cons, self.watch, self.keys
        memo = _MEMO
        stack, flag = [], bytearray(len(cons))
        catdirty = set()
        for v in seeds:
            catdirty.add(v // n)
            for ci in watch[v]:
                if not flag[ci]:
                    flag[ci] = 1
                    stack.append(ci)
        while True:
            while stack:
                ci = stack.pop()
                flag[ci] = 0
                con = cons[ci]
                t = con[0]
                if t == 0:
                    v = con[1]
                    nd = doms[v] & con[2]
                    if not nd:
                        return False
                    if nd != doms[v]:
                        doms[v] = nd
                        changed = (v,)
                    else:
                        continue
                else:
                    vs = con[1]
                    key = (keys[ci],) + tuple([doms[v] for v in vs])
                    res = memo.get(key, 0)
                    if res == 0:
                        res = _revise(con, key[1:], full)
                        if len(memo) > _MEMO_MAX:
                            memo.clear()
                        memo[key] = res
                    if res is None:
                        return False
                    changed = []
                    for v, o, nw in zip(vs, key[1:], res):
                        if o != nw:
                            doms[v] = nw
                            changed.append(v)
                    if not changed:
                        continue
                for v in changed:
                    catdirty.add(v // n)
                    for cj in watch[v]:
                        if cj != ci and not flag[cj]:
                            flag[cj] = 1
                            stack.append(cj)
            if not catdirty:
                return True
            cats = sorted(catdirty)
            catdirty = set()
            for cat in cats:
                base = cat * n
                once = twice = fixed = 0
                for i in range(base, base + n):
                    d = doms[i]
                    twice |= once & d
                    once |= d
                    if d & (d - 1) == 0:
                        if fixed & d:
                            return False
                        fixed |= d
                if once != full:
                    return False
                hidden = once & ~twice
                for i in range(base, base + n):
                    d = doms[i]
                    if d & (d - 1) == 0:
                        continue
                    nd = d & ~fixed
                    hb = nd & hidden
                    if hb:
                        if hb & (hb - 1):
                            return False
                        nd = hb
                    if not nd:
                        return False
                    if nd != d:
                        doms[i] = nd
                        catdirty.add(cat)
                        for cj in watch[i]:
                            if not flag[cj]:
                                flag[cj] = 1
                                stack.append(cj)

    def fresh(self):
        return [self.full] * self.nv

    def solve(self, limit=2, hint=None, budget=None):
        """Up to `limit` solutions, each a list of houses (0-based) per value (DFS on the smallest domain). With `hint`
        (a known solution) its values are tried last, which only changes the order of the search. With `budget` (search
        nodes) the result is None when the search is not finished within it (undecided)."""
        out = []
        start = self.fresh()
        if not self.propagate(start, range(self.nv)):
            return out
        n, nodes = self.n, [0]

        def rec(d):
            nodes[0] += 1
            if budget is not None and nodes[0] > budget:
                raise _Budget()
            best, bs = -1, n + 1
            for i in range(self.nv):
                k = bin(d[i]).count("1")
                if 1 < k < bs:
                    best, bs = i, k
                    if k == 2:
                        break
            if best < 0:
                out.append([x.bit_length() - 1 for x in d])
                return
            order = list(_bits(d[best]))
            if hint is not None:
                order.sort(key=lambda h: h == hint[best])
            for h in order:
                if len(out) >= limit:
                    break
                nd = list(d)
                nd[best] = 1 << h
                if self.propagate(nd, (best,)):
                    rec(nd)

        try:
            rec(start)
        except _Budget:
            return None
        return out


def _classify(P):
    """(search class, rounds) of a puzzle with a unique solution: g0, g1 or g2 (definitions in the docstring)."""
    nv = P.nv
    d = P.fresh()
    if not P.propagate(d, range(nv)):
        raise ValueError("inconsistent")
    if all(x & (x - 1) == 0 for x in d):
        return "g0", 0
    rounds = 0
    while True:
        removed = []
        for v in range(nv):
            dv = d[v]
            if dv & (dv - 1) == 0:
                continue
            for h in _bits(dv):
                t = list(d)
                t[v] = 1 << h
                if not P.propagate(t, (v,)):
                    removed.append((v, 1 << h))
        if not removed:
            return "g2", rounds
        rounds += 1
        seeds = set()
        for v, bit in removed:
            d[v] &= ~bit
            seeds.add(v)
        if not P.propagate(d, seeds):
            raise ValueError("inconsistent")
        if all(x & (x - 1) == 0 for x in d):
            return "g1", rounds


# ---------------------------------------------------------------- truth on an arrangement, entailment, drawing
def _holds(c, pos):
    """pos[v] = house (0-based) of value index v. Meanings exactly as the prompt defines them."""
    k = c[0]
    if k == "at":
        return pos[c[1]] == c[2]
    if k == "notat":
        return pos[c[1]] != c[2]
    if k == "par":
        return (pos[c[1]] + 1) % 2 == (1 if c[2] == "odd" else 0)
    if k == "between":
        x, y, z = pos[c[1]], pos[c[2]], pos[c[3]]
        return x < y < z or z < y < x
    if k == "count":
        w = pos[c[4]]
        return sum(1 for u in c[1:4] if pos[u] < w) == c[5]
    if k == "either":
        return _holds(c[1], pos) != _holds(c[2], pos)
    if k == "implies":
        return (not _holds(c[1], pos)) or _holds(c[2], pos)
    a, b = pos[c[1]], pos[c[2]]
    if k == "same":
        return a == b
    if k == "diff":
        return a != b
    if k == "left":
        return a < b
    if k == "dleft":
        return a + 1 == b
    if k == "next":
        return abs(a - b) == 1
    if k == "notnext":
        return abs(a - b) != 1
    if k == "one":
        return abs(a - b) == 2
    if k == "far":
        return abs(a - b) >= c[3]
    if k == "sum":
        return a + b + 2 == c[3]
    raise ValueError(k)


def _pair_state(c, doms, n):
    """'T' when the pair clue holds for every house pair in the domains, 'F' when for none, else '?'."""
    tab, _ = _tabs(c[0], c[3] if len(c) > 3 else 0, n)
    da, db = doms[c[1]], doms[c[2]]
    anyp = anyq = False
    for i in _bits(da):
        if tab[i] & db:
            anyp = True
        if db & ~tab[i]:
            anyq = True
    return "?" if anyp and anyq else ("T" if anyp else "F")


def _entailed(c, doms, n):
    """True when every tuple of the current domains satisfies the clue (such a clue adds nothing)."""
    k = c[0]
    if k in ("at", "notat", "par"):
        d = doms[c[1]]
        if k == "at":
            return d == 1 << c[2]
        if k == "notat":
            return not d >> c[2] & 1
        return all(((h + 1) % 2 == (1 if c[2] == "odd" else 0)) for h in _bits(d))
    if k in _PAIRK:
        return _pair_state(c, doms, n) == "T"
    if k == "between":
        dx, dy, dz = doms[c[1]], doms[c[2]], doms[c[3]]
        lo = lambda d: (d & -d).bit_length() - 1
        hi = lambda d: d.bit_length() - 1
        return (hi(dx) < lo(dy) and hi(dy) < lo(dz)) or (hi(dz) < lo(dy) and hi(dy) < lo(dx))
    if k == "count":
        for h in _bits(doms[c[4]]):
            lt = (1 << h) - 1
            tot = 0
            for u in c[1:4]:
                d = doms[u]
                if d & lt == d:
                    tot += 1
                elif d & lt:
                    return False
            if tot != c[5]:
                return False
        return True
    s1, s2 = _pair_state(c[1], doms, n), _pair_state(c[2], doms, n)
    if k == "either":
        return (s1 == "T" and s2 == "F") or (s1 == "F" and s2 == "T")
    return s1 == "F" or s2 == "T"


def _distinct_cats(r, n, m, count):
    """`count` values from different categories (value index = category * n + j)."""
    cats = r.sample(list(range(m)), count)
    return [c * n + r.below(n) for c in cats]


def _draw(r, pos, n, m, kn, n_at):
    """One random TRUE clue, or None."""
    new = kn["new_classes"]
    pnew = min(95, int(round(kn["sigma"] * 100)) + PNEW_EXTRA)
    if r.below(100) < pnew:
        x = r.below(sum(_NEWW[c] for c in new))
        for cl in new:
            if x < _NEWW[cl]:
                break
            x -= _NEWW[cl]
        return _draw_new(r, pos, n, m, cl)
    forms = [f for f in _BASE_ORDER if f != "at" or n_at < kn["max_at_clues"]]
    x = r.below(sum(_FORMS[f][1] for f in forms))
    for f in forms:
        if x < _FORMS[f][1]:
            break
        x -= _FORMS[f][1]
    return _draw_base(r, pos, n, m, f)


def _draw_base(r, pos, n, m, kind):
    if kind == "at":
        a = r.below(n * m)
        return ("at", a, pos[a])
    if kind == "notat":
        a = r.below(n * m)
        return ("notat", a, r.choice([h for h in range(n) if h != pos[a]]))
    for _ in range(40):
        a, b = _distinct_cats(r, n, m, 2)
        if _holds((kind, a, b), pos):
            return (kind, a, b)
    return None


def _draw_pair(r, pos, n, m, kind, truth, avoid):
    """A random base pair clue of `kind` with the given truth value, on values outside `avoid`."""
    for _ in range(60):
        a, b = _distinct_cats(r, n, m, 2)
        if a in avoid or b in avoid:
            continue
        c = (kind, a, b)
        if _holds(c, pos) == truth:
            return c
    return None


def _draw_new(r, pos, n, m, cl):
    nv = n * m
    if cl == "P":
        a = r.below(nv)
        return ("par", a, "odd" if (pos[a] + 1) % 2 == 1 else "even")
    if cl == "A":
        for _ in range(40):
            a, b = _distinct_cats(r, n, m, 2)
            gap = abs(pos[a] - pos[b])
            if gap >= 2:
                return ("far", a, b, r.between(2, min(n - 2, gap)))
        return None
    if cl == "S":
        for _ in range(40):
            a, b = _distinct_cats(r, n, m, 2)
            s = pos[a] + pos[b] + 2
            if 4 <= s <= 2 * n - 2:
                return ("sum", a, b, s)
        return None
    if cl == "B":
        for _ in range(60):
            x, y, z = _distinct_cats(r, n, m, 3)
            if pos[x] < pos[y] < pos[z] or pos[z] < pos[y] < pos[x]:
                return ("between", x, y, z) if r.chance(1, 2) else ("between", z, y, x)
        return None
    if cl == "C":
        x, y, z, w = _distinct_cats(r, n, m, 4)
        return ("count", x, y, z, w, sum(1 for u in (x, y, z) if pos[u] < pos[w]))
    for _ in range(40):  # E and I: two base pair clues on four different values
        k1, k2 = r.choice(_EIF), r.choice(_EIF)
        c1 = _draw_pair(r, pos, n, m, k1, r.chance(1, 2), ())
        if c1 is None:
            continue
        t1 = _holds(c1, pos)
        if cl == "E":
            c2 = _draw_pair(r, pos, n, m, k2, not t1, (c1[1], c1[2]))
            if c2 is not None:
                return ("either", c1, c2)
        else:  # if A then B: B must be true when A is true, anything when A is false
            c2 = _draw_pair(r, pos, n, m, k2, True if t1 else r.chance(1, 2), (c1[1], c1[2]))
            if c2 is not None:
                return ("implies", c1, c2)
    return None


def _canon(c):
    k = c[0]
    if k in ("same", "diff", "next", "notnext", "one", "far", "sum") and c[1] > c[2]:
        return (k, c[2], c[1]) + c[3:]
    if k == "between" and c[1] > c[3]:
        return (k, c[3], c[2], c[1])
    if k == "count":
        return (k,) + tuple(sorted(c[1:4])) + c[4:]
    if k in ("either", "implies"):
        a, b = _canon(c[1]), _canon(c[2])
        if k == "either" and a > b:
            a, b = b, a
        return (k, a, b)
    return c


def _is_new(c):
    return c[0] not in _BASEF


def _build(r, level):
    kn = knobs(level)
    n, m = kn["houses"], kn["categories"]
    cats = r.child("cats").sample(list(range(len(_CATS))), m)
    names = [_CATS[c][0] for c in cats]
    vals = [r.child("vals", i).sample(_CATS[c][1], n) for i, c in enumerate(cats)]
    pos = []
    for cat in range(m):
        pos.extend(r.child("perm", cat).shuffle(list(range(n))))
    rc = r.child("clues")
    clues, seen, n_at = [], set(), 0
    P = _Prop(n, m, [])
    doms = P.fresh()
    guard, step = 0, max(1, n // 2)
    while True:
        guard += 1
        if guard > 8000:
            raise RuntimeError("logic2: clue pool exhausted")
        c = _draw(rc, pos, n, m, kn, n_at)
        if all(d & (d - 1) == 0 for d in doms):
            break
        if c is None or _canon(c) in seen or _entailed(c, doms, n):
            continue
        seen.add(_canon(c))
        clues.append(c)
        n_at += c[0] == "at"
        vs = P.add(c)
        if not P.propagate(doms, vs):
            raise RuntimeError("logic2: a true clue contradicted")
        if len(clues) < n or len(clues) % step:
            continue
        res = _Prop(n, m, clues).solve(2, pos, POOL_BUDGET)
        if res is not None and len(res) == 1:
            break
        guard = 0
    rp = r.child("prune")  # one pass in seeded order
    order = rp.shuffle(list(range(len(clues))))
    keep = [True] * len(clues)
    undecided = []
    # counterexamples: arrangements other than the solution, with the set of clues each one violates. A clue is needed
    # when some counterexample violates only that clue among those still kept (no search required).
    alts = []

    def add_alt(s_):
        v = set(i for i, c in enumerate(clues) if not _holds(c, s_))
        if v:
            alts.append(v)

    for cat in range(m):
        for h1 in range(n):
            for h2 in range(h1 + 1, n):
                s_ = list(pos)
                a_, b_ = pos.index(h1, cat * n), pos.index(h2, cat * n)
                s_[a_], s_[b_] = h2, h1
                add_alt(s_)
    kept = set(range(len(clues)))
    for i in order:
        if any(len(v & kept) == 1 and i in v for v in alts):
            continue
        keep[i] = False
        res = _Prop(n, m, [c for j, c in enumerate(clues) if keep[j]]).solve(2, pos, PRUNE_BUDGET)
        if res is None or len(res) != 1:
            keep[i] = True
            if res is None:
                undecided.append(i)
            else:
                add_alt(res[0] if res[0] != pos else res[1])
        else:
            kept.discard(i)
    final = [c for j, c in enumerate(clues) if keep[j]]
    r.child("shuffle").shuffle(final)
    und = [k + 1 for k, c in enumerate(final) if any(c == clues[i] for i in undecided)]
    return {"n": n, "m": m, "names": names, "vals": vals, "pos": pos, "clues": final, "pool": len(clues),
            "undecided": und}


def _finish(p):
    p["share"] = sum(1 for c in p["clues"] if _is_new(c)) / float(len(p["clues"]))
    p["n_at"] = sum(1 for c in p["clues"] if c[0] == "at")
    p["class"], p["rounds"] = _classify(_Prop(p["n"], p["m"], p["clues"]))
    return p


def _class_ok(want, cls, rounds):
    if want == "any":
        return True
    if want == "g1":
        return cls in ("g1", "g2")
    if want == "g2":
        return cls == "g2"
    if want == "g1r3":
        return cls == "g1" and rounds >= 3
    return False


def _puzzle(level, seed):
    kn = knobs(level)
    root = R("tier4", EPOCH, NAME, level, seed)
    last = None
    for i in range(_SUBSEEDS):
        p = _finish(_build(root.child("try", i), level))
        p["attempts"] = i + 1
        last = p
        if (p["share"] >= kn["sigma"] - 1e-9 and p["n_at"] <= kn["max_at_clues"]
                and _class_ok(kn["min_class"], p["class"], p["rounds"])):
            return p
    raise RuntimeError("logic2 level %d seed %d: no puzzle in %d sub-seeds (last class %s, share %.2f)"
                       % (level, seed, _SUBSEEDS, last["class"], last["share"]))


# ---------------------------------------------------------------- text
def _word(p, v):
    return p["vals"][v // p["n"]][v % p["n"]]


def _base_text(p, c):
    k = c[0]
    if k in ("at", "notat"):
        return _FORMS[k][0].format(a=_word(p, c[1]), k=c[2] + 1)
    return _FORMS[k][0].format(a=_word(p, c[1]), b=_word(p, c[2]))


def _clue_text(p, c):
    k = c[0]
    w = lambda v: _word(p, v)
    if k == "par":
        s = "%s is in %s house" % (w(c[1]), "an odd-numbered" if c[2] == "odd" else "an even-numbered")
    elif k == "far":
        s = "%s and %s are at least %d houses apart" % (w(c[1]), w(c[2]), c[3])
    elif k == "sum":
        s = "the house numbers of %s and %s add up to %d" % (w(c[1]), w(c[2]), c[3])
    elif k == "between":
        s = "%s is somewhere between %s and %s" % (w(c[2]), w(c[1]), w(c[3]))
    elif k == "count":
        s = "exactly %d of %s, %s, %s are to the left of %s" % (c[5], w(c[1]), w(c[2]), w(c[3]), w(c[4]))
    elif k == "either":
        s = "exactly one of these is true: %s; %s" % (_base_text(p, c[1]), _base_text(p, c[2]))
    elif k == "implies":
        s = "if %s, then %s" % (_base_text(p, c[1]), _base_text(p, c[2]))
    else:
        s = _base_text(p, c)
    return s[0].upper() + s[1:] if s.split(" ")[0] in ("there", "exactly", "if", "the") else s


def _houses(p):
    n, m = p["n"], p["m"]
    out = [[None] * m for _ in range(n)]
    for v, h in enumerate(p["pos"]):
        out[h][v // n] = _word(p, v)
    return out


def _render(p, level):
    kn = knobs(level)
    n, m = p["n"], p["m"]
    lines = ["There are %d houses in a row, numbered 1 to %d from left to right. There are %d categories with %d values "
             "each. Every house has exactly one value of each category, and every value belongs to exactly one house. "
             "Every value is a different word, so a clue names a value without its category." % (n, n, m, n), "",
             "Categories and their values (each list in alphabetical order, which says nothing about houses):"]
    for i in range(m):
        lines.append("- %s: %s" % (p["names"][i], ", ".join(sorted(p["vals"][i], key=lambda w: w.lower()))))
    lines += ["", "The clues use only these phrases, with exactly these meanings (W, X, Y and Z stand for values, k, d, s "
                  "and c for numbers; the values in one clue are different values):"]
    forms = [f for f in _BASE_ORDER if f != "at" or kn["max_at_clues"] > 0] + list(kn["new_classes"])
    for f in forms:
        phrase, meaning = _DEFS[f]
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


# ---------------------------------------------------------------- wrong answers
_MISREAD = (("B", "between", "the solution when Y may also share a house with X or Z (between read as inclusive)"),
            ("C", "count", "the solution when a value in the same house as W counts as to the left of W"),
            ("A", "far", "the solution when `at least d houses apart` is read as exactly d houses apart"),
            ("I", "implies", "the solution when `if A, then B` is read as `A if and only if B`"))


def _misreads(p):
    out = []
    n, m = p["n"], p["m"]
    kinds = set(c[0] for c in p["clues"])
    for var, kind, label in _MISREAD:
        if kind not in kinds:
            continue
        for s in (_Prop(n, m, p["clues"], variant=var).solve(2, p["pos"], MISREAD_BUDGET) or []):
            if s != p["pos"]:
                houses = [[None] * m for _ in range(n)]
                for v, h in enumerate(s):
                    houses[h][v // n] = _word(p, v)
                out.append(["misread: " + label, json.dumps(houses)])
                break
    return out


def _wrongs(r, p, sol):
    n, m = p["n"], p["m"]
    a, b = r.sample(list(range(n)), 2)
    cat = r.below(m)
    w1 = [list(h) for h in sol]
    w1[a][cat], w1[b][cat] = w1[b][cat], w1[a][cat]
    a2, b2 = r.sample(list(range(n)), 2)
    w2 = [list(h) for h in sol]
    w2[a2], w2[b2] = w2[b2], w2[a2]
    return [["two values of one category swapped", json.dumps(w1)],
            ["two whole houses swapped", json.dumps(w2)]] + _misreads(p)


def generate(level, seed):
    p = _puzzle(level, seed)
    sol = _houses(p)
    prompt = _render(p, level)
    key = {"houses": sol, "wrong": _wrongs(R("tier4", EPOCH, NAME, level, seed).child("wrong"), p, sol)}
    kinds = {}
    for c in p["clues"]:
        kinds[c[0]] = kinds.get(c[0], 0) + 1
    meta = dict(knobs(level), clues=len(p["clues"]), clues_before_pruning=p["pool"], search_class=p["class"],
                rounds=p["rounds"], undecided=p["undecided"], share_new=round(p["share"], 4), attempts=p["attempts"],
                clue_kinds=dict(sorted(kinds.items())), chars=len(prompt))
    if knobs(level)["min_class"] == "g1r3":
        meta["search_class"] = "g1r3"
    return {"prompt": prompt, "key": key, "meta": meta}


# ================================================================== grading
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


def score(key, answer):
    """(right, Q, detail): Q = m categories; category c is right iff every house holds its correct value of c.
    detail: sub (0/1 per category in the prompt's category order), parsed (the model's own words per category, house by
    house), wrong_kind, num (empty), diag {cells_right, cells}. Never raises; never holds the expected values.
    Unreadable or wrong shape scores 0."""
    try:
        want = key["houses"]
        n, m = len(want), len(want[0])
    except Exception:
        return 0, 1, {"sub": [0], "parsed": [], "wrong_kind": "key", "num": [], "diag": {}}
    zero = {"sub": [0] * m, "parsed": [], "num": [], "diag": {"cells_right": 0, "cells": n * m}}
    try:
        got = _parse_answer(answer)
        if not isinstance(got, (list, tuple)):
            return 0, m, dict(zero, wrong_kind="unreadable")
        if len(got) != n or not all(isinstance(h, (list, tuple)) and len(h) == m and
                                    all(isinstance(v, str) for v in h) for h in got):
            return 0, m, dict(zero, wrong_kind="wrong-shape")
        houses = [[v.strip().lower() for v in h] for h in got]
        cat_words = [set(want[i][c].lower() for i in range(n)) for c in range(m)]
        allv = set().union(*cat_words)
        unknown = any(v not in allv for h in houses for v in h)
        sub, cells, parsed = [], 0, []
        for c in range(m):
            ok, col = 0, []
            for i in range(n):
                mine = [v for v in houses[i] if v in cat_words[c]]
                col.append(mine[0] if mine else "")
                if want[i][c].lower() in houses[i]:
                    ok += 1
            cells += ok
            sub.append(1 if ok == n else 0)
            parsed.append(col)
        right = sum(sub)
        kind = None
        if right < m:
            kind = "unknown-value" if unknown else ("single-swap" if cells == n * m - 2 else "wrong-arrangement")
        return right, m, {"sub": sub, "parsed": parsed, "wrong_kind": kind, "num": [],
                          "diag": {"cells_right": cells, "cells": n * m}}
    except Exception as e:
        return 0, m, dict(zero, wrong_kind="unreadable")


def check(key, answer):
    """Pass iff right == Q."""
    right, q, d = score(key, answer)
    if right == q:
        return True, "ok"
    if d.get("wrong_kind") in ("unreadable", "wrong-shape"):
        return False, "the answer must be a JSON list of %d lists of %d words" % (len(key["houses"]), len(key["houses"][0]))
    return False, "%d of the %d categories are wrong" % (q - right, q)


def work(key):
    """Candidate (value, house) pairs the solver must decide among: n * n * m."""
    return len(key["houses"]) ** 2 * len(key["houses"][0])


def reference(key):
    return json.dumps(key["houses"])


def wrong(key):
    return [(lab, ans) for lab, ans in key["wrong"]]


# ================================================================== second way: the TEXT, an independent solver
_BASE_RX = [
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


def _parse_base(s):
    for kind, rx in _BASE_RX:
        hit = re.match("^" + rx + "$", s.strip(), re.I)
        if hit:
            return (kind, hit.group(1).lower(), int(hit.group(2)) if kind in ("at", "notat") else hit.group(2).lower())
    raise ValueError("unparsed base clue: %s" % s)


def _parse_clue(s):
    """Syntax tree of one clue line (words lower-cased)."""
    g = re.match(r"^(\w+) is in an (odd|even)-numbered house$", s, re.I)
    if g:
        return ("par", g.group(1).lower(), g.group(2).lower())
    g = re.match(r"^(\w+) and (\w+) are at least (\d+) houses apart$", s, re.I)
    if g:
        return ("far", g.group(1).lower(), g.group(2).lower(), int(g.group(3)))
    g = re.match(r"^the house numbers of (\w+) and (\w+) add up to (\d+)$", s, re.I)
    if g:
        return ("sum", g.group(1).lower(), g.group(2).lower(), int(g.group(3)))
    g = re.match(r"^(\w+) is somewhere between (\w+) and (\w+)$", s, re.I)
    if g:
        return ("between", g.group(2).lower(), g.group(1).lower(), g.group(3).lower())
    g = re.match(r"^exactly (\d) of (\w+), (\w+), (\w+) are to the left of (\w+)$", s, re.I)
    if g:
        return ("count", int(g.group(1)), [g.group(i).lower() for i in (2, 3, 4)], g.group(5).lower())
    g = re.match(r"^exactly one of these is true: (.+?); (.+)$", s, re.I)
    if g:
        return ("either", _parse_base(g.group(1)), _parse_base(g.group(2)))
    g = re.match(r"^if (.+?), then (.+)$", s, re.I)
    if g:
        return ("implies", _parse_base(g.group(1)), _parse_base(g.group(2)))
    return _parse_base(s)


def _tvars(t):
    k = t[0]
    if k in ("either", "implies"):
        return _tvars(t[1]) + _tvars(t[2])
    if k in ("at", "notat", "par"):
        return [t[1]]
    if k == "between":
        return [t[1], t[2], t[3]]
    if k == "count":
        return list(t[2]) + [t[3]]
    return [t[1], t[2]]


def _ttruth(t, h):
    """Truth of a parsed clue; h maps word -> 1-based house. Written from the prompt's definitions only."""
    k = t[0]
    if k == "at":
        return h[t[1]] == t[2]
    if k == "notat":
        return h[t[1]] != t[2]
    if k == "par":
        return (h[t[1]] % 2 == 1) == (t[2] == "odd")
    if k == "between":
        a, b, c = h[t[1]], h[t[2]], h[t[3]]
        return (a < b < c) or (c < b < a)
    if k == "count":
        return sum(1 for u in t[2] if h[u] < h[t[3]]) == t[1]
    if k == "either":
        return _ttruth(t[1], h) != _ttruth(t[2], h)
    if k == "implies":
        return (not _ttruth(t[1], h)) or _ttruth(t[2], h)
    a, b = h[t[1]], h[t[2]]
    if k == "same":
        return a == b
    if k == "diff":
        return a != b
    if k == "left":
        return a < b
    if k == "dleft":
        return a + 1 == b
    if k == "next":
        return abs(a - b) == 1
    if k == "notnext":
        return abs(a - b) != 1
    if k == "one":
        return abs(a - b) == 2
    if k == "far":
        return abs(a - b) >= t[3]
    if k == "sum":
        return a + b == t[3]
    raise ValueError(k)


def _read_text(prompt):
    """(n, category value lists, clue trees) parsed from the rendered prompt only."""
    n = int(re.search(r"There are (\d+) houses in a row", prompt).group(1))
    cats = [[w.strip() for w in mo.group(2).split(",")]
            for mo in re.finditer(r"^- ([a-z]+): (.+)$", prompt, re.M)]
    body = prompt.split("Clues (all of them", 1)[1]
    clues = [_parse_clue(mo.group(1)) for mo in re.finditer(r"^\d+\. (.+)\.$", body, re.M)]
    return n, cats, clues


class _TextCSP(object):
    """Independent propagation over the text semantics: domains are sets of 1-based houses per word; every clue is
    arc-consistent by support search through `_ttruth` (early exit); naked and hidden singles per category."""

    def __init__(self, n, cats, trees):
        self.n, self.cats = n, cats
        self.cw = [[w.lower() for w in cat] for cat in cats]
        self.words = [w for cw in self.cw for w in cw]
        self.cons = [(t, sorted(set(_tvars(t)))) for t in trees]
        self.watch = dict((w, []) for w in self.words)
        for i, (t, vs) in enumerate(self.cons):
            for v in vs:
                self.watch[v].append(i)

    def fresh(self):
        return dict((w, set(range(1, self.n + 1))) for w in self.words)

    @staticmethod
    def _supported(t, vs, v, val, dm):
        others = [u for u in vs if u != v]
        asg = {v: val}

        def rec(i):
            if i == len(others):
                return _ttruth(t, asg)
            for x in dm[others[i]]:
                asg[others[i]] = x
                if rec(i + 1):
                    return True
            return False
        return rec(0)

    def settle(self, dm, dirty):
        n = self.n
        dirty = set(dirty)
        while dirty:
            todo = sorted(set(ci for w in dirty for ci in self.watch[w]))
            dirty = set()
            for ci in todo:
                t, vs = self.cons[ci]
                for v in vs:
                    for val in sorted(dm[v]):
                        if not self._supported(t, vs, v, val, dm):
                            dm[v].discard(val)
                            dirty.add(v)
                    if not dm[v]:
                        return False
            for cw in self.cw:
                for w in cw:
                    if len(dm[w]) == 1:
                        (val,) = tuple(dm[w])
                        for u in cw:
                            if u != w and val in dm[u]:
                                dm[u].discard(val)
                                dirty.add(u)
                                if not dm[u]:
                                    return False
                for hh in range(1, n + 1):
                    who = [w for w in cw if hh in dm[w]]
                    if not who:
                        return False
                    if len(who) == 1 and len(dm[who[0]]) > 1:
                        dm[who[0]] = set([hh])
                        dirty.add(who[0])
        return True

    def solve(self, limit=2):
        """Search branching on the (category, house) cell with the fewest candidate words (scanned from the last)."""
        n, found = self.n, []
        dm0 = self.fresh()
        if not self.settle(dm0, self.words):
            return found

        def rec(dm):
            best, size = None, n + 1
            for cw in reversed(self.cw):
                for hh in range(n, 0, -1):
                    cand = [w for w in cw if hh in dm[w]]
                    if 1 < len(cand) < size:
                        best, size = (hh, cand), len(cand)
            if best is None:
                sol = dict((w, next(iter(dm[w]))) for w in self.words)
                if all(_ttruth(t, sol) for t, _vs in self.cons):
                    found.append(sol)
                return
            hh, cand = best
            for w in reversed(cand):
                if len(found) >= limit:
                    return
                nd = dict((x, set(s)) for x, s in dm.items())
                nd[w] = set([hh])
                if self.settle(nd, [w]):
                    rec(nd)

        rec(dm0)
        return found

    def classify(self):
        """(class, rounds) by the definitions in the docstring, with this class's own propagation; None if broken."""
        dm = self.fresh()
        if not self.settle(dm, self.words):
            return None
        done = lambda d: all(len(s) == 1 for s in d.values())
        if done(dm):
            return "g0", 0
        rounds = 0
        while True:
            removed = []
            for w in self.words:
                if len(dm[w]) > 1:
                    for hh in sorted(dm[w]):
                        t = dict((x, set(s)) for x, s in dm.items())
                        t[w] = set([hh])
                        if not self.settle(t, [w]):
                            removed.append((w, hh))
            if not removed:
                return "g2", rounds
            rounds += 1
            for w, hh in removed:
                dm[w].discard(hh)
            if not self.settle(dm, [w for w, _ in removed]):
                return None
            if done(dm):
                return "g1", rounds


def _to_engine(n, cats, trees):
    idx = dict((w.lower(), ci * n + j) for ci, cat in enumerate(cats) for j, w in enumerate(cat))

    def conv(t):
        k = t[0]
        if k in ("at", "notat"):
            return (k, idx[t[1]], t[2] - 1)
        if k == "par":
            return ("par", idx[t[1]], t[2])
        if k in ("far", "sum"):
            return (k, idx[t[1]], idx[t[2]], t[3])
        if k == "between":
            return (k, idx[t[1]], idx[t[2]], idx[t[3]])
        if k == "count":
            return ("count", idx[t[2][0]], idx[t[2][1]], idx[t[2][2]], idx[t[3]], t[1])
        if k in ("either", "implies"):
            return (k, conv(t[1]), conv(t[2]))
        return (k, idx[t[1]], idx[t[2]])
    return [conv(t) for t in trees]


def _houses_from(n, cats, where):
    return [[w for cat in cats for w in cat if where[w.lower()] == h] for h in range(1, n + 1)]


class _Copies(object):
    """The two generate() runs of the determinism check, in two fresh Python processes (one in order, one reversed)."""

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


_CLASS_TEXT_MAX_LEVEL = 6   # the independent propagation re-derives the search class up to this level


def _check_instance(level, seed, a):
    """Every property of one generated instance except determinism; a list of failure strings."""
    fails = []
    kn = knobs(level)
    tag = "%s L%s s%s" % (NAME, level, seed)
    key, prompt = a["key"], a["prompt"]
    n, cats, trees = _read_text(prompt)
    m = len(cats)
    if (n, m) != (kn["houses"], kn["categories"]):
        fails.append(tag + ": size differs from knobs")
    if len(trees) != a["meta"]["clues"]:
        fails.append(tag + ": clue count differs from meta")
    if sum(1 for t in trees if t[0] == "at") > kn["max_at_clues"]:
        fails.append(tag + ": too many 'is in house' clues")
    for t in trees:
        if t[0] in ("either", "implies") and any(x[0] in ("at", "notat") for x in t[1:]):
            fails.append(tag + ": house-number clue inside E or I")
        if t[0] == "far" and not (2 <= t[3] <= n - 2):
            fails.append(tag + ": far out of range")
        if t[0] == "sum" and not (4 <= t[3] <= 2 * n - 2):
            fails.append(tag + ": sum out of range")
        vs = _tvars(t)
        if len(set(vs)) != len(vs):
            fails.append(tag + ": a clue repeats a value")
        if t[0] in ("either", "implies") and (t[1][0] in ("at", "notat") or t[2][0] in ("at", "notat")):
            fails.append(tag + ": bad E/I part")
    if sum(1 for t in trees if t[0] not in _BASEF) < kn["sigma"] * len(trees) - 1e-9:
        fails.append(tag + ": sigma not met")
    allowed = set(_BASEF) | set(dict(P="par", A="far", S="sum", B="between", C="count", E="either").get(c, "implies")
                                for c in kn["new_classes"] if c != "I") | (set(["implies"]) if "I" in kn["new_classes"] else set())
    if any(t[0] not in allowed for t in trees):
        fails.append(tag + ": a clue class is not allowed at this level")
    csp = _TextCSP(n, cats, trees)
    sols = csp.solve(2)
    if len(sols) != 1:
        fails.append(tag + ": independent solver finds %d solutions" % len(sols))
    elif not check(key, json.dumps(_houses_from(n, cats, sols[0])))[0]:
        fails.append(tag + ": independent solver disagrees with the key")
    eng = _to_engine(n, cats, trees)
    P = _Prop(n, m, eng)
    if len(P.solve(2)) != 1:
        fails.append(tag + ": engine does not find exactly one solution on the text clues")
    undecided = set(a["meta"].get("undecided", []))
    for i in range(len(eng)):
        if i + 1 in undecided:
            continue
        if len(_Prop(n, m, eng[:i] + eng[i + 1:]).solve(2)) < 2:
            fails.append(tag + ": clue %d is not needed" % (i + 1))
            break
    cls, rounds = _classify(P)
    stated = a["meta"]["search_class"]
    if cls != stated and not (stated == "g1r3" and cls == "g1"):
        fails.append(tag + ": meta search_class %s, engine says %s" % (stated, cls))
    if not _class_ok(kn["min_class"], cls, rounds):
        fails.append(tag + ": search class %s below the minimum %s" % (cls, kn["min_class"]))
    if level <= _CLASS_TEXT_MAX_LEVEL:
        ct = csp.classify()
        if ct is None or ct != (cls, rounds):
            fails.append(tag + ": independent propagation says %s, engine %s" % (ct, (cls, rounds)))
    # scoring
    right, q, d = score(key, reference(key))
    if (right, q) != (m, m) or not check(key, reference(key))[0]:
        fails.append(tag + ": reference is not right == Q")
    sh = [list(h) for h in key["houses"]]
    sh[0][0], sh[1][0] = sh[1][0], sh[0][0]
    if score(key, json.dumps(sh))[:2] != (m - 1, m):
        fails.append(tag + ": two values of one category swapped does not score m-1 of m")
    sw = [list(h) for h in key["houses"]]
    sw[0], sw[1] = sw[1], sw[0]
    if score(key, json.dumps(sw))[0] != 0:
        fails.append(tag + ": two houses swapped does not score 0")
    ws = wrong(key)
    if len(ws) < 2:
        fails.append(tag + ": fewer than 2 wrong answers")
    for lab, ans in ws:
        rr, qq, dd = score(key, ans)
        if rr >= qq or check(key, ans)[0] or not 0 <= rr <= qq:
            fails.append(tag + ": wrong answer accepted or out of range (%s)" % lab)
    if any(w[0] == "two whole houses swapped" and score(key, w[1])[0] != 0 for w in ws):
        fails.append(tag + ": house swap scores above 0")
    if score(key, "not json")[0] != 0 or score(key, "[[1]]")[0] != 0:
        fails.append(tag + ": unreadable answer must score 0")
    if any(v.lower() in json.dumps(score(key, "[]")[2]).lower() for v in [x for h in key["houses"] for x in h]):
        fails.append(tag + ": score detail reveals a value")
    if reference(key) in prompt:
        fails.append(tag + ": the answer occurs in the prompt")
    if any(line != line.rstrip() for line in prompt.split("\n")) or any(ord(ch) > 126 for ch in prompt):
        fails.append(tag + ": trailing space or non-ASCII in the prompt")
    if work(key) != n * n * m:
        fails.append(tag + ": work")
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
        while len(texts[u]) + len(errors[u]) < 2:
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


# ================================================================== step 3 tools: g2 measurement and prompt export
def measure_g2(level, tries, first=0):
    """Class tally of `tries` minimal puzzles of the size of `level` (no class requirement; sub-seeds first..first+tries-1
    of a measurement stream). Returns a list of dicts {class, rounds, share_ok}. Used for the g2 note."""
    kn = knobs(level)
    root = R("tier4", EPOCH, NAME, "g2-measure", level)
    out = []
    for i in range(first, first + tries):
        p = _finish(_build(root.child("try", i), level))
        out.append({"i": i, "class": p["class"], "rounds": p["rounds"], "clues": len(p["clues"]),
                    "share_ok": p["share"] >= kn["sigma"] - 1e-9 and p["n_at"] <= kn["max_at_clues"]})
    return out


def export_prompts(outdir, levels=range(1, MAX_LEVEL + 1), seeds=(1, 2, 3)):
    """Full prompts (header included, as a model sees them) of family levels, one file each: L01-s1.txt ..."""
    import ladder
    os.makedirs(outdir, exist_ok=True)
    paths = []
    for lv in levels:
        for sd in seeds:
            inst = generate(lv, sd)
            path = os.path.join(outdir, "L%02d-s%d.txt" % (lv, sd))
            with open(path, "w", encoding="utf-8") as f:
                f.write(ladder.HEADER + inst["prompt"].rstrip("\n") + "\n")
            paths.append(path)
    return paths


def _parse_range(text):
    out = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["measure"]:  # measure LEVEL TRIES [FIRST]
        res = measure_g2(int(args[1]), int(args[2]), int(args[3]) if len(args) > 3 else 0)
        print(json.dumps(res))
        raise SystemExit(0)
    if args[:1] == ["export"]:   # export OUTDIR [levels] [seeds]
        ps = export_prompts(args[1], _parse_range(args[2]) if len(args) > 2 else range(1, MAX_LEVEL + 1),
                            _parse_range(args[3]) if len(args) > 3 else (1, 2, 3))
        print("exported %d prompts to %s" % (len(ps), args[1]))
        raise SystemExit(0)
    lv = _parse_range(args[0]) if args else (1, 2, 3, 4)
    sd = _parse_range(args[1]) if len(args) > 1 else (1, 2)
    f = selfcheck(lv, sd)
    print("selfcheck %s: %s" % (NAME, "OK" if not f else "; ".join(f)))
    raise SystemExit(1 if f else 0)
