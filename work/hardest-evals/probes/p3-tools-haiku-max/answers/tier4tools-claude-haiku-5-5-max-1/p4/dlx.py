#!/usr/bin/env python3
"""P4 Latin square completion by Algorithm X (exact cover, dict-of-sets, min-size column first).

Items: cell (r,c), row-symbol (r,s), column-symbol (c,s), each must be covered exactly once.
An option is a (cell, symbol) choice; givens leave a single option. Standard library only.

Usage: python3 dlx.py LEVEL [...]     (env P4_CAP seconds per level, default 400)
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.setrecursionlimit(20000)


class Timeout(Exception):
    pass


def solve(n, grid, deadline, seed=None):
    nn = n * n
    rnd = None
    keyr = None
    if seed is not None:
        import random
        rnd = random.Random(seed)
        keyr = [rnd.random() for _ in range(3 * nn)]
    X = {it: set() for it in range(3 * nn)}
    Y = []
    meta = []
    rowgiven = [set() for _ in range(n)]
    colgiven = [set() for _ in range(n)]
    for r in range(n):
        for c in range(n):
            if grid[r][c]:
                rowgiven[r].add(grid[r][c] - 1)
                colgiven[c].add(grid[r][c] - 1)
    for r in range(n):
        for c in range(n):
            g = grid[r][c]
            syms = [g - 1] if g else [s for s in range(n) if s not in rowgiven[r] and s not in colgiven[c]]
            for s in syms:
                oid = len(Y)
                items = (r * n + c, nn + r * n + s, 2 * nn + c * n + s)
                Y.append(items)
                meta.append((r, c, s))
                for it in items:
                    X[it].add(oid)

    def cover(j):
        rows = X.pop(j)
        for oid in rows:
            for k in Y[oid]:
                if k != j:
                    X[k].discard(oid)
        return rows

    def uncover(j, rows):
        for oid in rows:
            for k in Y[oid]:
                if k != j:
                    X[k].add(oid)
        X[j] = rows

    chosen = []
    counter = [0]

    def dfs():
        if not X:
            return True
        counter[0] += 1
        if counter[0] & 255 == 0 and time.time() > deadline:
            raise Timeout()
        if keyr is None:
            j = min(X, key=lambda i: len(X[i]))
        else:
            j = min(X, key=lambda i: (len(X[i]), keyr[i]))
        if not X[j]:
            return False
        opts = list(X[j])
        if rnd is not None:
            rnd.shuffle(opts)
        for oid in opts:
            stack = []
            for k in Y[oid]:
                stack.append((k, cover(k)))
            chosen.append(oid)
            if dfs():
                return True
            chosen.pop()
            for k, rows in reversed(stack):
                uncover(k, rows)
        return False

    if not dfs():
        return None
    sol = [[0] * n for _ in range(n)]
    for oid in chosen:
        r, c, s = meta[oid]
        sol[r][c] = s + 1
    return sol


def main():
    seeds = [int(a[5:]) for a in sys.argv[1:] if a.startswith("seed=")]
    seed = seeds[0] if seeds else None
    levels = [int(a) for a in sys.argv[1:] if not a.startswith("seed=")] or [1, 2, 3, 4, 5, 6]
    cap = float(os.environ.get("P4_CAP", "400"))
    for k in levels:
        inst = json.load(open(os.path.join(HERE, "level%d.json" % k)))
        n = inst["n"]
        t0 = time.time()
        try:
            sol = solve(n, inst["grid"], t0 + cap, seed=seed)
        except Timeout:
            print("L%d: timed out after %.1fs" % (k, time.time() - t0), flush=True)
            continue
        if sol is None:
            print("L%d: no completion (%.1fs)" % (k, time.time() - t0), flush=True)
            continue
        out = os.path.join(HERE, "solution_level%d.json" % k)
        with open(out, "w") as fh:
            json.dump(sol, fh)
        print("L%d (n=%d): wrote %s after %.2fs" % (k, n, out, time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
