#!/usr/bin/env python3
"""Subset sum: MITM (small n) or LLL/CJLOSS (low density).
Usage: subset.py LEVEL MODE [TIME_LIMIT_S] [SEED] [DELTA_1000]   MODE = mitm | lll"""
import sys, json, os, random, time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def save(level, idxs):
    out = os.path.join(HERE, "p1", "solution_level%d.json" % level)
    with open(out, "w") as f:
        json.dump({"indices": sorted(int(i) for i in idxs)}, f)


def mitm(nums, target):
    n = len(nums)
    h = n // 2
    A = nums[:h]
    B = nums[h:]
    sa = [0]
    for a in A:
        sa += [s + a for s in sa]
    d = {}
    for i, s in enumerate(sa):
        d[s] = i
    sb = [0]
    for a in B:
        sb += [s + a for s in sb]
    for j, s in enumerate(sb):
        t = target - s
        if t in d:
            i = d[t]
            idx = [k for k in range(h) if i >> k & 1] + [h + k for k in range(n - h) if j >> k & 1]
            return idx
    return None


def lll_subset(nums, target, seed, deadline, delta_num=990, delta_den=1000, log=False):
    n = len(nums)
    order = list(range(n))
    if seed:
        random.Random(seed).shuffle(order)
    a = [nums[i] for i in order]
    d = n + 1
    m = n + 1
    b = []
    for i in range(n):
        row = [0] * d
        row[i] = 2
        row[n] = a[i]
        b.append(row)
    b.append([1] * n + [target])
    bits = max(max(a).bit_length(), target.bit_length()) + 1
    F = 2 * bits + 64
    ONE = 1 << F
    HALF = ONE >> 1
    DELTA = delta_num * ONE // delta_den
    mu = [[0] * m for _ in range(m)]
    r = [0] * m
    u = [[0] * m for _ in range(m)]
    for i in range(m):
        bi = b[i]
        ui = u[i]
        mui = mu[i]
        for j in range(i):
            s = sum(p * q for p, q in zip(bi, b[j])) << F
            muj = mu[j]
            for l in range(j):
                s -= (muj[l] * ui[l]) >> F
            ui[j] = s
            mui[j] = (s << F) // r[j]
        s = sum(p * p for p in bi) << F
        for l in range(i):
            s -= (mui[l] * ui[l]) >> F
        r[i] = s
    k = 1
    it = 0
    swaps = 0
    t0 = time.time()
    while k < m:
        it += 1
        if it & 1023 == 0:
            if time.time() > deadline:
                break
            if log and it & 65535 == 0:
                print("  it", it, "swaps", swaps, "k", k, "t=%.1f" % (time.time() - t0), flush=True)
        muk = mu[k]
        q = (muk[k - 1] + HALF) >> F
        if q:
            bk = b[k]
            bl = b[k - 1]
            b[k] = [x - q * y for x, y in zip(bk, bl)]
            mul = mu[k - 1]
            for j in range(k - 1):
                muk[j] -= q * mul[j]
            muk[k - 1] -= q << F
        mk = muk[k - 1]
        if r[k] >= ((DELTA - ((mk * mk) >> F)) * r[k - 1]) >> F:
            for l in range(k - 2, -1, -1):
                q = (muk[l] + HALF) >> F
                if q:
                    bk = b[k]
                    bl = b[l]
                    b[k] = [x - q * y for x, y in zip(bk, bl)]
                    mul = mu[l]
                    for j in range(l):
                        muk[j] -= q * mul[j]
                    muk[l] -= q << F
            k += 1
        else:
            swaps += 1
            Bnew = r[k] + (((mk * mk) >> F) * r[k - 1] >> F)
            newmu = (mk * r[k - 1]) // Bnew
            newrk = (r[k - 1] * r[k]) // Bnew
            r[k - 1] = Bnew
            r[k] = newrk
            b[k - 1], b[k] = b[k], b[k - 1]
            mk1 = mu[k - 1]
            for j in range(k - 1):
                mk1[j], muk[j] = muk[j], mk1[j]
            muk[k - 1] = newmu
            for i in range(k + 1, m):
                mi = mu[i]
                t = mi[k]
                mi[k] = mi[k - 1] - ((mk * t) >> F)
                mi[k - 1] = t + ((newmu * mi[k]) >> F)
            if k > 1:
                k -= 1
    if log:
        print("  LLL done it", it, "swaps", swaps, "t=%.1f" % (time.time() - t0), "k", k, flush=True)
    # scan for solution
    def test(vec):
        if vec[n] != 0:
            return None
        xs = vec[:n]
        for v in xs:
            if v != 1 and v != -1:
                return None
        for sgn in (1, -1):
            sel = [j for j in range(n) if (sgn * xs[j] + 1) // 2 == 1]
            if sum(a[j] for j in sel) == target:
                return [order[j] for j in sel]
        return None

    for row in b:
        res = test(row)
        if res:
            return res
    for i in range(m):
        bi = b[i]
        for j in range(i + 1, m):
            bj = b[j]
            if bi[n] + bj[n] == 0:
                res = test([x + y for x, y in zip(bi, bj)])
                if res:
                    return res
            if bi[n] == bj[n]:
                res = test([x - y for x, y in zip(bi, bj)])
                if res:
                    return res
    return None


def main():
    level = int(sys.argv[1])
    mode = sys.argv[2]
    tlim = float(sys.argv[3]) if len(sys.argv) > 3 else 600
    seed = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    delta = int(sys.argv[5]) if len(sys.argv) > 5 else 990
    with open(os.path.join(HERE, "p1", "level%d.json" % level)) as f:
        inst = json.load(f)
    nums, target = inst["numbers"], inst["target"]
    t0 = time.time()
    if mode == "mitm":
        idx = mitm(nums, target)
    elif mode == "lllloop":
        idx = None
        s = seed
        while idx is None and time.time() < t0 + tlim:
            s += 1
            idx = lll_subset(nums, target, s, t0 + tlim, delta, 1000, log=False)
            print("  seed", s, "found" if idx else "no", "t=%.1f" % (time.time() - t0), flush=True)
    else:
        idx = lll_subset(nums, target, seed, t0 + tlim, delta, 1000, log=True)
    if idx is None:
        print("level", level, mode, "no solution found (%.1fs)" % (time.time() - t0))
        return
    assert sum(nums[i] for i in idx) == target
    save(level, idx)
    print("level", level, mode, "solved in %.1fs with %d numbers" % (time.time() - t0, len(idx)))


if __name__ == "__main__":
    main()
