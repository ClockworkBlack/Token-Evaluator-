#!/usr/bin/env python3
"""P4 Latin square completion: propagation + randomised restarts.

Same propagation as solve_p4b.py (naked and hidden singles). Each attempt is a depth-first search with
random tie-breaking and a node budget; the budget grows geometrically between attempts (restarts).
Usage: python3 solve_p4c.py [LEVEL ...]     env T_LIMIT = seconds per level (default 300)
A solution is written to solution_levelK.json only after check.py prints OK.
"""
import json
import os
import random
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.setrecursionlimit(20000)


class Timeout(Exception):
    pass


class NodeLimit(Exception):
    pass


def solve(n, grid, deadline, seed):
    full = (1 << (n + 1)) - 2
    rng = random.Random(seed)
    base_g = [list(r) for r in grid]
    base_rows = [0] * n
    base_cols = [0] * n
    for r in range(n):
        for c in range(n):
            v = base_g[r][c]
            if v:
                b = 1 << v
                if (base_rows[r] | base_cols[c]) & b:
                    return None
                base_rows[r] |= b
                base_cols[c] |= b

    def place(g, rows, cols, r, c, b):
        g[r][c] = b.bit_length() - 1
        rows[r] |= b
        cols[c] |= b

    def propagate(g, rows, cols):
        changed = True
        while changed:
            changed = False
            for r in range(n):
                for c in range(n):
                    if g[r][c] == 0:
                        cand = full & ~(rows[r] | cols[c])
                        if cand == 0:
                            return False
                        if cand & (cand - 1) == 0:
                            place(g, rows, cols, r, c, cand)
                            changed = True
            for line in range(2 * n):
                if line < n:
                    r = line
                    cells = [(r, c) for c in range(n) if g[r][c] == 0]
                    used = rows[r]
                else:
                    c = line - n
                    cells = [(r, c) for r in range(n) if g[r][c] == 0]
                    used = cols[c]
                if not cells:
                    continue
                once = 0
                multi = 0
                for (r, c) in cells:
                    cd = full & ~(rows[r] | cols[c])
                    multi |= once & cd
                    once |= cd
                missing = full & ~used
                if missing & ~once:
                    return False
                uniq = once & ~multi & missing
                if uniq:
                    for (r, c) in cells:
                        if g[r][c] == 0:
                            sb = full & ~(rows[r] | cols[c]) & uniq
                            if sb:
                                place(g, rows, cols, r, c, sb & -sb)
                                changed = True
        return True

    nodes = [0]
    budget = [0]

    def dfs(g, rows, cols):
        nodes[0] += 1
        if nodes[0] > budget[0]:
            raise NodeLimit()
        if (nodes[0] & 255) == 0 and time.time() > deadline:
            raise Timeout()
        if not propagate(g, rows, cols):
            return None
        ties = []
        best_cnt = 1 << 30
        for r in range(n):
            for c in range(n):
                if g[r][c] == 0:
                    cand = full & ~(rows[r] | cols[c])
                    cnt = bin(cand).count("1")
                    if cnt < best_cnt:
                        best_cnt = cnt
                        ties = [(r, c, cand)]
                    elif cnt == best_cnt:
                        ties.append((r, c, cand))
        if not ties:
            return g
        r, c, cand = rng.choice(ties)
        bits = []
        while cand:
            b = cand & -cand
            cand ^= b
            bits.append(b)
        rng.shuffle(bits)
        for b in bits:
            g2 = [row[:] for row in g]
            rows2 = rows[:]
            cols2 = cols[:]
            place(g2, rows2, cols2, r, c, b)
            res = dfs(g2, rows2, cols2)
            if res is not None:
                return res
        return None

    g0 = [row[:] for row in base_g]
    limit = 500
    while time.time() < deadline:
        budget[0] = nodes[0] + limit
        try:
            return dfs([row[:] for row in g0], base_rows[:], base_cols[:])
        except NodeLimit:
            limit = int(limit * 1.2) + 1
    raise Timeout()


def run_check(inst_path, sol_path):
    r = subprocess.run([sys.executable, os.path.join(HERE, "check.py"), inst_path, sol_path],
                       capture_output=True, text=True)
    return r.stdout.strip()


def main():
    levels = [int(a) for a in sys.argv[1:]] or [1, 2, 3, 4, 5, 6]
    limit = float(os.environ.get("T_LIMIT", "300"))
    for k in levels:
        inst_path = os.path.join(HERE, "level%d.json" % k)
        with open(inst_path) as f:
            inst = json.load(f)
        t0 = time.time()
        try:
            sol = solve(inst["n"], inst["grid"], t0 + limit, seed=1000 + k)
        except Timeout:
            print("level %d: timeout after %.0fs" % (k, limit), flush=True)
            continue
        if sol is None:
            print("level %d: no completion found" % k, flush=True)
            continue
        cand = os.path.join(HERE, "cand_c_level%d.json" % k)
        with open(cand, "w") as f:
            json.dump(sol, f)
        res = run_check(inst_path, cand)
        print("level %d: %.2fs %s" % (k, time.time() - t0, res), flush=True)
        if res.startswith("OK"):
            os.replace(cand, os.path.join(HERE, "solution_level%d.json" % k))
        else:
            os.remove(cand)


if __name__ == "__main__":
    main()
