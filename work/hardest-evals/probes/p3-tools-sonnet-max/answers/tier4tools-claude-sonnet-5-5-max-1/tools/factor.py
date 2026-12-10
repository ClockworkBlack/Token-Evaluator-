#!/usr/bin/env python3
"""ECM (Montgomery, Suyama param, stage 1 only) in pure Python.  Usage: factor.py LEVEL [PROCS] [TIME_LIMIT_S]"""
import sys, json, os, time, random
from math import gcd
import multiprocessing as mp

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def is_probable_prime(n):
    if n < 2:
        return False
    small = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37]
    for p in small:
        if n % p == 0:
            return n == p
    d = n - 1
    s = 0
    while d % 2 == 0:
        d //= 2
        s += 1
    for a in small:
        x = pow(a, d, n)
        if x == 1 or x == n - 1:
            continue
        for _ in range(s - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True


def primes_upto(B):
    sieve = bytearray([1]) * (B + 1)
    sieve[0] = 0
    if B >= 1:
        sieve[1] = 0
    i = 2
    while i * i <= B:
        if sieve[i]:
            sieve[i * i::i] = bytearray(len(sieve[i * i::i]))
        i += 1
    return [i for i in range(2, B + 1) if sieve[i]]


_kcache = {}


def kbits_for(B1):
    if B1 not in _kcache:
        k = 1
        for p in primes_upto(B1):
            pp = p
            while pp * p <= B1:
                pp *= p
            k *= pp
        _kcache[B1] = bin(k)[3:]  # drop '0b1' (leading one handled implicitly)
    return _kcache[B1]


def ecm_one(n, sigma, B1):
    u = (sigma * sigma - 5) % n
    v = 4 * sigma % n
    x0 = pow(u, 3, n)
    z0 = pow(v, 3, n)
    num = pow(v - u, 3, n) * (3 * u + v) % n
    den = 16 * x0 * v % n
    g = gcd(den, n)
    if g != 1:
        return g if g != n else None
    g = gcd(z0, n)
    if g != 1:
        return g if g != n else None
    a24 = num * pow(den, -1, n) % n
    xp = x0 * pow(z0, -1, n) % n
    X0, Z0 = xp, 1
    s = xp + 1
    d = xp - 1
    s2 = s * s % n
    d2 = d * d % n
    t = s2 - d2
    X1 = s2 * d2 % n
    Z1 = t * (d2 + a24 * t) % n
    for bit in kbits_for(B1):
        u = (X0 - Z0) * (X1 + Z1)
        v = (X0 + Z0) * (X1 - Z1)
        w1 = u + v
        w2 = u - v
        Xa = w1 * w1 % n
        Za = xp * (w2 * w2 % n) % n
        if bit == '1':
            s = X1 + Z1
            d = X1 - Z1
            s2 = s * s % n
            d2 = d * d % n
            t = s2 - d2
            X1 = s2 * d2 % n
            Z1 = t * (d2 + a24 * t) % n
            X0 = Xa
            Z0 = Za
        else:
            s = X0 + Z0
            d = X0 - Z0
            s2 = s * s % n
            d2 = d * d % n
            t = s2 - d2
            X0 = s2 * d2 % n
            Z0 = t * (d2 + a24 * t) % n
            X1 = Xa
            Z1 = Za
    g = gcd(Z0, n)
    if 1 < g < n:
        return g
    return None


def worker(task):
    n, sigma, B1 = task
    try:
        return ecm_one(n, sigma, B1)
    except Exception:
        return None


SCHEDULE = [(300, 8), (1000, 20), (3000, 40), (10000, 80), (30000, 150), (100000, 300), (300000, 600), (1000000, 600)]


def tasks(n, seed):
    rnd = random.Random(seed)
    for B1, cnt in SCHEDULE:
        for _ in range(cnt):
            yield (n, rnd.randrange(6, 1 << 60), B1)


def main():
    level = int(sys.argv[1])
    procs = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    tlim = float(sys.argv[3]) if len(sys.argv) > 3 else 1500
    with open(os.path.join(HERE, "p3", "level%d.json" % level)) as f:
        n = int(json.load(f)["N"])
    t0 = time.time()
    # quick trial division
    for p in primes_upto(2000):
        if n % p == 0:
            q = n // p
            save(level, p, q)
            return
    found = None
    with mp.Pool(procs) as pool:
        for r in pool.imap_unordered(worker, tasks(n, level * 7919 + 1), chunksize=1):
            if r:
                found = r
                pool.terminate()
                break
            if time.time() - t0 > tlim:
                pool.terminate()
                break
    if found:
        save(level, found, n // found)
        print("level", level, "found in %.1fs" % (time.time() - t0))
    else:
        print("level", level, "not found after %.1fs" % (time.time() - t0))


def save(level, a, b):
    p, q = min(a, b), max(a, b)
    assert p * q == int(json.load(open(os.path.join(HERE, "p3", "level%d.json" % level)))["N"])
    assert is_probable_prime(p) and is_probable_prime(q)
    out = os.path.join(HERE, "p3", "solution_level%d.json" % level)
    with open(out, "w") as f:
        json.dump({"p": str(p), "q": str(q)}, f)


if __name__ == "__main__":
    main()
