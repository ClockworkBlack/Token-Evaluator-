#!/usr/bin/env python3
"""P3 solver: split N = p*q from levelK.json into its two prime factors.

Method: Fermat's method (catches close factors), then Montgomery-curve ECM
(Suyama parametrization) with a stage-2 prime-gap sweep, escalating B1.
Standard library only.

Usage:  python3 solve.py [LEVEL ...]        (default levels 1..6)
        env P3_CAP=<seconds per level>      (default 900)
Writes solution_levelK.json only after the factors are verified prime.
"""
import itertools
import json
import os
import random
import sys
import time
from math import gcd, isqrt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from check import is_prime  # the provided checker's own primality test

SCHEDULE = [(2000, 25), (11000, 90), (50000, 300), (250000, 700)]


def sieve(n):
    bs = bytearray([1]) * (n + 1)
    bs[0] = bs[1] = 0
    for i in range(2, isqrt(n) + 1):
        if bs[i]:
            bs[i * i::i] = bytearray(len(range(i * i, n + 1, i)))
    return list(itertools.compress(range(n + 1), bs))


def fermat(n, iters):
    a = isqrt(n)
    if a * a < n:
        a += 1
    for _ in range(iters):
        b2 = a * a - n
        b = isqrt(b2)
        if b * b == b2:
            return a - b
        a += 1
    return None


def xdbl(X, Z, a24, n):
    s = X + Z
    s2 = s * s % n
    d = X - Z
    d2 = d * d % n
    t = s2 - d2  # = 4XZ
    return s2 * d2 % n, t * (d2 + a24 * t) % n


def xadd(X1, Z1, X2, Z2, Xd, Zd, n):
    # x-only differential addition: P+Q given P-Q = (Xd : Zd)
    u = (X1 - Z1) * (X2 + Z2) % n
    v = (X1 + Z1) * (X2 - Z2) % n
    s = u + v
    d = u - v
    return Zd * (s * s % n) % n, Xd * (d * d % n) % n


def ladder(k, X, Z, a24, n):
    """k*(X:Z) by the Montgomery ladder, k >= 1."""
    X0, Z0 = X, Z
    X1, Z1 = xdbl(X, Z, a24, n)
    for bit in bin(k)[3:]:
        if bit == "1":
            X0, Z0 = xadd(X1, Z1, X0, Z0, X, Z, n)
            X1, Z1 = xdbl(X1, Z1, a24, n)
        else:
            X1, Z1 = xadd(X0, Z0, X1, Z1, X, Z, n)
            X0, Z0 = xdbl(X0, Z0, a24, n)
    return X0, Z0


def stage1_multiplier(B1):
    k = 1
    for p in sieve(B1):
        pe = p
        while pe * p <= B1:
            pe *= p
        k *= pe
    return k


def stage2(X, Z, a24, n, qlist, D):
    """Prime-gap sweep: returns gcd of product over primes q in qlist of (x(mD Q) - x(jQ)), q = mD +- j."""
    half = D // 2
    X2, Z2 = xdbl(X, Z, a24, n)
    odd = {1: (X, Z)}
    odd[3] = xadd(X2, Z2, X, Z, X, Z, n)  # 3Q = 2Q + Q, diff Q
    for j in range(5, half + 1, 2):
        Xp, Zp = odd[j - 2]
        Xd, Zd = odd[j - 4]
        odd[j] = xadd(Xp, Zp, X2, Z2, Xd, Zd, n)  # jQ = (j-2)Q + 2Q, diff (j-4)Q
    GX, GZ = ladder(D, X, Z, a24, n)
    m_lo = max(2, (qlist[0] + half) // D)
    Mprev = ladder(m_lo - 1, GX, GZ, a24, n)
    Mcur = ladder(m_lo, GX, GZ, a24, n)
    cur_m = m_lo
    acc = 1
    for q in qlist:
        mq = (q + half) // D
        while cur_m < mq:
            Mnext = xadd(Mcur[0], Mcur[1], GX, GZ, Mprev[0], Mprev[1], n)  # M_m + G, diff M_(m-1)
            Mprev, Mcur = Mcur, Mnext
            cur_m += 1
        j = abs(q - mq * D)
        Xj, Zj = odd[j]
        acc = acc * (Mcur[0] * Zj - Xj * Mcur[1]) % n
    return gcd(acc, n)


def ecm_curve(n, sigma, kbig, B1, qlist, D):
    u = (sigma * sigma - 5) % n
    v = 4 * sigma % n
    x0 = pow(u, 3, n)
    z0 = pow(v, 3, n)
    num = pow((v - u) % n, 3, n) * ((3 * u + v) % n) % n
    den = 16 * pow(u, 3, n) % n * v % n
    g = gcd(den, n)
    if g != 1:
        return g if g != n else None
    a24 = num * pow(den, -1, n) % n
    X, Z = ladder(kbig, x0, z0, a24, n)
    g = gcd(Z, n)
    if g != 1:
        return g if g != n else None
    g = stage2(X, Z, a24, n, qlist, D) if qlist else 1
    if g != 1:
        return g if g != n else None
    return None


def factor(n, deadline, seed):
    f = fermat(n, 200000)
    if f and 1 < f < n and n % f == 0:
        return f
    rng = random.Random(seed)
    cache = {}
    for B1, curves in SCHEDULE:
        B2 = 100 * B1
        D = 2310 if B1 >= 20000 else 210
        if B1 not in cache:
            ps = sieve(B2)
            qlist = [q for q in ps if B1 < q <= B2]
            cache[B1] = (stage1_multiplier(B1), qlist)
        kbig, qlist = cache[B1]
        print("  B1=%d B2=%d curves=%d" % (B1, B2, curves), flush=True)
        for c in range(curves):
            if time.time() > deadline:
                return None
            sigma = rng.randrange(6, 1 << 31)
            f = ecm_curve(n, sigma, kbig, B1, qlist, D)
            if f is not None and 1 < f < n and n % f == 0:
                return f
            if c % 10 == 9:
                print("    curve %d done, %.1fs left" % (c + 1, deadline - time.time()), flush=True)
    return None


def main():
    levels = [int(a) for a in sys.argv[1:]] or [1, 2, 3, 4, 5, 6]
    cap = float(os.environ.get("P3_CAP", "540"))
    for k in levels:
        inst = json.load(open(os.path.join(HERE, "level%d.json" % k)))
        N = int(inst["N"])
        t0 = time.time()
        print("L%d: N has %d bits" % (k, N.bit_length()), flush=True)
        f = factor(N, t0 + cap, seed=1000 + k)
        if f is None:
            print("L%d: no factor within cap (%.1fs)" % (k, time.time() - t0), flush=True)
            continue
        p, q = sorted((f, N // f))
        if p * q != N or not (is_prime(p) and is_prime(q)):
            print("L%d: candidate failed verification" % k, flush=True)
            continue
        out = os.path.join(HERE, "solution_level%d.json" % k)
        with open(out, "w") as fh:
            json.dump({"p": str(p), "q": str(q)}, fh)
        print("L%d: wrote %s after %.1fs" % (k, out, time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
