#!/usr/bin/env python3
"""P4 Latin square completion with constraint propagation.

Each node applies naked singles (cell with one candidate) and hidden singles (a symbol with one
possible cell in a row or column) until nothing changes, then branches on the cell with fewest candidates.
Usage: python3 solve_p4b.py [LEVEL ...]     env T_LIMIT = seconds per level (default 300)
A solution is written to solution_levelK.json only after check.py prints OK.
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.setrecursionlimit(20000)


class Timeout(Exception):
    pass


def solve(n, grid, deadline):
    full = (1 << (n + 1)) - 2
    g = [list(r) for r in grid]
    rows = [0] * n
    cols = [0] * n
    for r in range(n):
        for c in range(n):
            v = g[r][c]
            if v:
                b = 1 << v
                if (rows[r] | cols[c]) & b:
                    return None
                rows[r] |= b
                cols[c] |= b

    def place(g, rows, cols, r, c, b):
        g[r][c] = b.bit_length() - 1
        rows[r] |= b
        cols[c] |= b

    def propagate(g, rows, cols):
        changed = True
        while changed:
            changed = False
            # naked singles and empty candidate sets
            for r in range(n):
                for c in range(n):
                    if g[r][c] == 0:
                        cand = full & ~(rows[r] | cols[c])
                        if cand == 0:
                            return False
                        if cand & (cand - 1) == 0:
                            place(g, rows, cols, r, c, cand)
                            changed = True
            # hidden singles, rows then columns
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

    def dfs(g, rows, cols):
        if (nodes[0] & 255) == 0 and time.time() > deadline:
            raise Timeout()
        nodes[0] += 1
        if not propagate(g, rows, cols):
            return None
        best = None
        best_cnt = 1 << 30
        best_cand = 0
        for r in range(n):
            for c in range(n):
                if g[r][c] == 0:
                    cand = full & ~(rows[r] | cols[c])
                    cnt = bin(cand).count("1")
                    if cnt < best_cnt:
                        best, best_cnt, best_cand = (r, c), cnt, cand
        if best is None:
            return g
        r, c = best
        cand = best_cand
        while cand:
            b = cand & -cand
            cand ^= b
            g2 = [row[:] for row in g]
            rows2 = rows[:]
            cols2 = cols[:]
            place(g2, rows2, cols2, r, c, b)
            res = dfs(g2, rows2, cols2)
            if res is not None:
                return res
        return None

    nodes = [0]
    return dfs(g, rows, cols)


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
            sol = solve(inst["n"], inst["grid"], t0 + limit)
        except Timeout:
            print("level %d: timeout after %.0fs" % (k, limit), flush=True)
            continue
        if sol is None:
            print("level %d: no completion found" % k, flush=True)
            continue
        cand = os.path.join(HERE, "cand_b_level%d.json" % k)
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
