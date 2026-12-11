import json, sys, os, time, random
from collections import defaultdict
from itertools import groupby

sys.setrecursionlimit(100000)
HERE = os.path.dirname(os.path.abspath(__file__))
PLIMIT = 3000
PMIN = 3


class Stop(Exception):
    pass


def sol_path(level):
    return os.path.join(HERE, 'solution_level%d.json' % level)


def yphase(W, H, tw, th, starts, deadline):
    """starts: list of (ti, x). Return list of (ti, x, y) or None."""
    byx = defaultdict(lambda: defaultdict(int))
    for ti, x in starts:
        byx[x][ti] += 1
    sky = [0] * W
    placed = []
    n = len(starts)
    nodes = [0]

    def dfs(rem):
        if rem == 0:
            return True
        nodes[0] += 1
        if nodes[0] > 200000:
            return False
        m = min(sky)
        x0 = sky.index(m)
        x1 = x0 + 1
        while x1 < W and sky[x1] == m:
            x1 += 1
        g = x1 - x0
        d = byx.get(x0)
        if not d:
            return False
        for ti in list(d.keys()):
            if d[ti] == 0:
                continue
            w = tw[ti]
            h = th[ti]
            if w > g or m + h > H:
                continue
            d[ti] -= 1
            sky[x0:x0 + w] = [m + h] * w
            placed.append((ti, x0, m))
            if dfs(rem - 1):
                return True
            placed.pop()
            sky[x0:x0 + w] = [m] * w
            d[ti] += 1
        return False

    if dfs(n):
        return list(placed)
    return None


def xsearch(W, H, types, cnt0, deadline, rnd, stats):
    nt = len(types)
    tw = [t[0] for t in types]
    th = [t[1] for t in types]
    cnt = cnt0[:]
    endh = [0] * (W + 2)
    starts = []
    failed = set()
    result = [None]
    counter = [0, 0]

    georej = [0]

    class Giveup(Exception):
        pass

    def prefix_ok(tcut):
        byx = {}
        for ti, x in starts:
            d = byx.get(x)
            if d is None:
                d = byx[x] = {}
            d[ti] = d.get(ti, 0) + 1
        sky = [0] * tcut
        cntn = [0]

        def dfs(rem):
            if rem == 0:
                return True
            cntn[0] += 1
            if cntn[0] > PLIMIT:
                raise Giveup()
            m = min(sky)
            x0 = sky.index(m)
            x1 = x0 + 1
            while x1 < tcut and sky[x1] == m:
                x1 += 1
            g = x1 - x0
            d = byx.get(x0)
            if not d:
                return False
            for ti in list(d):
                if d[ti] == 0:
                    continue
                w = tw[ti]
                if x0 + w > tcut:
                    w = tcut - x0
                h = th[ti]
                if w > g or m + h > H:
                    continue
                d[ti] -= 1
                sky[x0:x0 + w] = [m + h] * w
                if dfs(rem - 1):
                    return True
                sky[x0:x0 + w] = [m] * w
                d[ti] += 1
            return False

        try:
            return dfs(len(starts))
        except Giveup:
            return True

    def advance(now, nrem):
        t = now + 1
        while endh[t] == 0:
            t += 1
        f2 = endh[t]
        if t == W:
            if nrem == 0:
                counter[1] += 1
                res = yphase(W, H, tw, th, starts, deadline)
                if res:
                    result[0] = res
                    return True
                georej[0] += 1
            return False
        if nrem == 0:
            return False
        if len(starts) >= PMIN and not prefix_ok(t):
            georej[0] += 1
            return False
        endh[t] = 0
        ok = event(t, f2, nrem)
        endh[t] = f2
        return ok

    def event(now, f, nrem):
        counter[0] += 1
        if (counter[0] & 4095) == 0:
            if time.time() > deadline:
                raise Stop()
            if (counter[0] & 32767) == 0:
                print('   events', counter[0], 'xsols', counter[1], 'memo', len(failed), 'georej', georej[0], 'now', now, flush=True)
        hk = hash((now, tuple(cnt), tuple([(t, endh[t]) for t in range(now + 1, W + 1) if endh[t]])))
        if hk in failed:
            return False
        g0 = georej[0]
        lim = W - now
        maskf = (1 << (f + 1)) - 1
        sreach = [1] * (nt + 1)
        r = 1
        for ti in range(nt - 1, -1, -1):
            c = cnt[ti]
            if c:
                if tw[ti] > lim:
                    failed.add(hk)
                    return False
                h = th[ti]
                for _ in range(c):
                    r |= (r << h) & maskf
            sreach[ti] = r
        if not (r >> f) & 1:
            failed.add(hk)
            return False

        def choose(ti, frem, k_total):
            if frem == 0:
                return advance(now, nrem - k_total)
            while ti < nt and cnt[ti] == 0:
                ti += 1
            if ti >= nt or not (sreach[ti] >> frem) & 1:
                return False
            h = th[ti]
            w = tw[ti]
            maxk = min(cnt[ti], frem // h)
            for k in range(maxk, -1, -1):
                if k:
                    cnt[ti] -= k
                    endh[now + w] += k * h
                    for _ in range(k):
                        starts.append((ti, now))
                    ok = choose(ti + 1, frem - k * h, k_total + k)
                    if ok:
                        return True
                    cnt[ti] += k
                    endh[now + w] -= k * h
                    del starts[-k:]
                else:
                    if choose(ti + 1, frem, k_total):
                        return True
            return False

        if choose(0, f, 0):
            return True
        if georej[0] == g0 and len(failed) < 12000000:
            failed.add(hk)
        return False

    try:
        ok = event(0, H, sum(cnt0))
    except Stop:
        stats.append(('timeout', counter[0], counter[1]))
        return None
    stats.append(('done', counter[0], counter[1]))
    return result[0] if ok else False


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
    level = int(sys.argv[1])
    seed = int(sys.argv[2])
    tlimit = float(sys.argv[3])
    transpose = sys.argv[4] == '1'
    force = len(sys.argv) > 5 and sys.argv[5] == 'force'
    if os.path.exists(sol_path(level)) and not force:
        return
    d = json.load(open(os.path.join(HERE, 'level%d.json' % level)))
    oW, oH, orects = d['width'], d['height'], [tuple(r) for r in d['rects']]
    W, H, rects = oW, oH, orects
    if transpose:
        W, H, rects = oH, oW, [(h, w) for (w, h) in orects]
    rnd = random.Random(seed)
    groups = defaultdict(list)
    for i, (w, h) in enumerate(rects):
        groups[(w, h)].append(i)
    if seed == 0:
        types = sorted(groups.keys(), key=lambda t: (-t[1], -t[0]))
    elif seed == 1:
        types = sorted(groups.keys(), key=lambda t: (-t[0], -t[1]))
    else:
        types = list(groups.keys())
        rnd.shuffle(types)
    cnt0 = [len(groups[t]) for t in types]
    t0 = time.time()
    stats = []
    res = xsearch(W, H, types, cnt0, t0 + tlimit, rnd, stats)
    print('level', level, 'seed', seed, 'transpose', transpose, stats, '%.1fs' % (time.time() - t0), flush=True)
    if res:
        out = [None] * len(rects)
        pools = {t: list(groups[t]) for t in types}
        for ti, x, y in res:
            i = pools[types[ti]].pop()
            out[i] = [x, y]
        if transpose:
            out = [[y, x] for (x, y) in out]
        assert check(oW, oH, orects, out)
        if not force:
            path = sol_path(level)
            tmp = path + '.tmp%d' % os.getpid()
            with open(tmp, 'w') as f:
                json.dump(out, f)
            os.replace(tmp, path)
        print('level', level, 'SOLVED', '%.1fs' % (time.time() - t0), flush=True)
    else:
        print('level', level, 'not solved', res, flush=True)


if __name__ == '__main__':
    main()
