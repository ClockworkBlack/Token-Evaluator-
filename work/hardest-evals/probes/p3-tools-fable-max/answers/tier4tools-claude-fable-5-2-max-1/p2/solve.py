import json, sys, os, time, random
from collections import defaultdict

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

    def dfs(remaining):
        if remaining == 0:
            return True
        nodes[0] += 1
        if nodes[0] > node_limit:
            raise Restart()
        if (nodes[0] & 1023) == 0 and time.time() > deadline:
            raise Restart()
        m = min(sky)
        x0 = sky.index(m)
        x1 = x0 + 1
        while x1 < W and sky[x1] == m:
            x1 += 1
        g = x1 - x0
        # subset-sum feasibility: widths for gap, heights for columns
        reach = 1
        reachh = 1
        maskg = (1 << (g + 1)) - 1
        for ti in rng:
            c = cnt[ti]
            if c:
                w = tw[ti]
                h = th[ti]
                if w <= g:
                    for _ in range(c):
                        reach |= (reach << w) & maskg
                for _ in range(c):
                    reachh |= (reachh << h) & fullH
        if not (reach >> g) & 1:
            return False
        for v in set(sky):
            if not (reachh >> (H - v)) & 1:
                return False
        for ti in rng:
            if cnt[ti] == 0:
                continue
            w = tw[ti]
            h = th[ti]
            if w > g or m + h > H:
                continue
            # remaining gap must be fillable too (cheap check)
            if w < g and not (reach >> (g - w)) & 1:
                continue
            cnt[ti] -= 1
            sky[x0:x0 + w] = [m + h] * w
            placement.append((ti, x0, m))
            if dfs(remaining - 1):
                return True
            placement.pop()
            sky[x0:x0 + w] = [m] * w
            cnt[ti] += 1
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
    rnd = random.Random(seed)
    for level in levels:
        if os.path.exists(sol_path(level)):
            continue
        d = json.load(open(os.path.join(HERE, 'level%d.json' % level)))
        W, H, rects = d['width'], d['height'], [tuple(r) for r in d['rects']]
        t0 = time.time()
        deadline = t0 + tlimit
        keys = [
            lambda t: (-t[0], -t[1]),
            lambda t: (-t[1], -t[0]),
            lambda t: (-t[0] * t[1]),
            lambda t: (t[0], t[1]),
        ]
        limit = 20000
        tries = 0
        solved = False
        while time.time() < deadline and not solved:
            if os.path.exists(sol_path(level)):
                break
            if seed == 0 and tries < len(keys):
                key = keys[tries]
            else:
                rk = {}
                mode = rnd.randrange(3)

                def key(t, rk=rk, mode=mode):
                    if t not in rk:
                        base = (-t[0], -t[1], -t[0] * t[1])[mode]
                        rk[t] = base + rnd.uniform(-6, 6) * (1 if mode < 2 else 20)
                    return rk[t]
            tries += 1
            out, nd = attempt(W, H, rects, key, limit, deadline)
            if out:
                assert check(W, H, rects, out)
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
            limit = int(limit * 1.15) + 1
            if tries % 5 == 0:
                print('level', level, 'tries', tries, 'limit', limit, time.time() - t0, flush=True)
        if not solved:
            print('level', level, 'not solved', flush=True)


if __name__ == '__main__':
    main()
