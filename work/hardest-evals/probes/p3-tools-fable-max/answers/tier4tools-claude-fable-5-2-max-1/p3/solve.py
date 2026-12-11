import json, sys, os, time, random
from math import gcd, isqrt

HERE = os.path.dirname(os.path.abspath(__file__))


def is_prime(n):
    if n < 2:
        return False
    small = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47]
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


def sol_path(level):
    return os.path.join(HERE, 'solution_level%d.json' % level)


def save(level, N, p):
    q = N // p
    if p > q:
        p, q = q, p
    assert p * q == N and p > 1
    if not (is_prime(p) and is_prime(q)):
        print('level', level, 'factors not prime?!', p, q, flush=True)
        return False
    path = sol_path(level)
    tmp = path + '.tmp%d' % os.getpid()
    with open(tmp, 'w') as f:
        json.dump({"p": str(p), "q": str(q)}, f)
    os.replace(tmp, path)
    print('level', level, 'SOLVED', p, q, flush=True)
    return True


def fermat(N, iters=300000):
    a = isqrt(N)
    if a * a < N:
        a += 1
    for _ in range(iters):
        b2 = a * a - N
        b = isqrt(b2)
        if b * b == b2:
            return a - b
        a += 1
    return None


def rho(n, deadline, rnd):
    while time.time() < deadline:
        y = rnd.randrange(1, n)
        c = rnd.randrange(1, n)
        m = 512
        g = r = q = 1
        x = ys = y
        while g == 1:
            x = y
            for _ in range(r):
                y = (y * y + c) % n
            k = 0
            while k < r and g == 1:
                ys = y
                for _ in range(min(m, r - k)):
                    y = (y * y + c) % n
                    q = q * abs(x - y) % n
                g = gcd(q, n)
                k += m
            r *= 2
            if time.time() > deadline:
                return None
        if g == n:
            g = 1
            while g == 1:
                ys = (ys * ys + c) % n
                g = gcd(abs(x - ys), n)
        if g != n and g != 1:
            return g
    return None


def primes_upto(n):
    s = bytearray([1]) * (n + 1)
    s[0] = s[1] = 0
    for i in range(2, isqrt(n) + 1):
        if s[i]:
            s[i * i::i] = bytearray(len(range(i * i, n + 1, i)))
    return [i for i in range(n + 1) if s[i]]


class ECM:
    def __init__(self, N, B1, B2):
        self.N = N
        self.B1 = B1
        self.B2 = B2
        D = 2310
        self.D = D
        ps = primes_upto(B2)
        k = 1
        for p in ps:
            if p > B1:
                break
            pe = p
            while pe * p <= B1:
                pe *= p
            k *= pe
        self.kbits = bin(k)[3:]
        # stage 2 plan
        self.bj = [j for j in range(1, D // 2 + 1, 2) if gcd(j, D) == 1]
        jidx = {j: i for i, j in enumerate(self.bj)}
        groups = {}
        for p in ps:
            if p <= B1:
                continue
            m = (p + D // 2) // D
            if m == 0:
                continue
            j = abs(p - m * D)
            if j not in jidx:
                continue
            groups.setdefault(m, []).append(jidx[j])
        self.M = max(groups) if groups else 1
        self.groups = sorted(groups.items())

    def curve(self, sigma):
        N = self.N
        u = (sigma * sigma - 5) % N
        v = (4 * sigma) % N
        u3 = pow(u, 3, N)
        v3 = pow(v, 3, N)
        den = 16 * u3 * v % N
        dd = den * v3 % N
        try:
            inv = pow(dd, -1, N)
        except ValueError:
            g = gcd(dd, N)
            return g if 1 < g < N else None
        a24 = pow(v - u, 3, N) * (3 * u + v) % N * (inv * v3 % N) % N
        xP = u3 * (inv * den % N) % N  # u^3 / v^3
        # ladder with zP = 1
        X0, Z0 = xP, 1
        s = X0 + Z0
        d = X0 - Z0
        s2 = s * s % N
        d2 = d * d % N
        t = s2 - d2
        X1 = s2 * d2 % N
        Z1 = t * (d2 + a24 * t) % N
        for bit in self.kbits:
            a = (X0 - Z0) * (X1 + Z1) % N
            b = (X0 + Z0) * (X1 - Z1) % N
            s = a + b
            d = a - b
            Xa = s * s % N
            Za = xP * d * d % N
            if bit == '1':
                s = X1 + Z1
                d = X1 - Z1
                s2 = s * s % N
                d2 = d * d % N
                t = s2 - d2
                X1 = s2 * d2 % N
                Z1 = t * (d2 + a24 * t) % N
                X0 = Xa
                Z0 = Za
            else:
                s = X0 + Z0
                d = X0 - Z0
                s2 = s * s % N
                d2 = d * d % N
                t = s2 - d2
                X0 = s2 * d2 % N
                Z0 = t * (d2 + a24 * t) % N
                X1 = Xa
                Z1 = Za
        g = gcd(Z0, N)
        if g != 1:
            return g if g < N else None
        # ---- stage 2 ----
        xQ = X0 * pow(Z0, -1, N) % N

        def dbl(X, Z):
            s = X + Z
            d = X - Z
            s2 = s * s % N
            d2 = d * d % N
            t = s2 - d2
            return s2 * d2 % N, t * (d2 + a24 * t) % N

        def add(Xa_, Za_, Xb_, Zb_, Xd, Zd):
            a = (Xa_ - Za_) * (Xb_ + Zb_) % N
            b = (Xa_ + Za_) * (Xb_ - Zb_) % N
            s = a + b
            d = a - b
            return Zd * s * s % N, Xd * d * d % N

        D = self.D
        # odd multiples of Q up to D/2
        P1 = (xQ, 1)
        P2 = dbl(xQ, 1)
        P3 = add(P2[0], P2[1], P1[0], P1[1], P1[0], P1[1])
        odd = {1: P1, 3: P3}
        prev, cur = P1, P3
        j = 3
        while j + 2 <= D // 2 + 2:
            nxt = add(cur[0], cur[1], P2[0], P2[1], prev[0], prev[1])
            j += 2
            odd[j] = nxt
            prev, cur = cur, nxt
        pts = [odd[j] for j in self.bj]
        nb = len(pts)
        # D*Q via ladder
        def ladder(k, xB):
            A0, C0 = xB, 1
            A1, C1 = dbl(xB, 1)
            for bit in bin(k)[3:]:
                if bit == '1':
                    A0, C0 = add(A0, C0, A1, C1, xB, 1)
                    A1, C1 = dbl(A1, C1)
                else:
                    A1, C1 = add(A0, C0, A1, C1, xB, 1)
                    A0, C0 = dbl(A0, C0)
            return A0, C0

        G1 = ladder(D, xQ)
        G2 = dbl(G1[0], G1[1])
        gl = [None, G1, G2]
        prev, cur = G1, G2
        for m in range(3, self.M + 1):
            nxt = add(cur[0], cur[1], G1[0], G1[1], prev[0], prev[1])
            gl.append(nxt)
            prev, cur = cur, nxt
        pts = pts + gl[1:self.M + 1]
        # batch inversion
        pref = [1] * (len(pts) + 1)
        acc = 1
        for i, (X, Z) in enumerate(pts):
            acc = acc * Z % N
            pref[i + 1] = acc
        g = gcd(acc, N)
        if g != 1:
            if g < N:
                return g
            for X, Z in pts:
                g = gcd(Z, N)
                if 1 < g < N:
                    return g
            return None
        inv = pow(acc, -1, N)
        xs = [0] * len(pts)
        for i in range(len(pts) - 1, -1, -1):
            X, Z = pts[i]
            xs[i] = X * (inv * pref[i] % N) % N
            inv = inv * Z % N
        xb = xs[:nb]
        acc = 1
        for m, jl in self.groups:
            xm = xs[nb + m - 1]
            for ji in jl:
                acc = acc * (xm - xb[ji]) % N
        g = gcd(acc, N)
        if 1 < g < N:
            return g
        return None


def run_ecm(N, B1, B2, deadline, rnd, level):
    e = ECM(N, B1, B2)
    cnt = 0
    t0 = time.time()
    while time.time() < deadline:
        if os.path.exists(sol_path(level)):
            return None
        sigma = rnd.randrange(6, 1 << 62)
        g = e.curve(sigma)
        cnt += 1
        if g:
            print('ecm found after', cnt, 'curves', time.time() - t0, flush=True)
            return g
        if cnt % 50 == 0:
            print('level', level, 'curves', cnt, 'B1', B1, time.time() - t0, flush=True)
    return None


def main():
    levels = [int(x) for x in sys.argv[1].split(',')]
    seed = int(sys.argv[2])
    tlimit = float(sys.argv[3])
    rnd = random.Random(seed)
    tstart = time.time()
    for level in levels:
        if os.path.exists(sol_path(level)):
            continue
        d = json.load(open(os.path.join(HERE, 'level%d.json' % level)))
        N = int(d['N'])
        bits = N.bit_length()
        deadline = tstart + tlimit
        p = fermat(N, 100000)
        if p and p > 1:
            save(level, N, p)
            continue
        if bits <= 82:
            p = rho(N, deadline, rnd)
        else:
            fb = bits / 2
            if fb <= 52:
                B1, B2 = 2500, 250000
            elif fb <= 62:
                B1, B2 = 10000, 1000000
            else:
                B1, B2 = 50000, 5000000
            p = run_ecm(N, B1, B2, deadline, rnd, level)
        if p and 1 < p < N:
            save(level, N, p)
        else:
            print('level', level, 'not solved', flush=True)


if __name__ == '__main__':
    main()
