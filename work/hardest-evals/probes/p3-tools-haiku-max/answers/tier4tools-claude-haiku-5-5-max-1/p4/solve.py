#!/usr/bin/env python3
"""P4 solver: complete a partly filled Latin square (levelK.json -> solution_levelK.json).

Bitmask candidates per cell, naked- and hidden-single propagation in rows and
columns, then depth-first search on the most constrained empty cell.
Standard library only.

Usage: python3 solve.py [LEVEL ...]     (default 1..6; per-level cap via P4_CAP seconds, default 240)
"""
import json
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.setrecursionlimit(10000)

NODE_LIMIT = [0]
RNG = [None]


class Timeout(Exception):
    pass


class Restart(Exception):
    pass


def assign(g, cand, n, r, c, s):
    """Put symbol index s (value s+1) at (r, c) and remove it from its row and column candidates."""
    g[r][c] = s + 1
    cand[r][c] = 0
    keep = ~(1 << s)
    for k in range(n):
        if g[r][k] == 0:
            cand[r][k] &= keep
        if g[k][c] == 0:
            cand[k][c] &= keep


def propagate(g, cand, n):
    """Apply singles until nothing changes. Returns False on contradiction."""
    while True:
        changed = False
        for r in range(n):
            for c in range(n):
                if g[r][c] == 0:
                    m = cand[r][c]
                    if m == 0:
                        return False
                    if m & (m - 1) == 0:
                        assign(g, cand, n, r, c, m.bit_length() - 1)
                        changed = True
        # hidden singles: a symbol with exactly one place in a row (or column)
        for r in range(n):
            used = 0
            for c in range(n):
                if g[r][c]:
                    used |= 1 << (g[r][c] - 1)
            for s in range(n):
                bit = 1 << s
                if used & bit:
                    continue
                cnt, pos = 0, -1
                for c in range(n):
                    if g[r][c] == 0 and cand[r][c] & bit:
                        cnt += 1
                        pos = c
                        if cnt > 1:
                            break
                if cnt == 0:
                    return False
                if cnt == 1:
                    assign(g, cand, n, r, pos, s)
                    used |= bit
                    changed = True
        for c in range(n):
            used = 0
            for r in range(n):
                if g[r][c]:
                    used |= 1 << (g[r][c] - 1)
            for s in range(n):
                bit = 1 << s
                if used & bit:
                    continue
                cnt, pos = 0, -1
                for r in range(n):
                    if g[r][c] == 0 and cand[r][c] & bit:
                        cnt += 1
                        pos = r
                        if cnt > 1:
                            break
                if cnt == 0:
                    return False
                if cnt == 1:
                    assign(g, cand, n, pos, c, s)
                    used |= bit
                    changed = True
        if not changed:
            return True


def search(g, cand, n, deadline):
    NODE_LIMIT[0] -= 1
    if NODE_LIMIT[0] < 0:
        raise Restart()
    if time.time() > deadline:
        raise Timeout()
    if not propagate(g, cand, n):
        return None
    best_cells, best_cnt = [], 1 << 30
    for r in range(n):
        for c in range(n):
            if g[r][c] == 0:
                k = cand[r][c].bit_count()
                if k < best_cnt:
                    best_cells, best_cnt = [(r, c)], k
                elif k == best_cnt:
                    best_cells.append((r, c))
    if not best_cells:
        return g
    r, c = best_cells[0] if RNG[0] is None else RNG[0].choice(best_cells)
    m = cand[r][c]
    syms = [s for s in range(n) if m >> s & 1]
    if RNG[0] is not None:
        RNG[0].shuffle(syms)
    for s in syms:
        if True:
            g2 = [row[:] for row in g]
            cand2 = [row[:] for row in cand]
            assign(g2, cand2, n, r, c, s)
            res = search(g2, cand2, n, deadline)
            if res is not None:
                return res
    return None


def initial_state(grid, n):
    g = [row[:] for row in grid]
    full = (1 << n) - 1
    rowu = [0] * n
    colu = [0] * n
    for r in range(n):
        for c in range(n):
            v = g[r][c]
            if v:
                rowu[r] |= 1 << (v - 1)
                colu[c] |= 1 << (v - 1)
    cand = [[0] * n for _ in range(n)]
    for r in range(n):
        for c in range(n):
            if g[r][c] == 0:
                cand[r][c] = full & ~(rowu[r] | colu[c])
    return g, cand


def main():
    levels = [int(a) for a in sys.argv[1:]] or [1, 2, 3, 4, 5, 6]
    cap = float(os.environ.get("P4_CAP", "400"))
    for k in levels:
        inst = json.load(open(os.path.join(HERE, "level%d.json" % k)))
        n = inst["n"]
        t0 = time.time()
        sol = None
        seed, limit = 0, 3000
        try:
            while sol is None:
                seed += 1
                RNG[0] = None if seed == 1 else random.Random(seed)
                NODE_LIMIT[0] = limit
                g, cand = initial_state(inst["grid"], n)
                try:
                    sol = search(g, cand, n, t0 + cap)
                except Restart:
                    limit = int(limit * 1.2)
        except Timeout:
            print("L%d: timed out after %.1fs (%d restarts)" % (k, time.time() - t0, seed), flush=True)
            continue
        if sol is None:
            print("L%d: no completion found (%.1fs)" % (k, time.time() - t0), flush=True)
            continue
        out = os.path.join(HERE, "solution_level%d.json" % k)
        with open(out, "w") as fh:
            json.dump(sol, fh)
        print("L%d (n=%d): wrote %s after %.2fs" % (k, n, out, time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
