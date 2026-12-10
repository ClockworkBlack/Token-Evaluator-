#!/usr/bin/env python3
"""P4 Latin square completion: bitmask backtracking, minimum-remaining-values cell choice.

Usage: python3 solve_p4.py [LEVEL ...]     env T_LIMIT = seconds per level (default 300)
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
    full = (1 << (n + 1)) - 2                       # bits 1..n
    rows = [0] * n
    cols = [0] * n
    g = [list(r) for r in grid]
    cells = []
    for r in range(n):
        for c in range(n):
            v = g[r][c]
            if v:
                b = 1 << v
                if (rows[r] | cols[c]) & b:
                    return None                      # conflicting givens
                rows[r] |= b
                cols[c] |= b
            else:
                cells.append((r, c))
    nodes = [0]

    def dfs(todo):
        if not todo:
            return True
        nodes[0] += 1
        if (nodes[0] & 1023) == 0 and time.time() > deadline:
            raise Timeout()
        best_i, best_cnt, best_cand = 0, 1 << 30, 0
        for i, (r, c) in enumerate(todo):
            cand = full & ~(rows[r] | cols[c])
            cnt = bin(cand).count("1")
            if cnt < best_cnt:
                best_i, best_cnt, best_cand = i, cnt, cand
                if cnt <= 1:
                    break
        if best_cnt == 0:
            return False
        r, c = todo[best_i]
        rest = todo[:best_i] + todo[best_i + 1:]
        cand = best_cand
        while cand:
            b = cand & -cand
            cand ^= b
            g[r][c] = b.bit_length() - 1
            rows[r] |= b
            cols[c] |= b
            if dfs(rest):
                return True
            rows[r] ^= b
            cols[c] ^= b
        g[r][c] = 0
        return False

    return g if dfs(cells) else None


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
        cand = os.path.join(HERE, "cand_level%d.json" % k)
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
