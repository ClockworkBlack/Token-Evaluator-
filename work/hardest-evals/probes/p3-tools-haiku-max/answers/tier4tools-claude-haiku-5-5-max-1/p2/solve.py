#!/usr/bin/env python3
"""P2 solver: tile the W x H box exactly with the given unrotated rectangles.

Bottom-left DFS on a skyline (one height per unit column). The lowest, then
leftmost, run of columns at the minimum height must be covered by a rectangle
whose lower-left corner is exactly that point, so each step branches only on
rectangles that fit the run. Failed states are memoised.
Standard library only.

Usage: python3 solve.py [LEVEL ...]     (default 1..6; per-level cap via P2_CAP seconds, default 240)
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.setrecursionlimit(10000)


class Timeout(Exception):
    pass


def tile(W, H, rects, deadline):
    n = len(rects)
    heights = [0] * W
    pos = [None] * n
    fail = set()
    counter = [0]

    def dfs(nplaced, umask):
        if nplaced == n:
            return True
        key = (bytes(heights), umask)
        if key in fail:
            return False
        counter[0] += 1
        if counter[0] & 1023 == 0 and time.time() > deadline:
            raise Timeout()
        # Necessary condition: each maximal run of columns at height y < H is covered at its left end
        # by an unused rectangle with width <= run length and height <= H - y.
        unused = [rects[i] for i in range(n) if not umask >> i & 1]
        dead = False
        x = 0
        while x < W and not dead:
            y = heights[x]
            x1 = x + 1
            while x1 < W and heights[x1] == y:
                x1 += 1
            # only "pits" (both neighbours strictly higher, or a wall) are safe to test: a run with a
            # lower neighbour can still be covered by a rectangle that starts further left or right
            left_h = heights[x - 1] if x > 0 else H + 1
            right_h = heights[x1] if x1 < W else H + 1
            if y < H and left_h > y and right_h > y:
                s, r = x1 - x, H - y
                if not any(w <= s and h <= r for w, h in unused):
                    dead = True
            x = x1
        if dead:
            if len(fail) > 1500000:
                fail.clear()
            fail.add(key)
            return False
        y0 = min(heights)
        x0 = heights.index(y0)
        a = 0
        while x0 + a < W and heights[x0 + a] == y0:
            a += 1
        seen = set()
        cands = []
        for i in range(n):
            if umask >> i & 1:
                continue
            w, h = rects[i]
            if w > a or y0 + h > H or (w, h) in seen:
                continue
            seen.add((w, h))
            cands.append((i, w, h))
        cands.sort(key=lambda t: (t[1] != a, -t[1]))
        for i, w, h in cands:
            for x in range(x0, x0 + w):
                heights[x] = y0 + h
            pos[i] = [x0, y0]
            if dfs(nplaced + 1, umask | (1 << i)):
                return True
            for x in range(x0, x0 + w):
                heights[x] = y0
            pos[i] = None
        if len(fail) > 1500000:
            fail.clear()
        fail.add(key)
        return False

    if sum(w * h for w, h in rects) != W * H:
        return None
    if dfs(0, 0):
        return pos
    return None


def main():
    levels = [int(a) for a in sys.argv[1:]] or [1, 2, 3, 4, 5, 6]
    cap = float(os.environ.get("P2_CAP", "420"))
    for k in levels:
        inst = json.load(open(os.path.join(HERE, "level%d.json" % k)))
        W, H = inst["width"], inst["height"]
        rects = [tuple(r) for r in inst["rects"]]
        t0 = time.time()
        try:
            sol = tile(W, H, rects, t0 + cap)
        except Timeout:
            print("L%d (n=%d): timed out after %.1fs" % (k, len(rects), time.time() - t0), flush=True)
            continue
        if sol is None:
            print("L%d (n=%d): no tiling found (%.1fs)" % (k, len(rects), time.time() - t0), flush=True)
            continue
        out = os.path.join(HERE, "solution_level%d.json" % k)
        with open(out, "w") as fh:
            json.dump(sol, fh)
        print("L%d (n=%d): wrote %s after %.2fs" % (k, len(rects), out, time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
