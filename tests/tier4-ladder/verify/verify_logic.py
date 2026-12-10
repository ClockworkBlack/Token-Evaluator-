"""Independent verifier for the LOGIC (zebra grid) family.

Written only from the prompt text printed by ``ladder.py show``; it does not
use the family module.  It parses the houses, categories and clues, solves
with bitmask domains + arc propagation + all-different reasoning + DFS, and
counts solutions (up to a limit) to confirm uniqueness.

API:
    solve(prompt_text) -> str           full reply ending with the ANSWER line
    count_solutions(prompt_text, limit=2) -> int
Python 3.8, standard library only, deterministic, prints nothing at import.
"""
import json
import re

_CLUE_FORMS = [
    (re.compile(r"^(\S+) and (\S+) are in the same house$"), "same"),
    (re.compile(r"^(\S+) and (\S+) are in different houses$"), "diff"),
    (re.compile(r"^(\S+) is in house (\d+)$"), "at"),
    (re.compile(r"^(\S+) is not in house (\d+)$"), "notat"),
    (re.compile(r"^(\S+) is somewhere to the left of (\S+)$"), "left"),
    (re.compile(r"^(\S+) is directly left of (\S+)$"), "dleft"),
    (re.compile(r"^(\S+) is next to (\S+)$"), "next"),
    (re.compile(r"^(\S+) is not next to (\S+)$"), "notnext"),
    (re.compile(r"^[Tt]here is exactly one house between (\S+) and (\S+)$"), "gap2"),
]

_REL = {
    "same": lambda a, b: a == b,
    "diff": lambda a, b: a != b,
    "left": lambda a, b: a < b,
    "dleft": lambda a, b: a + 1 == b,
    "next": lambda a, b: abs(a - b) == 1,
    "notnext": lambda a, b: abs(a - b) != 1,
    "gap2": lambda a, b: abs(a - b) == 2,
}


def parse(prompt_text):
    """Return (n, cats, clues). cats: list of (name, [values]); clues: list of tuples."""
    m = re.search(r"There are (\d+) houses in a row, numbered 1 to (\d+)", prompt_text)
    if not m or m.group(1) != m.group(2):
        raise ValueError("cannot read the number of houses")
    n = int(m.group(1))
    lines = prompt_text.splitlines()
    cats = []
    i = 0
    while i < len(lines) and not lines[i].startswith("Categories and their values"):
        i += 1
    i += 1
    while i < len(lines) and lines[i].startswith("- "):
        name, vals = lines[i][2:].split(":", 1)
        cats.append((name.strip(), [v.strip() for v in vals.split(",")]))
        i += 1
    mc = re.search(r"There are (\d+) categories with (\d+) values each", prompt_text)
    if not mc or int(mc.group(1)) != len(cats) or int(mc.group(2)) != n:
        raise ValueError("category header does not match the category list")
    for name, vals in cats:
        if len(vals) != n:
            raise ValueError("category %s has %d values" % (name, len(vals)))
    allv = [v for _, vals in cats for v in vals]
    if len(set(allv)) != len(allv):
        raise ValueError("values are not distinct words")
    vset = set(allv)
    # category order stated for the answer
    mo = re.search(r"in the category order ([^.]+)\.", prompt_text)
    if mo:
        order = [s.strip() for s in mo.group(1).split(",")]
        if order != [c[0] for c in cats]:
            raise ValueError("answer category order differs from the listed order")
    # clues
    j = 0
    while j < len(lines) and not lines[j].startswith("Clues ("):
        j += 1
    clues = []
    for line in lines[j + 1:]:
        mm = re.match(r"^(\d+)\. (.*)\.$", line.strip())
        if not mm:
            if line.strip() == "":
                if clues:
                    break
                continue
            break
        text = mm.group(2)
        for rx, kind in _CLUE_FORMS:
            g = rx.match(text)
            if g:
                a, b = g.group(1), g.group(2)
                if a not in vset:
                    raise ValueError("unknown value in clue: %r" % line)
                if kind in ("at", "notat"):
                    k = int(b)
                    if not 1 <= k <= n:
                        raise ValueError("house out of range: %r" % line)
                    clues.append((kind, a, k - 1))
                else:
                    if b not in vset:
                        raise ValueError("unknown value in clue: %r" % line)
                    clues.append((kind, a, b))
                break
        else:
            raise ValueError("unrecognised clue: %r" % line)
    if not clues:
        raise ValueError("no clues found")
    return n, cats, clues


class _Solver(object):
    def __init__(self, n, cats, clues):
        self.n = n
        self.cats = cats
        self.full = (1 << n) - 1
        names = [v for _, vals in cats for v in vals]
        self.idx = dict((v, i) for i, v in enumerate(names))
        self.names = names
        self.groups = [[self.idx[v] for v in vals] for _, vals in cats]
        self.group_of = {}
        for gi, g in enumerate(self.groups):
            for v in g:
                self.group_of[v] = gi
        dom = [self.full] * len(names)
        self.bin = []  # (x, y, rel)
        self.adj = [[] for _ in names]
        for c in clues:
            if c[0] == "at":
                dom[self.idx[c[1]]] &= 1 << c[2]
            elif c[0] == "notat":
                dom[self.idx[c[1]]] &= ~(1 << c[2]) & self.full
            else:
                x, y = self.idx[c[1]], self.idx[c[2]]
                rel = _REL[c[0]]
                k = len(self.bin)
                self.bin.append((x, y, rel))
                self.adj[x].append(k)
                self.adj[y].append(k)
        self.dom0 = dom
        # precompute support masks: sup[k][0][a] = mask of b allowed for y given x=a
        self.sup = []
        for x, y, rel in self.bin:
            fx = [0] * n
            fy = [0] * n
            for a in range(n):
                for b in range(n):
                    if rel(a, b):
                        fx[a] |= 1 << b
                        fy[b] |= 1 << a
            self.sup.append((fx, fy))

    def _project(self, mask, table):
        r = 0
        a = 0
        while mask:
            if mask & 1:
                r |= table[a]
            mask >>= 1
            a += 1
        return r

    def propagate(self, dom):
        n = self.n
        changed = True
        while changed:
            changed = False
            for k, (x, y, _) in enumerate(self.bin):
                fx, fy = self.sup[k]
                ny = dom[y] & self._project(dom[x], fx)
                if ny != dom[y]:
                    if not ny:
                        return False
                    dom[y] = ny
                    changed = True
                nx = dom[x] & self._project(dom[y], fy)
                if nx != dom[x]:
                    if not nx:
                        return False
                    dom[x] = nx
                    changed = True
            for g in self.groups:
                # naked singles
                for v in g:
                    d = dom[v]
                    if d and not (d & (d - 1)):
                        for w in g:
                            if w != v and dom[w] & d:
                                dom[w] &= ~d
                                if not dom[w]:
                                    return False
                                changed = True
                # hidden singles
                for h in range(n):
                    bit = 1 << h
                    holders = [v for v in g if dom[v] & bit]
                    if not holders:
                        return False
                    if len(holders) == 1 and dom[holders[0]] != bit:
                        dom[holders[0]] = bit
                        changed = True
        return True

    def search(self, limit):
        sols = []
        dom = list(self.dom0)
        if any(d == 0 for d in dom):
            return sols
        self._dfs(dom, sols, limit)
        return sols

    def _dfs(self, dom, sols, limit):
        if not self.propagate(dom):
            return
        best = -1
        bc = 99
        for v, d in enumerate(dom):
            c = bin(d).count("1")
            if c > 1 and c < bc:
                bc = c
                best = v
        if best < 0:
            pos = [d.bit_length() - 1 for d in dom]
            if self.verify(pos):
                sols.append(pos)
            return
        d = dom[best]
        h = 0
        while d and len(sols) < limit:
            if d & 1:
                nd = list(dom)
                nd[best] = 1 << h
                self._dfs(nd, sols, limit)
            d >>= 1
            h += 1

    def verify(self, pos):
        for g in self.groups:
            if sorted(pos[v] for v in g) != list(range(self.n)):
                return False
        for v, d in enumerate(self.dom0):
            if not (d >> pos[v]) & 1:
                return False
        for x, y, rel in self.bin:
            if not rel(pos[x], pos[y]):
                return False
        return True

    def grid(self, pos):
        out = []
        for h in range(self.n):
            row = []
            for g in self.groups:
                for v in g:
                    if pos[v] == h:
                        row.append(self.names[v])
            out.append(row)
        return out


def _solutions(prompt_text, limit):
    n, cats, clues = parse(prompt_text)
    s = _Solver(n, cats, clues)
    return s, s.search(limit)


def count_solutions(prompt_text, limit=2):
    """Number of arrangements satisfying every clue, counted up to ``limit``."""
    return len(_solutions(prompt_text, limit)[1])


def solve(prompt_text):
    s, sols = _solutions(prompt_text, 2)
    if not sols:
        return "No arrangement satisfies all clues.\nANSWER: []"
    grid = s.grid(sols[0])
    note = "unique" if len(sols) == 1 else "NOT unique (at least 2 solutions)"
    lines = ["Solved by propagation and search; solution is %s." % note]
    for h, row in enumerate(grid):
        lines.append("House %d: %s" % (h + 1, ", ".join(row)))
    lines.append("ANSWER: " + json.dumps(grid))
    return "\n".join(lines)
