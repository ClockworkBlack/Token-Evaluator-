#!/usr/bin/env python3
"""Rectangle tiling by skyline backtracking.  Usage: pack.py LEVEL [TIME_LIMIT_S] [SEED]"""
import sys, json, os, random, time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.setrecursionlimit(10000)


class Abort(Exception):
    pass


def solve(W, H, rects, seed, node_limit, deadline, order_mode):
    rnd = random.Random(seed)
    types = {}
    for i, (w, h) in enumerate(rects):
        types.setdefault((w, h), []).append(i)
    keys = list(types.keys())
    if order_mode == 0:
        keys.sort(key=lambda k: (-k[0] * k[1], -k[0]))
    elif order_mode == 1:
        keys.sort(key=lambda k: (-k[0], -k[1]))
    elif order_mode == 2:
        keys.sort(key=lambda k: (-k[1], -k[0]))
    else:
        rnd.shuffle(keys)
    T = len(keys)
    tw = [k[0] for k in keys]
    th = [k[1] for k in keys]
    cnt = [len(types[k]) for k in keys]
    stacks = [list(types[k]) for k in keys]
    heights = [0] * W
    pos = [None] * len(rects)
    nodes = [0]
    left = [len(rects)]

    def dfs():
        nodes[0] += 1
        if nodes[0] > node_limit or (nodes[0] & 255 == 0 and time.time() > deadline):
            raise Abort()
        if left[0] == 0:
            return True
        # lowest, leftmost well
        y0 = min(heights)
        x0 = heights.index(y0)
        sw = 1
        while x0 + sw < W and heights[x0 + sw] == y0:
            sw += 1
        room = H - y0
        # subset-sum feasibility of the well width
        reach = 1
        mask = (1 << (sw + 1)) - 1
        for t in range(T):
            c = cnt[t]
            if c and th[t] <= room and tw[t] <= sw:
                w = tw[t]
                for _ in range(c):
                    reach |= (reach << w) & mask
        if not (reach >> sw) & 1:
            return False
        cands = [t for t in range(T) if cnt[t] and tw[t] <= sw and th[t] <= room]
        if order_mode == 3:
            rnd.shuffle(cands)
        for t in cands:
            w = tw[t]
            h = th[t]
            idx = stacks[t].pop()
            cnt[t] -= 1
            left[0] -= 1
            pos[idx] = (x0, y0)
            for x in range(x0, x0 + w):
                heights[x] = y0 + h
            if dfs():
                return True
            for x in range(x0, x0 + w):
                heights[x] = y0
            pos[idx] = None
            left[0] += 1
            cnt[t] += 1
            stacks[t].append(idx)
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
    with open(os.path.join(HERE, "p2", "level%d.json" % level)) as f:
        inst = json.load(f)
    W, H, rects = inst["width"], inst["height"], inst["rects"]
    t0 = time.time()
    limit = 20000
    seed = seed0
    attempt = 0
    while time.time() - t0 < tlim:
        mode = attempt % 4 if attempt < 4 else 3
        res = solve(W, H, rects, seed, limit, t0 + tlim, mode)
        if res is None:
            print("mode", mode, "exhausted: no solution in this orientation of search")
            attempt += 1
            if attempt > 3:
                return
            continue
        if res != 'abort':
            out = os.path.join(HERE, "p2", "solution_level%d.json" % level)
            with open(out, "w") as f:
                json.dump(res, f)
            print("level", level, "solved in %.2fs mode %d seed %d limit %d" % (time.time() - t0, mode, seed, limit))
            return
        attempt += 1
        seed += 1000
        if attempt >= 4:
            limit = int(limit * 1.3)
    print("level", level, "timeout")


if __name__ == "__main__":
    main()
