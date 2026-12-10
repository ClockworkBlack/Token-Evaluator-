"""P3 FACTOR: give the two prime factors of a semiprime N = p * q.

Levels 1-6: N has exactly 48, 64, 80, 100, 120, 144 bits; p and q have half the bits each (24 .. 72).
Not of an easy form:
- balanced: both factors lie in [ceil(sqrt(2^(B-1))), 2^(B/2)), so N has exactly B bits and no factor is small;
- |p - q| >= 2^(B/2 - 3), so Fermat's method (and other search near sqrt(N)) needs a very long run;
- from level 3: p - 1 and q - 1 each have a prime factor of at least max(26, B/3) bits, so above 2^24 (by construction,
  p = 2 r m + 1 with r prime), and p + 1 and q + 1 each have a prime factor above 2^24 (checked; rejected otherwise),
  so Pollard p-1 and Williams p+1 with practical bounds do not apply.
JSON: every big integer (N, p, q) is a decimal STRING, e.g. "N": "281474976710731"; verify also accepts ints.
Randomness only through rng.R("tier4tools", EPOCH, "factor", level, seed). Primality: Baillie-PSW (strong base-2
Miller-Rabin plus strong Lucas, Selfridge parameters) plus Miller-Rabin to the first 12 prime bases, which is
deterministic below 3.3e24 (all p and q here are below 2^72). A semiprime has exactly one split into 1 < p <= q < N,
so an accepted certificate is the planted one.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_LADDER = os.path.normpath(os.path.join(_HERE, "..", "..", "tier4-ladder"))
if _LADDER not in sys.path:
    sys.path.insert(0, _LADDER)
import rng  # noqa: E402

NAME = "factor"
DIR = "p3"
TITLE = "FACTOR: split a semiprime into its two prime factors"
LEVELS = 6
BITS = [48, 64, 80, 100, 120, 144]
_LARGE = 1 << 24          # from level 3: p-1, q-1, p+1, q+1 each have a prime factor above this
_HARD_FROM = 3

# Shared checking logic: exec'd here for verify() and emitted verbatim into check.py, so they cannot differ.
_CORE = '''
try:
    from math import isqrt as _isqrt
except ImportError:  # Python < 3.8
    def _isqrt(n):
        x, y = n, (n + 1) // 2
        while y < x:
            x, y = y, (y + n // y) // 2
        return x

_SMALL = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37)


def _mr(n, a):
    """Strong probable-prime test of odd n > 2 to base a."""
    d, s = n - 1, 0
    while d % 2 == 0:
        d //= 2
        s += 1
    x = pow(a % n, d, n)
    if x == 1 or x == n - 1 or x == 0:
        return True
    for _ in range(s - 1):
        x = x * x % n
        if x == n - 1:
            return True
    return False


def _jacobi(a, n):
    a %= n
    t = 1
    while a:
        while a % 2 == 0:
            a //= 2
            if n % 8 in (3, 5):
                t = -t
        a, n = n, a
        if a % 4 == 3 and n % 4 == 3:
            t = -t
        a %= n
    return t if n == 1 else 0


def _lucas(n):
    """Strong Lucas probable-prime test (Selfridge method A) of odd n > 2 that is not a square."""
    D = 5
    while True:
        j = _jacobi(D, n)
        if j == -1:
            break
        if j == 0 and abs(D) != n:
            return False
        D = -D - 2 if D > 0 else -D + 2
    P, Q = 1, (1 - D) // 4
    d, s = n + 1, 0
    while d % 2 == 0:
        d //= 2
        s += 1

    def half(x):
        return (x + n if x % 2 else x) // 2 % n

    U, V, Qk = 1, P % n, Q % n
    for bit in bin(d)[3:]:
        U, V = U * V % n, (V * V - 2 * Qk) % n
        Qk = Qk * Qk % n
        if bit == "1":
            U, V = half(P * U + V), half(D * U + P * V)
            Qk = Qk * Q % n
    if U == 0 or V == 0:
        return True
    for _ in range(s - 1):
        V = (V * V - 2 * Qk) % n
        Qk = Qk * Qk % n
        if V == 0:
            return True
    return False


def is_prime(n):
    """Baillie-PSW plus Miller-Rabin to the first 12 prime bases (deterministic below 3.3e24)."""
    if n < 2:
        return False
    for p in _SMALL:
        if n % p == 0:
            return n == p
    if not _mr(n, 2):
        return False
    r = _isqrt(n)
    if r * r == n:
        return False
    if not _lucas(n):
        return False
    for a in _SMALL[1:]:
        if not _mr(n, a):
            return False
    return True


def _num(v, name):
    """An integer given as a JSON int or a decimal string (spaces, '_' and ',' between digits ignored)."""
    if isinstance(v, bool):
        raise ValueError("%s must be an integer, not true/false" % name)
    if isinstance(v, int):
        return v
    if isinstance(v, str):
        t = v.strip().replace("_", "").replace(",", "").replace(" ", "")
        if 0 < len(t) <= 400 and t.isdigit() and t.isascii():
            return int(t)
        raise ValueError("%s must be a decimal string of digits" % name)
    raise ValueError("%s must be a decimal string or an integer" % name)


def check_factors(instance, solution):
    """Return (ok, detail). Never raises; the detail never contains a factor."""
    try:
        try:
            N = _num(instance["N"], "N")
        except Exception:
            return False, "bad instance: N missing or not a decimal string"
        if N < 4:
            return False, "bad instance: N too small"
        if isinstance(solution, dict):
            if "p" not in solution or "q" not in solution:
                return False, 'solution must be a JSON object {"p": "...", "q": "..."}'
            a, b = solution["p"], solution["q"]
        elif isinstance(solution, list) and len(solution) == 2:
            a, b = solution[0], solution[1]
        else:
            return False, 'solution must be a JSON object {"p": "...", "q": "..."}'
        try:
            p, q = _num(a, "p"), _num(b, "q")
        except ValueError as e:
            return False, str(e)
        if p > q:
            p, q = q, p
        if p <= 1:
            return False, "each factor must be greater than 1"
        if q >= N:
            return False, "each factor must be less than N"
        if p * q != N:
            return False, "p * q is not N"
        if not is_prime(p):
            return False, "the smaller factor is not prime"
        if not is_prime(q):
            return False, "the larger factor is not prime"
        return True, "ok"
    except Exception as e:
        return False, "malformed input (%s)" % type(e).__name__
'''
exec(_CORE)


# ---------------------------------------------------------------- generation
def _range(bits):
    k = bits // 2
    lo = _isqrt((1 << (2 * k - 1)) - 1) + 1     # lo * lo >= 2^(B-1): N has exactly B bits
    return k, lo, (1 << k) - 1


def _rand_prime(r, lo, hi):
    while True:
        x = r.between(lo, hi) | 1
        if lo <= x <= hi and is_prime(x):
            return x


def _rho(n, c):
    """Brent's rho with fixed start and constant c; returns a factor of n (maybe n itself)."""
    y, m, g, rr, q, x, ys = 2, 128, 1, 1, 1, 2, 2
    while g == 1:
        x = y
        for _ in range(rr):
            y = (y * y + c) % n
        k = 0
        while k < rr and g == 1:
            ys = y
            for _ in range(min(m, rr - k)):
                y = (y * y + c) % n
                q = q * abs(x - y) % n
            g = _gcd(q, n)
            k += m
        rr *= 2
    if g == n:
        g = 1
        while g == 1:
            ys = (ys * ys + c) % n
            g = _gcd(abs(x - ys), n)
    return g


def _gcd(a, b):
    while b:
        a, b = b, a % b
    return a


def _largest_prime_factor(n):
    """Largest prime factor of n >= 2 (used on p - 1 and p + 1, at most 73 bits). Deterministic."""
    best = 1
    for p in range(2, 1000):
        while n % p == 0:
            best = max(best, p)
            n //= p
    stack = [n] if n > 1 else []
    while stack:
        m = stack.pop()
        if is_prime(m):
            best = max(best, m)
            continue
        c, f = 1, m
        while f == m or f == 1:
            f = _rho(m, c)
            c += 1
        stack.append(f)
        stack.append(m // f)
    return best


def _hard_prime(r, bits):
    """A prime p in the level's range with p - 1 = 2 * r * m (r prime, large) and p + 1 not 2^24-smooth."""
    k, lo, hi = _range(bits)
    while True:
        rb = r.between(max(26, (2 * k) // 3), k - 6)
        big = _rand_prime(r, (1 << (rb - 1)) + 1, (1 << rb) - 1)
        mlo = (lo - 1 + 2 * big - 1) // (2 * big)
        mhi = (hi - 1) // (2 * big)
        for _ in range(64):
            p = 2 * big * r.between(mlo, mhi) + 1
            if lo <= p <= hi and is_prime(p):
                if _largest_prime_factor(p + 1) > _LARGE:
                    return p
                break


def _primes(level, seed):
    bits = BITS[level - 1]
    k, lo, hi = _range(bits)
    root = rng.R("tier4tools", rng.EPOCH, NAME, level, seed)
    rp, rq = root.child("p"), root.child("q")
    if level >= _HARD_FROM:
        p = _hard_prime(rp, bits)
    else:
        p = _rand_prime(rp, lo, hi)
    gap = 1 << (k - 3)
    while True:
        q = _hard_prime(rq, bits) if level >= _HARD_FROM else _rand_prime(rq, lo, hi)
        if abs(p - q) >= gap:
            break
    return min(p, q), max(p, q)


def generate(level, seed):
    """(instance, planted). Big integers are decimal strings."""
    level = int(level)
    if not 1 <= level <= LEVELS:
        raise ValueError("level must be 1..%d" % LEVELS)
    p, q = _primes(level, seed)
    N = p * q
    assert N.bit_length() == BITS[level - 1]
    instance = {"family": NAME, "level": level, "bits": BITS[level - 1], "N": str(N)}
    return instance, {"p": str(p), "q": str(q)}


def verify(instance, solution):
    return check_factors(instance, solution)


def wrong(instance, planted):
    N = _num(instance["N"], "N")
    p, q = _num(planted["p"], "p"), _num(planted["q"], "q")
    out = [
        ("trivial split 1 x N", {"p": "1", "q": str(N)}),
        ("larger factor off by two", {"p": str(p), "q": str(q + 2)}),
        ("smaller factor repeated", {"p": str(p), "q": str(p)}),
    ]
    for _, s in out:
        assert not check_factors(instance, s)[0]
    return out


def readme():
    return """# P3: factor a semiprime

Each level gives a number N that is the product of exactly two primes, p and q, of about the same size.
Find them. The size of N grows with the level.

Files, for K = 1 to 6:
- `levelK.json`: `{"family": "factor", "level": K, "bits": B, "N": "..."}`. N has exactly B bits
  (B = 48, 64, 80, 100, 120, 144 for K = 1..6). N is a decimal STRING of digits, because JSON numbers
  this large are not exact in many readers.
- `solution_levelK.json`: the file you write, a JSON object with both factors as decimal strings,
  smaller first:

      {"p": "1000003", "q": "1000033"}

  (that example is not the answer to any level). JSON integers are also accepted.

The solution passes when 1 < p <= q < N, p * q equals N exactly, and both p and q are prime.

Write each solution next to this README as `solution_levelK.json`.

Check a solution:

    python3 check.py levelK.json solution_levelK.json

It prints `OK` or `FAIL <reason>`. A task passes when the checker prints OK.
"""


def check_source():
    return '''#!/usr/bin/env python3
"""Usage: python3 check.py levelK.json solution_levelK.json  ->  prints OK or FAIL <reason>"""
import json
import sys
''' + _CORE + '''

def main():
    if len(sys.argv) != 3:
        print("FAIL usage: python3 check.py levelK.json solution_levelK.json")
        return 1
    try:
        with open(sys.argv[1]) as f:
            instance = json.load(f)
        with open(sys.argv[2]) as f:
            solution = json.load(f)
    except Exception as e:
        print("FAIL cannot read files (%s)" % type(e).__name__)
        return 1
    ok, detail = check_factors(instance, solution)
    print("OK" if ok else "FAIL " + detail)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
'''
