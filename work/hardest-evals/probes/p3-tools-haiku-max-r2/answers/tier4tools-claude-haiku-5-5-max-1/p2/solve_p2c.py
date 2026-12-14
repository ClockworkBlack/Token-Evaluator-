#!/usr/bin/env python3
"""P2 PACK: bottom-left skyline search with closed-run pruning, randomised tie-breaking and restarts.

Each attempt is a depth-first search with a node budget; the budget grows geometrically between attempts.
Failed (skyline, remaining) states are memoised only after their whole subtree has been explored, so the
memo stays valid across restarts.
Usage: python3 solve_p2c.py [LEVEL ...]     env T_LIMIT = seconds per level (default 300)
A solution is written to solution_levelK.json only after check.py prints OK.
"""
import json
import os
import random
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.setrecursionlimit(10000)


class Timeout(Exception):
    pass


class NodeLimit(Exception):
    pass


def tile(W, H, rects, deadline, seed):
    rng = random.Random(seed)
    groups = {}
    for i, (w, h) in enumerate(rects):
        groups.setdefault((w, h), []).append(i)
    dims = list(groups.keys())
    K = len(dims)
    cnt0 = [len(groups[d]) for d in dims]
    cnt = cnt0[:]
    sky = [0] * W
    stack = []
    failed = set()
    nodes = [0]
    budget = [0]

    def fill_ok(L, y):
        mask = (1 << (L + 1)) - 1
        reach = 1
        for jj in range(K):
            w, h = dims[jj]
            if cnt[jj] and w <= L and y + h <= H:
                for _ in range(cnt[jj]):
                    reach = (reach | (reach << w)) & mask
        return ((reach >> L) & 1) == 1

    def runs_ok():
        i = 0
        while i < W:
            h0 = sky[i]
            j = i + 1
            while j < W and sky[j] == h0:
                j += 1
            if (i == 0 or sky[i - 1] > h0) and (j == W or sky[j] > h0):
                if not fill_ok(j - i, h0):
                    return False
            i = j
        return True

    def rec(remaining):
        if remaining == 0:
            return True
        nodes[0] += 1
        if nodes[0] > budget[0]:
            raise NodeLimit()
        if (nodes[0] & 1023) == 0 and time.time() > deadline:
            raise Timeout()
        y = min(sky)
        x = sky.index(y)
        L = 0
        while x + L < W and sky[x + L] == y:
            L += 1
        if not runs_ok():
            return False
        key = (tuple(sky), tuple(cnt))
        if key in failed:
            return False
        cands = [j for j in range(K) if cnt[j] and dims[j][0] <= L and y + dims[j][1] <= H]
        rng.shuffle(cands)
        cands.sort(key=lambda j: (dims[j][0] != L, -dims[j][1]))
        for j in cands:
            w, h = dims[j]
            for t in range(x, x + w):
                sky[t] += h
            cnt[j] -= 1
            stack.append((j, x, y))
            if rec(remaining - 1):
                return True
            stack.pop()
            cnt[j] += 1
            for t in range(x, x + w):
                sky[t] -= h
        if len(failed) > 400000:
            failed.clear()
        failed.add(key)
        return False

    limit = 3000
    while time.time() < deadline:
        budget[0] = nodes[0] + limit
        sky[:] = [0] * W
        cnt[:] = cnt0
        del stack[:]
        try:
            if not rec(len(rects)):
                return None
        except NodeLimit:
            limit = int(limit * 1.3) + 1
            continue
        result = [None] * len(rects)
        used = [0] * K
        for j, x, y in stack:
            idx = groups[dims[j]][used[j]]
            used[j] += 1
            result[idx] = [x, y]
        return result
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
            sol = tile(inst["width"], inst["height"], inst["rects"], t0 + limit, seed=2000 + k)
        except Timeout:
            print("level %d: timeout after %.0fs" % (k, limit), flush=True)
            continue
        if sol is None:
            print("level %d: no tiling found (search exhausted)" % k, flush=True)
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
