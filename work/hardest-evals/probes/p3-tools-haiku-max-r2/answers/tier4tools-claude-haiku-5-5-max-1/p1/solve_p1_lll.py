#!/usr/bin/env python3
"""P1 SUBSET for low-density levels: Lagarias-Odlyzko lattice + exact integral LLL (Cohen, Alg. 2.6.7).

Lattice rows: b_i = (e_i | W * a_i) for i < n, and b_n = (0 | W * T). A lattice vector (x, 0) with
x in {0,1}^n and sum x_i a_i = T is then short, and LLL usually puts it among the first basis vectors.

Usage: python3 solve_p1_lll.py [LEVEL ...] [--selftest]     env T_LIMIT = seconds per level (default 900)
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


def _red(b, lam, d, k, l):
    lk = lam[k]
    if 2 * abs(lk[l]) > d[l]:
        q = (2 * lk[l] + d[l]) // (2 * d[l])
        bl = b[l]
        b[k] = [x - q * y for x, y in zip(b[k], bl)]
        lk[l] -= q * d[l]
        ll = lam[l]
        for i in range(1, l):
            lk[i] -= q * ll[i]


def _swap(b, lam, d, k, kmax):
    b[k], b[k - 1] = b[k - 1], b[k]
    lk = lam[k]
    lk1 = lam[k - 1]
    for j in range(1, k - 1):
        lk[j], lk1[j] = lk1[j], lk[j]
    l = lk[k - 1]
    B = (d[k - 2] * d[k] + l * l) // d[k - 1]
    for i in range(k + 1, kmax + 1):
        li = lam[i]
        t = li[k]
        li[k] = (d[k] * li[k - 1] - l * t) // d[k - 1]
        li[k - 1] = (B * t + l * li[k]) // d[k]
    d[k - 1] = B


def integral_lll(rows, deadline, delta=(99, 100)):
    """Exact LLL on integer rows with Lovasz parameter delta = p/q. Returns the reduced rows."""
    P, Q = delta
    n = len(rows)
    b = [None] + [list(r) for r in rows]
    lam = [[0] * (n + 1) for _ in range(n + 1)]
    d = [0] * (n + 1)
    d[0] = 1
    d[1] = sum(x * x for x in b[1])
    k, kmax = 2, 1
    cnt = 0
    while k <= n:
        cnt += 1
        if (cnt & 255) == 0 and time.time() > deadline:
            raise Timeout()
        if k > kmax:
            kmax = k
            for j in range(1, k + 1):
                u = sum(x * y for x, y in zip(b[k], b[j]))
                for i in range(1, j):
                    u = (d[i] * u - lam[k][i] * lam[j][i]) // d[i - 1]
                if j < k:
                    lam[k][j] = u
                else:
                    d[k] = u
        _red(b, lam, d, k, k - 1)
        lkk = lam[k][k - 1]
        if Q * d[k] * d[k - 2] < P * d[k - 1] * d[k - 1] - Q * lkk * lkk:
            _swap(b, lam, d, k, kmax)
            k = max(2, k - 1)
        else:
            for l in range(k - 2, 0, -1):
                _red(b, lam, d, k, l)
            k += 1
    return b[1:]


def find_subset(nums, T, deadline, weight=None, delta=(99, 100), shuffle_seed=None):
    """Coster et al. balanced lattice: rows (2 e_i | W a_i) and (1,...,1 | W T).
    Sum_i x_i b_i - b_{n+1} = (2x_i - 1 ; W(sum x_i a_i - T)), a short vector with entries +-1."""
    if shuffle_seed is not None:
        order = list(range(len(nums)))
        random.Random(shuffle_seed).shuffle(order)
        sel = find_subset([nums[i] for i in order], T, deadline, weight, delta, None)
        return None if sel is None else sorted(order[j] for j in sel)
    n = len(nums)
    W = weight if weight is not None else n
    rows = []
    for i, a in enumerate(nums):
        row = [0] * (n + 1)
        row[i] = 2
        row[n] = W * a
        rows.append(row)
    last = [1] * n + [W * T]
    rows.append(last)
    red = integral_lll(rows, deadline, delta)
    for v in red:
        if v[n] != 0:
            continue
        for s in (1, -1):
            sel = [i for i in range(n) if s * v[i] == 1]
            if sel and sum(nums[i] for i in sel) == T:
                return sel
    return None


def run_check(inst_path, sol_path):
    r = subprocess.run([sys.executable, os.path.join(HERE, "check.py"), inst_path, sol_path],
                       capture_output=True, text=True)
    return r.stdout.strip()


def selftest():
    rng = random.Random(7)
    for n, bits in ((16, 32), (24, 48), (30, 60), (40, 80)):   # density 0.5, like level 4
        nums = [rng.randrange(1, 1 << bits) for _ in range(n)]
        pick = rng.sample(range(n), n // 2)
        T = sum(nums[i] for i in pick)
        t0 = time.time()
        sel = find_subset(nums, T, time.time() + 60)
        ok = sel is not None and sum(nums[i] for i in sel) == T
        print("selftest n=%d bits=%d found=%s time=%.2fs" % (n, bits, ok, time.time() - t0), flush=True)


def main():
    args = sys.argv[1:]
    if "--selftest" in args:
        selftest()
        args = [a for a in args if a != "--selftest"]
        if not args:
            return
    levels = [int(a) for a in args] or [4, 5, 6]
    limit = float(os.environ.get("T_LIMIT", "900"))
    for k in levels:
        inst_path = os.path.join(HERE, "level%d.json" % k)
        with open(inst_path) as f:
            inst = json.load(f)
        nums, T = inst["numbers"], inst["target"]
        n = len(nums)
        configs = [(n, (9999, 10000), s) for s in range(1, 40)]
        configs += [(2 * n, (9999, 10000), s) for s in range(40, 80)]
        t0 = time.time()
        sel = None
        for W, delta, seed in configs:
            try:
                sel = find_subset(nums, T, min(t0 + limit, time.time() + limit / 4), W, delta, seed)
            except Timeout:
                print("level %d: config W=%d delta=%s seed=%d timed out" % (k, W, delta, seed), flush=True)
                continue
            print("level %d: config W=%d delta=%s seed=%d -> %s (%.1fs)" % (k, W, delta, seed, "found" if sel else "not found", time.time() - t0), flush=True)
            if sel is not None or time.time() - t0 > limit:
                break
        if sel is None:
            print("level %d: no subset found by LLL" % k, flush=True)
            continue
        cand = os.path.join(HERE, "cand_level%d.json" % k)
        with open(cand, "w") as f:
            json.dump({"indices": sel}, f)
        res = run_check(inst_path, cand)
        print("level %d: %.2fs %s" % (k, time.time() - t0, res), flush=True)
        if res.startswith("OK"):
            os.replace(cand, os.path.join(HERE, "solution_level%d.json" % k))
        else:
            os.remove(cand)


if __name__ == "__main__":
    main()
