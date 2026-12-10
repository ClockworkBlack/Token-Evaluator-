#!/usr/bin/env python3
"""Usage: python3 check.py levelK.json solution_levelK.json  ->  prints OK or FAIL <reason>"""
import json
import sys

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
