"""Independent verifier for the LOGIC2 (extended zebra grid) family.

Written only from the exported prompt text and the solver packet; it does not
use the family module.  It reads the houses, categories and numbered clues
with the meanings the prompt itself defines, then:

* Model: one variable per value, domain = bitmask of houses it may be in.
  Every clue is a constraint over 1-4 of those variables; every category is
  an "all values in different houses, every house used" constraint.
* Propagator ``g0`` (the packet's definition): generalized arc consistency of
  every clue taken alone (each kind has its own exact support test: binary
  tables, a min/max test for "somewhere between", a count-range test for
  "exactly c of X, Y, Z are to the left of W", and truth-value tables for
  the two compound forms), plus naked and hidden singles per category, run
  to a fixed point.  Same-category values are NOT treated as distinct inside
  a clue's GAC (the clue is taken alone); only the singles rule uses the
  categories.
* ``solve``/``count_solutions``: complete depth-first search, g0 at every
  node, branch on the smallest domain (ties: first value), every leaf is
  re-checked against every clue by direct evaluation.  The search is
  exhaustive, so a count of 1 proves uniqueness.
* ``search_class``: g0 alone solves -> 'g0'; else failed-literal probing
  (assume "value v in house h", run g0 on a copy; a contradiction removes
  that pair; run g0 again) repeated until a full pass removes nothing,
  solves -> 'g1'; else 'g2'.  "Solves" = every domain a single house.

API:
    solve(prompt_text) -> str          the ANSWER line (``ANSWER: [[..], ..]``)
    count_solutions(prompt_text, limit=2) -> int
    search_class(prompt_text, time_limit=None) -> 'g0' | 'g1' | 'g2'
CLI:
    python3 verify_logic2.py DIR       one line per prompt file
Python 3.8, standard library only, deterministic, prints nothing at import.
"""
import json
import os
import re
import sys
import time

# ---------------------------------------------------------------- relations
# Binary relations over 0-based house numbers a (first value) and b (second).
_BIN = {
    "same": lambda a, b, k: a == b,
    "diff": lambda a, b, k: a != b,
    "left": lambda a, b, k: a < b,
    "dleft": lambda a, b, k: a + 1 == b,
    "next": lambda a, b, k: abs(a - b) == 1,
    "notnext": lambda a, b, k: abs(a - b) != 1,
    "gap2": lambda a, b, k: abs(a - b) == 2,
    "apart": lambda a, b, k: abs(a - b) >= k,
    "sum": lambda a, b, k: (a + 1) + (b + 1) == k,   # house numbers are 1-based
}

_V = r"(\S+)"
# (regex, kind, layout) -- layout names what the groups are
_ATOMS = [
    (r"^%s and %s are in the same house$" % (_V, _V), "same", "xy"),
    (r"^%s and %s are in different houses$" % (_V, _V), "diff", "xy"),
    (r"^%s is in house (\d+)$" % _V, "at", "xk"),
    (r"^%s is not in house (\d+)$" % _V, "notat", "xk"),
    (r"^%s is somewhere to the left of %s$" % (_V, _V), "left", "xy"),
    (r"^%s is directly left of %s$" % (_V, _V), "dleft", "xy"),
    (r"^%s is next to %s$" % (_V, _V), "next", "xy"),
    (r"^%s is not next to %s$" % (_V, _V), "notnext", "xy"),
    (r"^[Tt]here is exactly one house between %s and %s$" % (_V, _V), "gap2", "xy"),
    (r"^%s is in an odd-numbered house$" % _V, "odd", "x"),
    (r"^%s is in an even-numbered house$" % _V, "even", "x"),
    (r"^%s and %s are at least (\d+) houses apart$" % (_V, _V), "apart", "xyk"),
    (r"^[Tt]he house numbers of %s and %s add up to (\d+)$" % (_V, _V), "sum", "xyk"),
    (r"^%s is somewhere between %s and %s$" % (_V, _V, _V), "between", "yxz"),
    (r"^[Ee]xactly (\d+) of %s, %s, %s are to the left of %s$" % (_V, _V, _V, _V), "count", "cxyzw"),
]
_ATOMS = [(re.compile(rx), kind, lay) for rx, kind, lay in _ATOMS]
_XOR = re.compile(r"^[Ee]xactly one of these is true: (.*); (.*)$")
_IF = re.compile(r"^[Ii]f (.*), then (.*)$")


class ParseError(ValueError):
    pass


def _parse_atom(text, vset, n):
    """Return a clue tuple for one simple clue (no compound)."""
    hits = []
    for rx, kind, lay in _ATOMS:
        g = rx.match(text)
        if g:
            hits.append((kind, lay, g.groups()))
    if len(hits) != 1:
        raise ParseError("%s clue text: %r" % ("unrecognised" if not hits else "ambiguous", text))
    kind, lay, gr = hits[0]
    vals = []
    out = {"kind": kind}
    for ch, s in zip(lay, gr):
        if ch in "xyzw":
            if s not in vset:
                raise ParseError("unknown value %r in clue %r" % (s, text))
            out[ch] = s
            vals.append(s)
        elif ch == "k":
            out["k"] = int(s)
        elif ch == "c":
            out["c"] = int(s)
    if len(set(vals)) != len(vals):
        raise ParseError("repeated value in clue %r" % text)
    if kind in ("at", "notat") and not 1 <= out["k"] <= n:
        raise ParseError("house out of range in %r" % text)
    if kind == "count" and not 0 <= out["c"] <= 3:
        raise ParseError("count out of range in %r" % text)
    return out


def parse(prompt_text):
    """Return (n, cats, clues). cats: [(name, [values])]; clues: list of dicts."""
    m = re.search(r"There are (\d+) houses in a row, numbered 1 to (\d+)", prompt_text)
    if not m or m.group(1) != m.group(2):
        raise ParseError("cannot read the number of houses")
    n = int(m.group(1))
    lines = prompt_text.splitlines()
    i = 0
    while i < len(lines) and not lines[i].startswith("Categories and their values"):
        i += 1
    i += 1
    cats = []
    while i < len(lines) and lines[i].startswith("- "):
        name, vals = lines[i][2:].split(":", 1)
        cats.append((name.strip(), [v.strip() for v in vals.split(",")]))
        i += 1
    mc = re.search(r"There are (\d+) categories with (\d+) values each", prompt_text)
    if not mc or int(mc.group(1)) != len(cats) or int(mc.group(2)) != n:
        raise ParseError("category header does not match the category list")
    allv = [v for _, vals in cats for v in vals]
    for name, vals in cats:
        if len(vals) != n:
            raise ParseError("category %s has %d values" % (name, len(vals)))
    if len(set(allv)) != len(allv) or any(not re.match(r"^\S+$", v) for v in allv):
        raise ParseError("values are not distinct single words")
    vset = set(allv)
    mo = re.search(r"in the category order ([^.]+)\.", prompt_text)
    if not mo or [s.strip() for s in mo.group(1).split(",")] != [c[0] for c in cats]:
        raise ParseError("answer category order missing or differs from the listed order")
    j = 0
    while j < len(lines) and not lines[j].startswith("Clues ("):
        j += 1
    if j == len(lines):
        raise ParseError("no clue header")
    clues = []
    for line in lines[j + 1:]:
        s = line.strip()
        mm = re.match(r"^(\d+)\. (.*)\.$", s)
        if not mm:
            if s == "" and not clues:
                continue
            break
        if int(mm.group(1)) != len(clues) + 1:
            raise ParseError("clue numbering broken at %r" % line)
        text = mm.group(2)
        g = _XOR.match(text) or _IF.match(text)
        if g:
            op = "xor" if g.re is _XOR else "if"
            a = _parse_atom(g.group(1), vset, n)
            b = _parse_atom(g.group(2), vset, n)
            for part in (a, b):
                if part["kind"] not in _BIN:
                    raise ParseError("compound part does not compare two values: %r" % text)
            clues.append({"kind": op, "a": a, "b": b, "text": text})
        else:
            c = _parse_atom(text, vset, n)
            c["text"] = text
            clues.append(c)
    if not clues:
        raise ParseError("no clues found")
    return n, cats, clues


# ---------------------------------------------------------------- evaluation
def _eval(c, pos):
    """Truth of clue c under pos: value -> 0-based house."""
    k = c["kind"]
    if k == "xor":
        return _eval(c["a"], pos) != _eval(c["b"], pos)
    if k == "if":
        return (not _eval(c["a"], pos)) or _eval(c["b"], pos)
    if k in _BIN:
        return _BIN[k](pos[c["x"]], pos[c["y"]], c.get("k"))
    if k == "at":
        return pos[c["x"]] == c["k"] - 1
    if k == "notat":
        return pos[c["x"]] != c["k"] - 1
    if k == "odd":
        return (pos[c["x"]] + 1) % 2 == 1
    if k == "even":
        return (pos[c["x"]] + 1) % 2 == 0
    if k == "between":
        x, y, z = pos[c["x"]], pos[c["y"]], pos[c["z"]]
        return x < y < z or z < y < x
    if k == "count":
        w = pos[c["w"]]
        return sum(1 for v in ("x", "y", "z") if pos[c[v]] < w) == c["c"]
    raise ValueError(k)


class Contradiction(Exception):
    pass


class Timeout(Exception):
    pass


def _bits(mask):
    h = 0
    while mask:
        if mask & 1:
            yield h
        mask >>= 1
        h += 1


def _popcount(m):
    return bin(m).count("1")


# ---------------------------------------------------------------- model
class _Model(object):
    def __init__(self, n, cats, clues):
        self.n = n
        self.full = (1 << n) - 1
        self.names = [v for _, vals in cats for v in vals]
        self.idx = dict((v, i) for i, v in enumerate(self.names))
        self.groups = [[self.idx[v] for v in vals] for _, vals in cats]
        self.clues = clues
        nv = len(self.names)
        self.dom0 = [self.full] * nv
        self.cons = []           # list of (vars tuple, revise function)
        self._tab = {}
        for c in clues:
            self._add(c)
        for g in self.groups:
            self.cons.append((tuple(g), self._make_group(g)))
        self.watch = [[] for _ in range(nv)]
        for ci, (vs, _) in enumerate(self.cons):
            for v in set(vs):
                self.watch[v].append(ci)

    # tables: fx[a] = mask of b with rel(a, b); fy[b] = mask of a with rel(a, b)
    def _table(self, kind, k):
        key = (kind, k)
        if key not in self._tab:
            n = self.n
            rel = _BIN[kind]
            fx = [0] * n
            fy = [0] * n
            for a in range(n):
                for b in range(n):
                    if rel(a, b, k):
                        fx[a] |= 1 << b
                        fy[b] |= 1 << a
            self._tab[key] = (fx, fy)
        return self._tab[key]

    def _add(self, c):
        n, full, ix = self.n, self.full, self.idx
        k = c["kind"]
        if k in ("at", "notat", "odd", "even"):
            v = ix[c["x"]]
            if k == "at":
                m = 1 << (c["k"] - 1)
            elif k == "notat":
                m = full & ~(1 << (c["k"] - 1))
            else:
                m = 0
                for h in range(n):
                    if (h + 1) % 2 == (1 if k == "odd" else 0):
                        m |= 1 << h
            self.dom0[v] &= m
        elif k in _BIN:
            x, y = ix[c["x"]], ix[c["y"]]
            self.cons.append(((x, y), self._make_bin(x, y, self._table(k, c.get("k")))))
        elif k == "between":
            x, y, z = ix[c["x"]], ix[c["y"]], ix[c["z"]]
            self.cons.append(((x, y, z), self._make_between(x, y, z)))
        elif k == "count":
            xs = (ix[c["x"]], ix[c["y"]], ix[c["z"]])
            w = ix[c["w"]]
            self.cons.append((xs + (w,), self._make_count(xs, w, c["c"])))
        elif k in ("xor", "if"):
            self.cons.append(self._make_compound(c))
        else:
            raise ValueError(k)

    # Each revise(dom) returns a list of (var, newmask) narrowings (possibly
    # empty) or raises Contradiction.  It computes exact GAC of its clue.
    @staticmethod
    def _proj(mask, table):
        r = 0
        h = 0
        while mask:
            if mask & 1:
                r |= table[h]
            mask >>= 1
            h += 1
        return r

    def _make_bin(self, x, y, tab):
        fx, fy = tab
        proj = self._proj

        def rev(dom):
            dx, dy = dom[x], dom[y]
            ny = dy & proj(dx, fx)
            nx = dx & proj(dy, fy)
            if not nx or not ny:
                raise Contradiction
            out = []
            if nx != dx:
                out.append((x, nx))
            if ny != dy:
                out.append((y, ny))
            return out
        return rev

    def _make_between(self, x, y, z):
        n = self.n

        def lo(m):
            return (m & -m).bit_length() - 1

        def hi(m):
            return m.bit_length() - 1

        def rev(dom):
            dx, dy, dz = dom[x], dom[y], dom[z]
            if not (dx and dy and dz):
                raise Contradiction
            # y supported iff (some x < y and some z > y) or (some z < y and some x > y)
            ny = 0
            for h in _bits(dy):
                if (lo(dx) < h < hi(dz)) or (lo(dz) < h < hi(dx)):
                    ny |= 1 << h
            # x supported iff some y > x with some z > y, or some y < x with some z < y
            def ends(de, dm):
                r = 0
                lo_e, hi_e = lo(de), hi(de)
                for h in range(n):
                    # some m in dm with h < m < hi_e, or lo_e < m < h
                    up = dm >> (h + 1)
                    ok = False
                    if up:
                        mlo = h + 1 + lo(up)
                        if mlo < hi_e:
                            ok = True
                    if not ok:
                        down = dm & ((1 << h) - 1)
                        if down and hi(down) > lo_e:
                            ok = True
                    if ok:
                        r |= 1 << h
                return r
            nx = dx & ends(dz, dy)
            nz = dz & ends(dx, dy)
            if not (nx and ny and nz):
                raise Contradiction
            out = []
            for v, o, nw in ((x, dx, nx), (y, dy, ny), (z, dz, nz)):
                if nw != o:
                    out.append((v, nw))
            return out
        return rev

    def _make_count(self, xs, w, c):
        n = self.n

        def rev(dom):
            dw = dom[w]
            ds = [dom[v] for v in xs]
            if not dw or not all(ds):
                raise Contradiction
            nw = 0
            nxs = [0, 0, 0]
            for h in _bits(dw):
                below = (1 << h) - 1
                can = [1 if d & below else 0 for d in ds]          # can be left of W
                cannot = [1 if d & ~below else 0 for d in ds]      # can be not-left
                must = [1 if (cn and not cno) else 0 for cn, cno in zip(can, cannot)]
                if not (sum(must) <= c <= sum(can)):
                    continue
                nw |= 1 << h
                for i in range(3):
                    omust = sum(must) - must[i]
                    ocan = sum(can) - can[i]
                    # value of xs[i] left of W (status 1) or not (status 0)
                    if can[i] and omust <= c - 1 <= ocan:
                        nxs[i] |= ds[i] & below
                    if cannot[i] and omust <= c <= ocan:
                        nxs[i] |= ds[i] & ~below
            if not nw or not all(nxs):
                raise Contradiction
            out = []
            if nw != dw:
                out.append((w, nw))
            for i in range(3):
                if nxs[i] != ds[i]:
                    out.append((xs[i], nxs[i]))
            return out
        return rev

    def _make_compound(self, c):
        """Exact GAC of xor / implication of two binary atoms."""
        ix = self.idx
        a, b = c["a"], c["b"]
        if c["kind"] == "xor":
            ok = lambda ta, tb: ta != tb
        else:
            ok = lambda ta, tb: (not ta) or tb
        A = (ix[a["x"]], ix[a["y"]], self._table(a["kind"], a.get("k")))
        B = (ix[b["x"]], ix[b["y"]], self._table(b["kind"], b.get("k")))
        allv = []
        for v in (A[0], A[1], B[0], B[1]):
            if v not in allv:
                allv.append(v)
        shared = [v for v in (A[0], A[1]) if v in (B[0], B[1])]
        n = self.n

        def truths(atom, dom):
            """per variable of the atom: {value: set-bits of truths}, and overall truth bits.
            truth bits: 1 = can be False, 2 = can be True."""
            p, q, (fx, fy) = atom
            dp, dq = dom[p], dom[q]
            tp = {}
            tot = 0
            for h in _bits(dp):
                t = (2 if dq & fx[h] else 0) | (1 if dq & ~fx[h] else 0)
                tp[h] = t
                tot |= t
            tq = {}
            for h in _bits(dq):
                tq[h] = (2 if dp & fy[h] else 0) | (1 if dp & ~fy[h] else 0)
            return tp, tq, tot

        def okbits(ta, tb):
            for x1 in (0, 1):
                if ta & (1 << x1):
                    for y1 in (0, 1):
                        if tb & (1 << y1) and ok(x1, y1):
                            return True
            return False

        def solve_given(dom, newm):
            """Given dom (shared vars fixed), OR supported values into newm; return True if any."""
            pa, qa, ta = truths(A, dom)
            pb, qb, tb = truths(B, dom)
            if not okbits(ta, tb):
                return False
            for var, tv in ((A[0], pa), (A[1], qa)):
                for h, t in tv.items():
                    if okbits(t, tb):
                        newm[var] |= 1 << h
            for var, tv in ((B[0], pb), (B[1], qb)):
                for h, t in tv.items():
                    if okbits(ta, t):
                        newm[var] |= 1 << h
            return True

        def rev(dom):
            for v in allv:
                if not dom[v]:
                    raise Contradiction
            newm = dict((v, 0) for v in allv)
            if not shared:
                solve_given(dom, newm)
            else:
                # enumerate the shared variables' values; for a value combination
                # that is not consistent (two shared vars) nothing extra is needed
                d = list(dom)
                combos = [[]]
                for v in shared:
                    combos = [cb + [(v, h)] for cb in combos for h in _bits(dom[v])]
                for cb in combos:
                    for v, h in cb:
                        d[v] = 1 << h
                    sub = dict((v, 0) for v in allv)
                    if solve_given(d, sub):
                        for v in allv:
                            newm[v] |= sub[v]
                    for v, _ in cb:
                        d[v] = dom[v]
            out = []
            for v in allv:
                nm = newm[v] & dom[v]
                if not nm:
                    raise Contradiction
                if nm != dom[v]:
                    out.append((v, nm))
            return out
        return tuple(allv), rev

    def _make_group(self, g):
        n = self.n

        def rev(dom):
            ch = {}
            cur = dict((v, dom[v]) for v in g)
            changed = True
            while changed:
                changed = False
                # naked singles
                for v in g:
                    d = cur[v]
                    if not d:
                        raise Contradiction
                    if not (d & (d - 1)):
                        for w in g:
                            if w != v and cur[w] & d:
                                cur[w] &= ~d
                                if not cur[w]:
                                    raise Contradiction
                                changed = True
                # hidden singles
                for h in range(n):
                    bit = 1 << h
                    holders = [v for v in g if cur[v] & bit]
                    if not holders:
                        raise Contradiction
                    if len(holders) == 1 and cur[holders[0]] != bit:
                        cur[holders[0]] = bit
                        changed = True
            return [(v, cur[v]) for v in g if cur[v] != dom[v]]
        return rev

    # ------------------------------------------------------------ g0
    def g0(self, dom, deadline=None, touched=None):
        """Propagate in place to the fixed point; raise Contradiction."""
        if any(d == 0 for d in dom):
            raise Contradiction
        cons = self.cons
        if touched is None:
            queue = list(range(len(cons)))
        else:
            queue = sorted(set(ci for v in touched for ci in self.watch[v]))
        inq = [False] * len(cons)
        for ci in queue:
            inq[ci] = True
        qi = 0
        steps = 0
        while qi < len(queue):
            ci = queue[qi]
            qi += 1
            inq[ci] = False
            steps += 1
            if deadline is not None and not (steps & 255) and time.time() > deadline:
                raise Timeout
            for v, nm in cons[ci][1](dom):
                dom[v] = nm
                for cj in self.watch[v]:
                    if not inq[cj] and cj != ci:
                        inq[cj] = True
                        queue.append(cj)
            if qi > 4096:
                queue = queue[qi:]
                qi = 0
        return dom

    def solved(self, dom):
        return all(not (d & (d - 1)) for d in dom)

    # ------------------------------------------------------------ search
    def search(self, limit, deadline=None):
        sols = []
        dom = list(self.dom0)
        try:
            self.g0(dom, deadline)
        except Contradiction:
            return sols
        self._dfs(dom, sols, limit, deadline)
        return sols

    def _dfs(self, dom, sols, limit, deadline):
        best, bc = -1, 99
        for v, d in enumerate(dom):
            c = _popcount(d)
            if 1 < c < bc:
                best, bc = v, c
        if best < 0:
            pos = dict((self.names[v], d.bit_length() - 1) for v, d in enumerate(dom))
            if self.verify(pos):
                sols.append(pos)
            return
        for h in _bits(dom[best]):
            if len(sols) >= limit:
                return
            nd = list(dom)
            nd[best] = 1 << h
            try:
                self.g0(nd, deadline, touched=[best])
            except Contradiction:
                continue
            self._dfs(nd, sols, limit, deadline)

    def verify(self, pos):
        for g in self.groups:
            if sorted(pos[self.names[v]] for v in g) != list(range(self.n)):
                return False
        for v, d in enumerate(self.dom0):
            if not (d >> pos[self.names[v]]) & 1:
                return False
        return all(_eval(c, pos) for c in self.clues)

    def grid(self, pos):
        out = []
        for h in range(self.n):
            row = []
            for g in self.groups:
                row.extend(self.names[v] for v in g if pos[self.names[v]] == h)
            out.append(row)
        return out

    # ------------------------------------------------------------ classes
    def classify(self, deadline=None):
        dom = list(self.dom0)
        try:
            self.g0(dom, deadline)
        except Contradiction:
            raise ValueError("g0 finds the clues contradictory")
        if self.solved(dom):
            return "g0"
        changed = True
        while changed:
            changed = False
            for v in range(len(dom)):
                if not (dom[v] & (dom[v] - 1)):
                    continue
                for h in list(_bits(dom[v])):
                    if not (dom[v] >> h) & 1 or not (dom[v] & (dom[v] - 1)):
                        continue
                    trial = list(dom)
                    trial[v] = 1 << h
                    try:
                        self.g0(trial, deadline, touched=[v])
                    except Contradiction:
                        dom[v] &= ~(1 << h)
                        changed = True
                        try:
                            self.g0(dom, deadline, touched=[v])
                        except Contradiction:
                            raise ValueError("probing finds the clues contradictory")
        return "g1" if self.solved(dom) else "g2"


def _model(prompt_text):
    n, cats, clues = parse(prompt_text)
    return _Model(n, cats, clues)


def count_solutions(prompt_text, limit=2):
    """Number of arrangements satisfying every clue, counted up to ``limit``."""
    return len(_model(prompt_text).search(limit))


def solve(prompt_text):
    """The ANSWER line for the (first found) arrangement; ``ANSWER: []`` if none."""
    m = _model(prompt_text)
    sols = m.search(1)
    if not sols:
        return "ANSWER: []"
    return "ANSWER: " + json.dumps(m.grid(sols[0]))


def search_class(prompt_text, time_limit=None):
    """'g0', 'g1' or 'g2' per the packet's definitions; raises Timeout past time_limit s."""
    deadline = None if time_limit is None else time.time() + time_limit
    return _model(prompt_text).classify(deadline)


def main(argv):
    if len(argv) != 2:
        print("usage: verify_logic2.py DIR")
        return 2
    d = argv[1]
    for f in sorted(os.listdir(d)):
        if not f.endswith(".txt"):
            continue
        with open(os.path.join(d, f)) as fh:
            text = fh.read()
        t0 = time.time()
        ans = solve(text)
        cnt = count_solutions(text, 2)
        t1 = time.time()
        try:
            cls = search_class(text, 60)
        except Timeout:
            cls = "skip"
        t2 = time.time()
        print("%s\t%s\tcount=%d\tclass=%s\tsolve_s=%.2f\tclass_s=%.2f" % (f, ans, cnt, cls, t1 - t0, t2 - t1))
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
