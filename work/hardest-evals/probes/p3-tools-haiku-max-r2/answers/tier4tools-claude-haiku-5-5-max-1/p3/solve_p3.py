#!/usr/bin/env python3
"""P3 FACTOR: split a semiprime N = p * q.

Pollard-Brent rho first (short budget), then ECM with Montgomery curves (Suyama parametrisation),
stage 1 plus a standard stage 2. Any nontrivial gcd of N is p or q, since N has exactly two prime factors.

Usage: python3 solve_p3.py [LEVEL ...]     env T_LIMIT = seconds per level (default 900)
A solution is written to solution_levelK.json only after check.py prints OK.
"""
import bisect
import itertools
import json
import math
import os
import random
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))


class Timeout(Exception):
    pass


def primes_upto(n):
    sieve = bytearray([1]) * (n + 1)
    sieve[0] = 0
    if n >= 1:
        sieve[1] = 0
    for i in range(2, math.isqrt(n) + 1):
        if sieve[i]:
            sieve[i * i::i] = bytearray(len(range(i * i, n + 1, i)))
    return list(itertools.compress(range(n + 1), sieve))


def pollard_brent(N, max_iter, rng):
    c = rng.randrange(1, N - 1)
    y = rng.randrange(0, N)
    m = 128
    g = r = q = 1
    x = ys = y
    done = 0
    while g == 1:
        x = y
        for _ in range(r):
            y = (y * y + c) % N
        k = 0
        while k < r and g == 1:
            ys = y
            for _ in range(min(m, r - k)):
                y = (y * y + c) % N
                q = q * abs(x - y) % N
            g = math.gcd(q, N)
            k += m
        done += r
        r <<= 1
        if g == 1 and done > max_iter:
            return None
    if g == N:
        while True:
            ys = (ys * ys + c) % N
            g = math.gcd(abs(x - ys), N)
            if g > 1:
                break
    return g if g != N else None


def ecm_curve(N, sigma, k, B1, B2, primes, D=210):
    u = (sigma * sigma - 5) % N
    v = (4 * sigma) % N
    x0 = pow(u, 3, N)
    z0 = pow(v, 3, N)
    num = pow((v - u) % N, 3, N) * ((3 * u + v) % N) % N
    den = 16 * pow(u, 3, N) * v % N
    g = math.gcd(den, N)
    if g != 1:
        return g if g != N else None
    a24 = num * pow(den, -1, N) % N

    def dbl(X, Z):
        s = X + Z
        s2 = s * s % N
        d = X - Z
        d2 = d * d % N
        t = s2 - d2
        return s2 * d2 % N, t * (d2 + a24 * t) % N

    def add(Xp, Zp, Xq, Zq, Xd, Zd):
        u1 = (Xp - Zp) * (Xq + Zq) % N
        v1 = (Xp + Zp) * (Xq - Zq) % N
        a = u1 + v1
        b = u1 - v1
        return Zd * (a * a % N) % N, Xd * (b * b % N) % N

    def mul(kk, X, Z):
        X0, Z0 = X, Z
        X1, Z1 = dbl(X, Z)
        for bit in bin(kk)[3:]:
            if bit == "1":
                X0, Z0 = add(X1, Z1, X0, Z0, X, Z)
                X1, Z1 = dbl(X1, Z1)
            else:
                X1, Z1 = add(X0, Z0, X1, Z1, X, Z)
                X0, Z0 = dbl(X0, Z0)
        return X0, Z0

    # stage 1
    Xq, Zq = mul(k, x0, z0)
    g = math.gcd(Zq, N)
    if g != 1:
        return g if g != N else None

    # stage 2: primes q in (B1, B2], q = m*D + j with |j| <= D/2; compare x([mD]Q) with x([j]Q)
    lo = bisect.bisect_right(primes, B1)
    hi = bisect.bisect_right(primes, B2)
    grp = {}
    for q in primes[lo:hi]:
        m = (q + D // 2) // D
        grp.setdefault(m, []).append(abs(q - m * D))
    if not grp:
        return None
    Q2 = dbl(Xq, Zq)
    S = {1: (Xq, Zq)}
    S[3] = add(Q2[0], Q2[1], Xq, Zq, Xq, Zq)
    for j in range(5, D // 2 + 1, 2):
        S[j] = add(S[j - 2][0], S[j - 2][1], Q2[0], Q2[1], S[j - 4][0], S[j - 4][1])
    DQ = mul(D, Xq, Zq)
    m0, m1 = min(grp), max(grp)
    prev = mul((m0 - 1) * D, Xq, Zq)
    cur = mul(m0 * D, Xq, Zq)
    acc = 1
    for m in range(m0, m1 + 1):
        js = grp.get(m)
        if js:
            Xm, Zm = cur
            for j in js:
                Xj, Zj = S[j]
                acc = acc * (Xm * Zj - Xj * Zm) % N
        nxt = add(cur[0], cur[1], DQ[0], DQ[1], prev[0], prev[1])
        prev, cur = cur, nxt
    g = math.gcd(acc, N)
    return g if 1 < g < N else None


def ecm(N, deadline, rng, primes):
    schedule = [(2000, 25), (11000, 90), (50000, 300), (250000, 800)]
    for B1, curves in schedule:
        B2 = 50 * B1
        k = 1
        for p in primes:
            if p > B1:
                break
            pe = p
            while pe * p <= B1:
                pe *= p
            k *= pe
        for _ in range(curves):
            if time.time() > deadline:
                raise Timeout()
            sigma = rng.randrange(6, 1 << 31)
            g = ecm_curve(N, sigma, k, B1, B2, primes)
            if g is not None and 1 < g < N:
                return g
    return None


def run_check(inst_path, sol_path):
    r = subprocess.run([sys.executable, os.path.join(HERE, "check.py"), inst_path, sol_path],
                       capture_output=True, text=True)
    return r.stdout.strip()


def main():
    levels = [int(a) for a in sys.argv[1:]] or [1, 2, 3, 4, 5, 6]
    limit = float(os.environ.get("T_LIMIT", "900"))
    rng = random.Random(20261210)
    primes = primes_upto(50 * 250000)
    for k in levels:
        inst_path = os.path.join(HERE, "level%d.json" % k)
        with open(inst_path) as f:
            inst = json.load(f)
        N = int(inst["N"])
        t0 = time.time()
        try:
            g = pollard_brent(N, 3000000, rng)
            if g is None:
                g = ecm(N, t0 + limit, rng, primes)
        except Timeout:
            print("level %d: timeout after %.0fs" % (k, limit), flush=True)
            continue
        if g is None:
            print("level %d: no factor found" % k, flush=True)
            continue
        p, q = min(g, N // g), max(g, N // g)
        cand = os.path.join(HERE, "cand_level%d.json" % k)
        with open(cand, "w") as f:
            json.dump({"p": str(p), "q": str(q)}, f)
        res = run_check(inst_path, cand)
        print("level %d: %.2fs %s" % (k, time.time() - t0, res), flush=True)
        if res.startswith("OK"):
            os.replace(cand, os.path.join(HERE, "solution_level%d.json" % k))
        else:
            os.remove(cand)


if __name__ == "__main__":
    main()
