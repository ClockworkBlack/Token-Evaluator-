import json, sys, os, time, random
from collections import defaultdict
from itertools import groupby

sys.setrecursionlimit(100000)
HERE = os.path.dirname(os.path.abspath(__file__))


class Restart(Exception):
    pass


def sol_path(level):
    return os.path.join(HERE, 'solution_level%d.json' % level)


def attempt(W, H, rects, order_key, node_limit, deadline):
    groups = defaultdict(list)
    for i, (w, h) in enumerate(rects):
        groups[(w, h)].append(i)
    types = sorted(groups.keys(), key=order_key)
    nt = len(types)
    cnt = [len(groups[t]) for t in types]
    tw = [t[0] for t in types]
    th = [t[1] for t in types]
    sky = [0] * W
    placement = []
    nodes = [0]
    fullW = (1 << (W + 1)) - 1
    fullH = (1 << (H + 1)) - 1
    rng = range(nt)
    failed = set()

    def dfs(remaining):
        if remaining == 0:
            return True
        nodes[0] += 1
        if nodes[0] > node_limit:
            raise Restart()
        if (nodes[0] & 1023) == 0 and time.time() > deadline:
            raise Restart()
        key = hash((tuple(sky), tuple(cnt)))
        if key in failed:
            return False
        reachw = 1
        reachh = 1
        for ti in rng:
            c = cnt[ti]
            if c:
                w = tw[ti]
                h = th[ti]
                for _ in range(c):
                    reachw |= (reachw << w) & fullW
                    reachh |= (reachh << h) & fullH
        for v in set(sky):
            if not (reachh >> (H - v)) & 1:
                failed.add(key)
                return False
        segs = []
        x = 0
        for k, grp in groupby(sky):
            l = len(list(grp))
            segs.append((x, l, k))
            x += l
        ns = len(segs)
        best = None
        bestc = None
        for si in range(ns):
            x0, g, m = segs[si]
            if si > 0 and segs[si - 1][2] < m:
                continue
            if si < ns - 1 and segs[si + 1][2] < m:
                continue
            if not (reachw >> g) & 1:
                failed.add(key)
                return False
            hmax = H - m
            cands = [ti for ti in rng if cnt[ti] and tw[ti] <= g and th[ti] <= hmax
                     and (tw[ti] == g or (reachw >> (g - tw[ti])) & 1)]
            if not cands:
                failed.add(key)
                return False
            if bestc is None or len(cands) < len(bestc):
                best = (x0, g, m)
                bestc = cands
                if len(cands) == 1:
                    break
        x0, g, m = best
        for ti in bestc:
            w = tw[ti]
            h = th[ti]
            cnt[ti] -= 1
            sky[x0:x0 + w] = [m + h] * w
            placement.append((ti, x0, m))
            if dfs(remaining - 1):
                return True
            placement.pop()
            sky[x0:x0 + w] = [m] * w
            cnt[ti] += 1
        if len(failed) < 6000000:
            failed.add(key)
        return False

    try:
        ok = dfs(len(rects))
    except Restart:
        return None, nodes[0]
    if not ok:
        return False, nodes[0]
    out = [None] * len(rects)
    pools = {t: list(groups[t]) for t in types}
    for ti, x, y in placement:
        i = pools[types[ti]].pop()
        out[i] = [x, y]
    return out, nodes[0]


def check(W, H, rects, out):
    grid = bytearray(W * H)
    for (w, h), (x, y) in zip(rects, out):
        if x < 0 or y < 0 or x + w > W or y + h > H:
            return False
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                if grid[yy * W + xx]:
                    return False
                grid[yy * W + xx] = 1
    return all(grid)


def main():
    levels = [int(x) for x in sys.argv[1].split(',')]
    seed = int(sys.argv[2])
    tlimit = float(sys.argv[3])
    limit = int(sys.argv[4]) if len(sys.argv) > 4 else 300000
    rnd = random.Random(seed)
    for level in levels:
        if os.path.exists(sol_path(level)):
            continue
        d = json.load(open(os.path.join(HERE, 'level%d.json' % level)))
        W, H, rects = d['width'], d['height'], [tuple(r) for r in d['rects']]
        oW, oH, orects = W, H, rects
        transpose = len(sys.argv) > 5 and sys.argv[5] == '1'
        if transpose:
            W, H, rects = oH, oW, [(h, w) for (w, h) in orects]
        t0 = time.time()
        deadline = t0 + tlimit
        keys = [
            lambda t: (-t[0], -t[1]),
            lambda t: (-t[1], -t[0]),
            lambda t: (-t[0] * t[1]),
            lambda t: (t[0], t[1]),
        ]
        tries = 0
        solved = False
        while time.time() < deadline and not solved:
            if os.path.exists(sol_path(level)):
                break
            if seed < len(keys) and tries == 0:
                key = keys[seed]
            else:
                rk = {}
                mode = rnd.randrange(3)
                if len(sys.argv) > 7 and rnd.random() < float(sys.argv[7]):
                    mode = 3

                def key(t, rk=rk, mode=mode):
                    if t not in rk:
                        if mode == 3:
                            rk[t] = rnd.random()
                            return rk[t]
                        base = (-t[0], -t[1], -t[0] * t[1])[mode]
                        rk[t] = base + rnd.uniform(-6, 6) * (1 if mode < 2 else 20)
                    return rk[t]
            tries += 1
            out, nd = attempt(W, H, rects, key, limit, deadline)
            if out:
                if transpose:
                    out = [[y, x] for (x, y) in out]
                assert check(oW, oH, orects, out)
                path = sol_path(level)
                tmp = path + '.tmp%d' % os.getpid()
                with open(tmp, 'w') as f:
                    json.dump(out, f)
                os.replace(tmp, path)
                print('level', level, 'SOLVED tries', tries, 'nodes', nd, 'time', time.time() - t0, flush=True)
                solved = True
                break
            if out is False:
                print('level', level, 'exhausted without solution?!', nd, flush=True)
                break
            growth = float(sys.argv[6]) if len(sys.argv) > 6 else 1.3
            limit = int(limit * growth) + 1
            if tries % 20 == 0 or growth > 1.01:
                print('level', level, 'tries', tries, 'nodes', nd, 'next limit', limit, time.time() - t0, flush=True)
        if not solved:
            print('level', level, 'not solved', flush=True)


if __name__ == '__main__':
    main()
