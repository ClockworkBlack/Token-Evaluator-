#!/usr/bin/env python3
"""P2 PACK: exact rectangle tiling without rotation.

Bottom-left skyline backtracking. The lowest, leftmost free run of columns (height y, width L) must
be exactly covered by rectangles whose bottoms sit at y, so L must be a sum of remaining widths
(checked with a bitset). Identical rectangles are interchangeable. Failed (skyline, remaining) states
are memoised.

Usage: python3 solve_p2.py [LEVEL ...]     env T_LIMIT = seconds per level (default 300)
A solution is written to solution_levelK.json only after check.py prints OK.
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.setrecursionlimit(10000)


class Timeout(Exception):
    pass


def tile(W, H, rects, deadline):
    groups = {}
    for i, (w, h) in enumerate(rects):
        groups.setdefault((w, h), []).append(i)
    dims = list(groups.keys())
    K = len(dims)
    cnt = [len(groups[d]) for d in dims]
    sky = [0] * W
    stack = []                      # (shape index, x, y) of the current partial tiling
    failed = set()
    nodes = [0]

    def reachable(L, y):
        """Can the free run of width L at height y be exactly filled by remaining widths?"""
        mask = (1 << (L + 1)) - 1
        reach = 1
        for j in range(K):
            w, h = dims[j]
            if cnt[j] and w <= L and y + h <= H:
                for _ in range(cnt[j]):
                    reach = (reach | (reach << w)) & mask
        return (reach >> L) & 1

    def rec(remaining):
        if remaining == 0:
            return True
        nodes[0] += 1
        if (nodes[0] & 1023) == 0 and time.time() > deadline:
            raise Timeout()
        y = min(sky)
        x = sky.index(y)
        L = 0
        while x + L < W and sky[x + L] == y:
            L += 1
        if not reachable(L, y):
            return False
        key = (tuple(sky), tuple(cnt))
        if key in failed:
            return False
        cands = [j for j in range(K) if cnt[j] and dims[j][0] <= L and y + dims[j][1] <= H]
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

    deadline_hit = None
    ok = rec(len(rects))
    if not ok:
        return None
    result = [None] * len(rects)
    used = [0] * K
    for j, x, y in stack:
        idx = groups[dims[j]][used[j]]
        used[j] += 1
        result[idx] = [x, y]
    return result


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
            sol = tile(inst["width"], inst["height"], inst["rects"], t0 + limit)
        except Timeout:
            print("level %d: timeout after %.0fs" % (k, limit), flush=True)
            continue
        if sol is None:
            print("level %d: no tiling found (search exhausted)" % k, flush=True)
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
