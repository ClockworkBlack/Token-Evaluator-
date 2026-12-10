#!/usr/bin/env python3
"""P4 Latin square completion: dancing links with random tie-breaking and restarts.

Each attempt rebuilds the exact-cover structure, searches with a node budget, and uses random choices
among minimum-size columns and random row order. Budgets grow geometrically between attempts.
Usage: python3 solve_p4e.py [LEVEL ...]     env T_LIMIT = seconds per level (default 300)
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


def attempt(n, grid, deadline, rng, node_limit):
    N = n * n
    ncol = 3 * N
    L = [i - 1 for i in range(ncol + 1)]
    L[0] = ncol
    R = [i + 1 for i in range(ncol + 1)]
    R[ncol] = 0
    U = list(range(ncol + 1))
    D = list(range(ncol + 1))
    C = list(range(ncol + 1))
    ROW = [-1] * (ncol + 1)
    S = [0] * (ncol + 1)
    rowinfo = []

    def add_option(cols, info):
        rid = len(rowinfo)
        rowinfo.append(info)
        first = -1
        for col in cols:
            x = len(U)
            U.append(U[col])
            D.append(col)
            C.append(col)
            ROW.append(rid)
            L.append(x)
            R.append(x)
            D[U[col]] = x
            U[col] = x
            S[col] += 1
            if first < 0:
                first = x
            else:
                L[x] = L[first]
                R[x] = first
                R[L[first]] = x
                L[first] = x

    for r in range(n):
        for c in range(n):
            if grid[r][c] == 0:
                for s in range(1, n + 1):
                    add_option([1 + r * n + c, 1 + N + r * n + (s - 1), 1 + 2 * N + c * n + (s - 1)], (r, c, s))

    def cover(c):
        R[L[c]] = R[c]
        L[R[c]] = L[c]
        i = D[c]
        while i != c:
            j = R[i]
            while j != i:
                D[U[j]] = D[j]
                U[D[j]] = U[j]
                S[C[j]] -= 1
                j = R[j]
            i = D[i]

    def uncover(c):
        i = U[c]
        while i != c:
            j = L[i]
            while j != i:
                S[C[j]] += 1
                D[U[j]] = j
                U[D[j]] = j
                j = L[j]
            i = U[i]
        R[L[c]] = c
        L[R[c]] = c

    for r in range(n):
        for c in range(n):
            v = grid[r][c]
            if v:
                for col in (1 + r * n + c, 1 + N + r * n + (v - 1), 1 + 2 * N + c * n + (v - 1)):
                    cover(col)

    sol = []
    nodes = [0]

    def search():
        nodes[0] += 1
        if nodes[0] > node_limit:
            raise NodeLimit()
        if (nodes[0] & 1023) == 0 and time.time() > deadline:
            raise Timeout()
        if R[0] == 0:
            return True
        bs = 1 << 30
        ties = []
        c = R[0]
        while c != 0:
            if S[c] < bs:
                bs = S[c]
                ties = [c]
                if bs <= 1 and bs == 0:
                    break
            elif S[c] == bs:
                ties.append(c)
            c = R[c]
        if bs == 0:
            return False
        best = rng.choice(ties)
        cover(best)
        rows_here = []
        i = D[best]
        while i != best:
            rows_here.append(i)
            i = D[i]
        rng.shuffle(rows_here)
        for i in rows_here:
            sol.append(i)
            j = R[i]
            while j != i:
                cover(C[j])
                j = R[j]
            if search():
                return True
            sol.pop()
            j = L[i]
            while j != i:
                uncover(C[j])
                j = L[j]
        uncover(best)
        return False

    if not search():
        return None
    out = [list(row) for row in grid]
    for i in sol:
        r, c, s = rowinfo[ROW[i]]
        out[r][c] = s
    return out


def solve(n, grid, deadline, seed):
    rng = random.Random(seed)
    budget = 20000
    while time.time() < deadline:
        try:
            return attempt(n, grid, deadline, rng, budget)
        except NodeLimit:
            budget = int(budget * 1.5)
    raise Timeout()


def run_check(inst_path, sol_path):
    r = subprocess.run([sys.executable, os.path.join(HERE, "check.py"), inst_path, sol_path],
                       capture_output=True, text=True)
    return r.stdout.strip()


def main():
    levels = [int(a) for a in sys.argv[1:]] or [1, 2, 3, 4, 5, 6]
    limit = float(os.environ.get("T_LIMIT", "600"))
    for k in levels:
        inst_path = os.path.join(HERE, "level%d.json" % k)
        with open(inst_path) as f:
            inst = json.load(f)
        t0 = time.time()
        try:
            sol = solve(inst["n"], inst["grid"], t0 + limit, seed=3000 + k)
        except Timeout:
            print("level %d: timeout after %.0fs" % (k, limit), flush=True)
            continue
        if sol is None:
            print("level %d: no completion found" % k, flush=True)
            continue
        cand = os.path.join(HERE, "cand_e_level%d.json" % k)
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
