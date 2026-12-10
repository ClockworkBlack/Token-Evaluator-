"""Reference solver for P3 FACTOR (pure Python, stdlib only, deterministic).

Order: trial division, Pollard rho (Brent, short budget), Pollard p-1 (short budget), then elliptic-curve
method (Montgomery curves, Suyama parametrisation, prime-power stage 1 and a baby-step giant-step stage 2)
with growing bounds until the time limit. It uses only instance["N"].
"""
import math
import time

_TRIAL = 20000


def _small_primes(limit):
    s = bytearray([1]) * (limit + 1)
    s[0:2] = b"\x00\x00"
    for i in range(2, int(limit ** 0.5) + 1):
        if s[i]:
            s[i * i::i] = bytearray(len(range(i * i, limit + 1, i)))
    return s


_SIEVE_CACHE = {}


def _sieve(limit):
    s = _SIEVE_CACHE.get(limit)
    if s is None:
        s = _small_primes(limit)
        _SIEVE_CACHE.clear()
        _SIEVE_CACHE[limit] = s
    return s


def is_prime(n):
    """Miller-Rabin to the first 13 prime bases (deterministic below 3.3e24) plus 8 more bases above that."""
    if n < 2:
        return False
    bases = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73)
    for p in bases:
        if n % p == 0:
            return n == p
    d, s = n - 1, 0
    while d % 2 == 0:
        d //= 2
        s += 1
    for a in bases:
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


class _Timeout(Exception):
    pass


# ---------------------------------------------------------------- Pollard rho (Brent)
def _rho(n, c, deadline, max_iter):
    y, m, g, r, q, x, ys = 2, 256, 1, 1, 1, 2, 2
    it = 0
    while g == 1:
        x = y
        for _ in range(r):
            y = (y * y + c) % n
        k = 0
        while k < r and g == 1:
            ys = y
            for _ in range(min(m, r - k)):
                y = (y * y + c) % n
                q = q * (x - y) % n
            g = math.gcd(q, n)
            k += m
        it += r
        r *= 2
        if time.time() > deadline or it > max_iter:
            return None
    if g == n:
        g = 1
        while g == 1:
            ys = (ys * ys + c) % n
            g = math.gcd(x - ys, n)
    return g if 1 < g < n else None


# ---------------------------------------------------------------- Pollard p-1
def _pm1(n, B1, deadline):
    sv = _sieve(B1)
    a = 2
    lg = math.log(B1)
    cnt = 0
    for p in range(2, B1 + 1):
        if sv[p]:
            a = pow(a, p ** int(lg / math.log(p)), n)
            cnt += 1
            if cnt % 2000 == 0:
                g = math.gcd(a - 1, n)
                if 1 < g < n:
                    return g
                if g == n or time.time() > deadline:
                    return None
    g = math.gcd(a - 1, n)
    return g if 1 < g < n else None


# ---------------------------------------------------------------- ECM (Montgomery curves)
def _ladder(k, X, Z, n, a24):
    """[k](X:Z) by the Montgomery ladder."""
    if k == 1:
        return X, Z
    X1, Z1 = X, Z
    s, d = (X + Z) % n, (X - Z) % n
    s, d = s * s % n, d * d % n
    t = s - d
    X2, Z2 = s * d % n, t * (d + a24 * t) % n
    for bit in bin(k)[3:]:
        # P1 + P2 (difference P), and double one of them
        da = (X1 - Z1) * (X2 + Z2) % n
        cb = (X1 + Z1) * (X2 - Z2) % n
        Xa, Za = Z * (da + cb) ** 2 % n, X * (da - cb) ** 2 % n
        if bit == "1":
            s, d = (X2 + Z2) % n, (X2 - Z2) % n
            s, d = s * s % n, d * d % n
            t = s - d
            X1, Z1 = Xa, Za
            X2, Z2 = s * d % n, t * (d + a24 * t) % n
        else:
            s, d = (X1 + Z1) % n, (X1 - Z1) % n
            s, d = s * s % n, d * d % n
            t = s - d
            X1, Z1 = s * d % n, t * (d + a24 * t) % n
            X2, Z2 = Xa, Za
    return X1, Z1


def _xadd(X1, Z1, X2, Z2, Xd, Zd, n):
    da = (X1 - Z1) * (X2 + Z2) % n
    cb = (X1 + Z1) * (X2 - Z2) % n
    return Zd * (da + cb) ** 2 % n, Xd * (da - cb) ** 2 % n


def _xdbl(X, Z, n, a24):
    s, d = (X + Z) % n, (X - Z) % n
    s, d = s * s % n, d * d % n
    t = s - d
    return s * d % n, t * (d + a24 * t) % n


class _Plan(object):
    """Prime powers for stage 1 and the (m, [j]) pairs for stage 2, built once per (B1, B2)."""

    def __init__(self, B1, B2, D):
        sv = _sieve(B2)
        self.B1, self.B2, self.D = B1, B2, D
        lg = math.log(B1)
        self.stage1 = [p ** int(lg / math.log(p)) for p in range(2, B1 + 1) if sv[p]]
        self.js = [j for j in range(1, D // 2, 2) if math.gcd(j, D) == 1]
        idx = dict((j, i) for i, j in enumerate(self.js))
        groups = {}
        for p in range(B1 + 1, B2 + 1):
            if sv[p]:
                m = (p + D // 2) // D
                groups.setdefault(m, []).append(idx[abs(p - m * D)])
        self.m0 = max(2, min(groups))
        self.m1 = max(groups)
        self.groups = groups


def _ecm_curve(n, sigma, plan, deadline):
    u = (sigma * sigma - 5) % n
    v = 4 * sigma % n
    X, Z = pow(u, 3, n), pow(v, 3, n)
    den = 16 * X * v % n
    g = math.gcd(den, n)
    if g != 1:
        return g if g < n else None
    a24 = pow(v - u, 3, n) * (3 * u + v) * pow(den, -1, n) % n
    # stage 1
    cnt = 0
    for pk in plan.stage1:
        X, Z = _ladder(pk, X, Z, n, a24)
        cnt += 1
        if cnt % 512 == 0 and time.time() > deadline:
            raise _Timeout()
    g = math.gcd(Z, n)
    if g != 1:
        return g if g < n else None
    # stage 2: baby steps [j]Q for odd j < D/2 coprime to D, normalised to Z = 1
    D = plan.D
    Q2X, Q2Z = _xdbl(X, Z, n, a24)
    pts = {1: (X, Z)}
    pX, pZ, qX, qZ = X, Z, X, Z      # [j], [j-2]
    j = 1
    jmax = D // 2
    while j + 2 < jmax:
        if j == 1:
            nX, nZ = _xadd(X, Z, Q2X, Q2Z, X, Z, n)
        else:
            nX, nZ = _xadd(pX, pZ, Q2X, Q2Z, qX, qZ, n)
        qX, qZ, pX, pZ = pX, pZ, nX, nZ
        j += 2
        pts[j] = (nX, nZ)
    bx = []
    for jj in plan.js:
        bX, bZ = pts[jj]
        g = math.gcd(bZ, n)
        if g != 1:
            return g if g < n else None
        bx.append(bX * pow(bZ, -1, n) % n)
    # giant steps R_m = [m D]Q
    TX, TZ = _ladder(D, X, Z, n, a24)
    RX, RZ = _ladder(plan.m0 * D, X, Z, n, a24)
    SX, SZ = _ladder((plan.m0 - 1) * D, X, Z, n, a24)
    acc = 1
    groups = plan.groups
    for m in range(plan.m0, plan.m1 + 1):
        lst = groups.get(m)
        if lst:
            for i in lst:
                acc = acc * (RX - bx[i] * RZ) % n
        nX, nZ = _xadd(RX, RZ, TX, TZ, SX, SZ, n)
        SX, SZ, RX, RZ = RX, RZ, nX, nZ
        if (m & 255) == 0 and time.time() > deadline:
            raise _Timeout()
    g = math.gcd(acc, n)
    return g if 1 < g < n else None


# (B1, B2, D, curves) roughly following the usual ECM tables for 15, 20, 25, 30, 35 digit factors
_SCHEDULE = [(2000, 150000, 210, 25), (11000, 1100000, 2310, 90), (50000, 5000000, 2310, 300),
             (250000, 25000000, 2310, 700), (1000000, 100000000, 2310, 10 ** 9)]


def _ecm(n, deadline):
    sigma = 6
    for B1, B2, D, curves in _SCHEDULE:
        plan = _Plan(B1, B2, D)
        for _ in range(curves):
            sigma += 1
            f = _ecm_curve(n, sigma, plan, deadline)
            if f:
                return f
            if time.time() > deadline:
                raise _Timeout()
    return None


# ---------------------------------------------------------------- driver
def _split(n, deadline):
    for p in range(2, _TRIAL):
        if n % p == 0:
            return p
    r = math.isqrt(n)
    if r * r == n:
        return r
    # rho: cheap for factors up to about 40 bits
    for c in (1, 3):
        f = _rho(n, c, min(deadline, time.time() + 3.0), 1 << 22)
        if f:
            return f
    f = _pm1(n, 200000, min(deadline, time.time() + 3.0))
    if f:
        return f
    return _ecm(n, deadline)


def solve(instance, time_limit_s=300):
    """Return {"p": str, "q": str} with p <= q, or None if not found within time_limit_s seconds."""
    deadline = time.time() + time_limit_s
    try:
        n = int(str(instance["N"]).strip())
    except Exception:
        return None
    if n < 4 or is_prime(n):
        return None
    try:
        f = _split(n, deadline)
    except _Timeout:
        return None
    if not f or not 1 < f < n:
        return None
    a, b = sorted((f, n // f))
    if a * b != n or not is_prime(a) or not is_prime(b):
        return None
    return {"p": str(a), "q": str(b)}


if __name__ == "__main__":
    import json
    import sys
    inst = json.load(open(sys.argv[1]))
    lim = float(sys.argv[2]) if len(sys.argv) > 2 else 300.0
    t0 = time.time()
    print(json.dumps(solve(inst, lim)), "%.1fs" % (time.time() - t0))
