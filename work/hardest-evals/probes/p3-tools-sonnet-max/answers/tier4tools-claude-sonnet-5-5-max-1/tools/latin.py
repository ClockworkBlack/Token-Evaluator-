#!/usr/bin/env python3
"""Latin square completion: CP with naked+hidden singles, MRV, restarts.  Usage: latin.py LEVEL [TIME_LIMIT_S] [SEED]"""
import sys, json, os, random, time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.setrecursionlimit(10000)


class Abort(Exception):
    pass


def make_solver(n):
    N = n * n

    def propagate(state, queue):
        cand, rowpos, colpos, rowdone, coldone, val = state
        while queue:
            i, v = queue.pop()
            bit = 1 << v
            if val[i]:
                if val[i] != v + 1:
                    return False
                continue
            if not (cand[i] & bit):
                return False
            r, c = divmod(i, n)
            val[i] = v + 1
            oc = cand[i]
            cand[i] = 0
            rowdone[r] |= bit
            coldone[c] |= bit
            rest = oc & ~bit
            while rest:
                lb = rest & -rest
                w = lb.bit_length() - 1
                rest ^= lb
                m = rowpos[r * n + w] & ~(1 << c)
                rowpos[r * n + w] = m
                if not (rowdone[r] & lb):
                    if m == 0:
                        return False
                    if m & (m - 1) == 0:
                        queue.append((r * n + m.bit_length() - 1, w))
                m2 = colpos[c * n + w] & ~(1 << r)
                colpos[c * n + w] = m2
                if not (coldone[c] & lb):
                    if m2 == 0:
                        return False
                    if m2 & (m2 - 1) == 0:
                        queue.append(((m2.bit_length() - 1) * n + c, w))
            rp = rowpos[r * n + v] & ~(1 << c)
            rowpos[r * n + v] = 0
            while rp:
                lb = rp & -rp
                c2 = lb.bit_length() - 1
                rp ^= lb
                j = r * n + c2
                cj = cand[j] & ~bit
                cand[j] = cj
                if cj == 0:
                    return False
                m2 = colpos[c2 * n + v] & ~(1 << r)
                colpos[c2 * n + v] = m2
                if not (coldone[c2] & bit):
                    if m2 == 0:
                        return False
                    if m2 & (m2 - 1) == 0:
                        queue.append(((m2.bit_length() - 1) * n + c2, v))
                if cj & (cj - 1) == 0:
                    queue.append((j, cj.bit_length() - 1))
            cp = colpos[c * n + v] & ~(1 << r)
            colpos[c * n + v] = 0
            while cp:
                lb = cp & -cp
                r2 = lb.bit_length() - 1
                cp ^= lb
                j = r2 * n + c
                cj = cand[j] & ~bit
                cand[j] = cj
                if cj == 0:
                    return False
                m = rowpos[r2 * n + v] & ~(1 << c)
                rowpos[r2 * n + v] = m
                if not (rowdone[r2] & bit):
                    if m == 0:
                        return False
                    if m & (m - 1) == 0:
                        queue.append((r2 * n + m.bit_length() - 1, v))
                if cj & (cj - 1) == 0:
                    queue.append((j, cj.bit_length() - 1))
        return True

    return propagate


def solve(grid, seed, node_limit, deadline):
    n = len(grid)
    N = n * n
    full = (1 << n) - 1
    rnd = random.Random(seed)
    propagate = make_solver(n)
    state = ([full] * N, [full] * N, [full] * N, [0] * n, [0] * n, [0] * N)
    queue = []
    for r in range(n):
        for c in range(n):
            if grid[r][c]:
                queue.append((r * n + c, grid[r][c] - 1))
    if not propagate(state, queue):
        return None
    nodes = [0]

    def dfs(st):
        nodes[0] += 1
        if nodes[0] > node_limit or (nodes[0] & 63 == 0 and time.time() > deadline):
            raise Abort()
        cand, rowpos, colpos, rowdone, coldone, val = st
        best = -1
        bc = 99
        kind = 0
        for i in range(N):
            cc = cand[i]
            if cc:
                k = cc.bit_count()
                if k < bc or (k == bc and rnd.random() < 0.3):
                    bc = k
                    best = i
                    kind = 0
                    if k == 2 and rnd.random() < 0.05:
                        pass
        if best < 0:
            return st
        bestpos = None
        if bc > 2:
            for idx in range(N):
                m = rowpos[idx]
                if m:
                    k = m.bit_count()
                    if k < bc:
                        bc = k
                        bestpos = ('r', idx, m)
                m = colpos[idx]
                if m:
                    k = m.bit_count()
                    if k < bc:
                        bc = k
                        bestpos = ('c', idx, m)
        opts = []
        if bestpos is None:
            cc = cand[best]
            vs = [b for b in range(n) if cc >> b & 1]
            rnd.shuffle(vs)
            opts = [(best, v) for v in vs]
        else:
            t, idx, m = bestpos
            a, v = divmod(idx, n)
            cells = [b for b in range(n) if m >> b & 1]
            rnd.shuffle(cells)
            if t == 'r':
                opts = [(a * n + b, v) for b in cells]
            else:
                opts = [(b * n + a, v) for b in cells]
        for (i, v) in opts:
            st2 = (cand[:], rowpos[:], colpos[:], rowdone[:], coldone[:], val[:])
            if propagate(st2, [(i, v)]):
                res = dfs(st2)
                if res is not None:
                    return res
        return None

    try:
        res = dfs(state)
    except Abort:
        return 'abort'
    if res is None:
        return None
    val = res[5]
    return [[val[r * n + c] for c in range(n)] for r in range(n)]


def main():
    level = int(sys.argv[1])
    tlim = float(sys.argv[2]) if len(sys.argv) > 2 else 600
    seed0 = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    with open(os.path.join(HERE, "p4", "level%d.json" % level)) as f:
        inst = json.load(f)
    grid = inst["grid"]
    t0 = time.time()
    limit = 300
    seed = seed0
    while time.time() - t0 < tlim:
        res = solve(grid, seed, limit, t0 + tlim)
        if res is None:
            print("unsat?!")
            return
        if res != 'abort':
            out = os.path.join(HERE, "p4", "solution_level%d.json" % level)
            with open(out, "w") as f:
                json.dump(res, f)
            print("level", level, "solved in %.2fs seed %d limit %d" % (time.time() - t0, seed, limit))
            return
        seed += 1000
        limit = int(limit * 1.15) + 10
    print("level", level, "timeout")


if __name__ == "__main__":
    main()
