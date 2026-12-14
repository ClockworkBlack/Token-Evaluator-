import sys, json, os, random, time
from math import gcd, isqrt

def is_prime(n):
    if n < 2: return False
    small = [2,3,5,7,11,13,17,19,23,29,31,37,41,43,47,53,59,61,67,71]
    for p in small:
        if n % p == 0: return n == p
    d = n - 1; s = 0
    while d % 2 == 0: d //= 2; s += 1
    for a in small:
        x = pow(a, d, n)
        if x == 1 or x == n - 1: continue
        for _ in range(s - 1):
            x = x * x % n
            if x == n - 1: break
        else:
            return False
    return True

def save(level, N, f):
    p, q = sorted([f, N // f])
    assert p * q == N and is_prime(p) and is_prime(q)
    path = f'p3/solution_level{level}.json'
    tmp = path + f'.tmp{os.getpid()}'
    with open(tmp, 'w') as fh:
        json.dump({"p": str(p), "q": str(q)}, fh)
    os.replace(tmp, path)
    print('SAVED', level, p, q, flush=True)

def fermat(N, iters=200000):
    a = isqrt(N)
    if a * a < N: a += 1
    for _ in range(iters):
        b2 = a * a - N
        b = isqrt(b2)
        if b * b == b2:
            return a - b
        a += 1
    return None

def rho(N, tlimit):
    t0 = time.time()
    while time.time() - t0 < tlimit:
        y = random.randrange(1, N); c = random.randrange(1, N); m = 256
        g = r = q = 1
        while g == 1:
            x = y
            for _ in range(r):
                y = (y * y + c) % N
            k = 0
            while k < r and g == 1:
                ys = y
                for _ in range(min(m, r - k)):
                    y = (y * y + c) % N
                    q = q * (x - y) % N
                g = gcd(q, N)
                k += m
            r *= 2
            if time.time() - t0 > tlimit: return None
        if g == N:
            g = 1
            while g == 1:
                ys = (ys * ys + c) % N
                g = gcd(x - ys, N)
        if 1 < g < N:
            return g
    return None

def primes_upto(n):
    s = bytearray([1]) * (n + 1); s[0] = s[1] = 0
    for i in range(2, isqrt(n) + 1):
        if s[i]: s[i*i::i] = bytearray(len(range(i*i, n+1, i)))
    return [i for i in range(n + 1) if s[i]]

def ecm(N, B1, B2, tlimit, seed):
    rng = random.Random(seed)
    primes = primes_upto(B2)
    import bisect
    i1 = bisect.bisect_right(primes, B1)
    p1 = primes[:i1]; p2 = primes[i1:]
    # stage-1 multiplier list
    mults = []
    for p in p1:
        pk = p
        while pk * p <= B1: pk *= p
        mults.append(pk)
    D = 2310
    t0 = time.time(); curves = 0
    while time.time() - t0 < tlimit:
        sigma = rng.randrange(6, N - 1)
        u = (sigma * sigma - 5) % N; v = 4 * sigma % N
        X = pow(u, 3, N); Z = pow(v, 3, N)
        den = 16 * X * v % N
        g = gcd(den, N)
        if 1 < g < N: return g
        if g == N: continue
        a24 = pow(v - u, 3, N) * (3 * u + v) % N * pow(den, -1, N) % N
        def dbl(X, Z):
            s = (X + Z) * (X + Z) % N; d = (X - Z) * (X - Z) % N; t = s - d
            return s * d % N, t * (d + a24 * t) % N
        def add(X1, Z1, X2, Z2, Xd, Zd):
            uu = (X1 - Z1) * (X2 + Z2); vv = (X1 + Z1) * (X2 - Z2)
            return Zd * pow(uu + vv, 2, N) % N, Xd * pow(uu - vv, 2, N) % N
        def mul(k, X, Z):
            if k == 1: return X, Z
            R0X, R0Z = X, Z; R1X, R1Z = dbl(X, Z)
            for b in bin(k)[3:]:
                if b == '1':
                    R0X, R0Z = add(R0X, R0Z, R1X, R1Z, X, Z)
                    R1X, R1Z = dbl(R1X, R1Z)
                else:
                    R1X, R1Z = add(R0X, R0Z, R1X, R1Z, X, Z)
                    R0X, R0Z = dbl(R0X, R0Z)
            return R0X, R0Z
        # stage 1, combine multipliers in chunks for speed
        chunk = 1
        for pk in mults:
            chunk *= pk
            if chunk.bit_length() > 512:
                X, Z = mul(chunk, X, Z); chunk = 1
        if chunk > 1: X, Z = mul(chunk, X, Z)
        g = gcd(Z, N)
        curves += 1
        if 1 < g < N: return g
        if g == N: continue
        # stage 2: baby steps j*Q for odd j < D/2 coprime to D
        js = [j for j in range(1, D // 2, 2) if gcd(j, D) == 1]
        baby = {}
        QX, QZ = X, Z
        Q2X, Q2Z = dbl(QX, QZ)
        # compute odd multiples: j*Q
        prevX, prevZ = QX, QZ   # 1Q
        curX, curZ = add(Q2X, Q2Z, QX, QZ, QX, QZ)  # 3Q = 2Q + Q, diff Q
        odd = {1: (QX, QZ), 3: (curX, curZ)}
        j = 3
        while j + 2 < D // 2:
            nx, nz = add(curX, curZ, Q2X, Q2Z, prevX, prevZ)
            prevX, prevZ = curX, curZ; curX, curZ = nx, nz; j += 2
            odd[j] = (curX, curZ)
        for jj in js:
            baby[jj] = odd[jj]
        DX, DZ = mul(D, QX, QZ)
        m0 = B1 // D
        # giant: m0*D*Q and (m0+1)*D*Q
        if m0 == 0: m0 = 1
        GX, GZ = mul(m0 * D, QX, QZ)
        GpX, GpZ = mul((m0 - 1) * D, QX, QZ) if m0 > 1 else (None, None)
        acc = 1
        m = m0
        idx = 0
        # bucket primes by m
        np2 = len(p2)
        while idx < np2:
            hi = (m + 1) * D
            lo = m * D
            # primes q with |q - m*D| < D/2  ->  q in (m*D - D/2, m*D + D/2)
            while idx < np2 and p2[idx] < lo + D // 2:
                q = p2[idx]
                jj = abs(q - lo)
                if jj in baby:
                    bx, bz = baby[jj]
                    acc = acc * (GX * bz - bx * GZ) % N
                idx += 1
            # advance giant
            if GpX is None:
                nx, nz = dbl(GX, GZ) if m == 1 else None
                GpX, GpZ = GX, GZ; GX, GZ = nx, nz
            else:
                nx, nz = add(GX, GZ, DX, DZ, GpX, GpZ)
                GpX, GpZ = GX, GZ; GX, GZ = nx, nz
            m += 1
        g = gcd(acc, N)
        if 1 < g < N: return g
    return None

if __name__ == '__main__':
    level = int(sys.argv[1]); method = sys.argv[2]; tl = float(sys.argv[3])
    seed = int(sys.argv[4]) if len(sys.argv) > 4 else 1
    N = int(json.load(open(f'p3/level{level}.json'))['N'])
    f = fermat(N, 20000)
    if f and 1 < f < N:
        save(level, N, f); sys.exit(0)
    if method == 'rho':
        f = rho(N, tl)
    else:
        B1 = int(sys.argv[5]); B2 = int(sys.argv[6])
        f = ecm(N, B1, B2, tl, seed)
    if f:
        save(level, N, f)
    else:
        print('not found', level)
