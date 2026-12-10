#!/usr/bin/env python3
"""Skyline backtracking with persistent dead-state cache, restarts, optional transposed view.
Usage: pack3.py LEVEL [TIME_LIMIT_S] [SEED] [VIEW 0|1] [OUTFILE]"""
import sys, json, os, random, time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.setrecursionlimit(10000)


class Abort(Exception):
    pass


def solve(W, H, rects, seed, node_limit, deadline, mode, dead):
    rnd = random.Random(seed)
    types = {}
    for i, (w, h) in enumerate(rects):
        types.setdefault((w, h), []).append(i)
    keys = list(types.keys())
    keys.sort(key=lambda k: (-k[0] * k[1], -k[0]))
    T = len(keys)
    tw = [k[0] for k in keys]
    th = [k[1] for k in keys]
    cnt = [len(types[k]) for k in keys]
    stacks = [list(types[k]) for k in keys]
    heights = [0] * W
    pos = [None] * len(rects)
    nodes = [0]
    left = [len(rects)]
    HM = (1 << (H + 1)) - 1
    rng_T = range(T)

    def dfs():
        nodes[0] += 1
        if nodes[0] > node_limit or (nodes[0] & 127 == 0 and time.time() > deadline):
            raise Abort()
        if left[0] == 0:
            return True
        key = hash((tuple(heights), tuple(cnt)))
        if key in dead:
            return False
        reach_h = 1
        for t in rng_T:
            c = cnt[t]
            if c:
                hh = th[t]
                for _ in range(c):
                    reach_h |= (reach_h << hh)
        reach_h &= HM
        for hv in set(heights):
            if not (reach_h >> (H - hv)) & 1:
                dead.add(key)
                return False
        best = None
        bestc = None
        x = 0
        while x < W:
            y = heights[x]
            e = x + 1
            while e < W and heights[e] == y:
                e += 1
            lh = heights[x - 1] if x > 0 else 1 << 30
            rh = heights[e] if e < W else 1 << 30
            if lh > y and rh > y:
                sw = e - x
                room = H - y
                reach = 1
                mask = (1 << (sw + 1)) - 1
                cands = []
                for t in rng_T:
                    c = cnt[t]
                    if c and th[t] <= room and tw[t] <= sw:
                        cands.append(t)
                        w = tw[t]
                        for _ in range(c):
                            reach |= (reach << w) & mask
                if not (reach >> sw) & 1 or not cands:
                    dead.add(key)
                    return False
                if bestc is None or len(cands) < len(bestc) or (len(cands) == len(bestc) and y < best[1]):
                    best = (x, y, sw, lh, rh)
                    bestc = cands
            x = e
        x0, y0, sw, lh, rh = best
        cands = bestc
        rnd.shuffle(cands)
        if mode == 1:
            cands.sort(key=lambda t: (0 if tw[t] == sw else 1, 0 if (y0 + th[t] == lh or y0 + th[t] == rh) else 1))
        elif mode == 2:
            cands.sort(key=lambda t: 0 if tw[t] == sw else 1)
        for t in cands:
            w = tw[t]
            h = th[t]
            idx = stacks[t].pop()
            cnt[t] -= 1
            left[0] -= 1
            pos[idx] = (x0, y0)
            for xx in range(x0, x0 + w):
                heights[xx] = y0 + h
            if dfs():
                return True
            for xx in range(x0, x0 + w):
                heights[xx] = y0
            pos[idx] = None
            left[0] += 1
            cnt[t] += 1
            stacks[t].append(idx)
        dead.add(key)
        return False

    try:
        ok = dfs()
    except Abort:
        return 'abort'
    if not ok:
        return None
    return [list(p) for p in pos]


def main():
    level = int(sys.argv[1])
    tlim = float(sys.argv[2]) if len(sys.argv) > 2 else 600
    seed0 = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    view = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    out = sys.argv[5] if len(sys.argv) > 5 else os.path.join(HERE, "p2", "solution_level%d.json" % level)
    with open(os.path.join(HERE, "p2", "level%d.json" % level)) as f:
        inst = json.load(f)
    W, H, rects = inst["width"], inst["height"], inst["rects"]
    if view == 1:
        W, H = H, W
        rects = [[h, w] for w, h in rects]
    t0 = time.time()
    limit = 4000
    seed = seed0
    attempt = 0
    dead = set()
    while time.time() - t0 < tlim:
        res = solve(W, H, rects, seed, limit, t0 + tlim, attempt % 3, dead)
        if res is None:
            print("exhausted (no solution)", flush=True)
            return
        if res != 'abort':
            if view == 1:
                res = [[y, x] for x, y in res]
            with open(out, "w") as f:
                json.dump(res, f)
            print("level", level, "solved in %.2fs attempt %d seed %d limit %d dead %d -> %s" % (time.time() - t0, attempt, seed, limit, len(dead), out), flush=True)
            return
        attempt += 1
        seed += 1000
        limit = int(limit * 1.12) + 100
    print("level", level, "timeout; dead states %d attempts %d" % (len(dead), attempt), flush=True)


if __name__ == "__main__":
    main()
