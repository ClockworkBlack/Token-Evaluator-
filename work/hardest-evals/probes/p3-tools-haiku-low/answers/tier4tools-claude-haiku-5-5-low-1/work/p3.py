import json, sys, time, random
from math import gcd, isqrt

def is_prime(n):
    if n < 2:
        return False
    for p in [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37]:
        if n % p == 0:
            return n == p
    d = n - 1
    s = 0
    while d % 2 == 0:
        d //= 2
        s += 1
    for a in [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37]:
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(s - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True

def fermat(N, steps):
    a = isqrt(N)
    if a * a < N:
        a += 1
    for _ in range(steps):
        b2 = a * a - N
        b = isqrt(b2)
        if b * b == b2:
            return a - b, a + b
        a += 1
    return None

def brent(N, tlimit):
    t0 = time.time()
    while True:
        y, c, m = random.randrange(1, N), random.randrange(1, N), 128
        g = r = q = 1
        ys = x = y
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
                g = gcd(q, N)
                k += m
            r *= 2
            if time.time() - t0 > tlimit:
                return None
        if g == N:
            g = 1
            while g == 1:
                ys = (ys * ys + c) % N
                g = gcd(abs(x - ys), N)
        if g != N:
            return g, N // g
        if time.time() - t0 > tlimit:
            return None

k = int(sys.argv[1])
tl = float(sys.argv[2])
N = int(json.load(open('/tmp/tbr-eval-glin8zxd/p3/level%d.json' % k))['N'])
res = fermat(N, 20000)
if res is None:
    res = brent(N, tl)
if res:
    p, q = sorted(res)
    assert p * q == N and is_prime(p) and is_prime(q)
    out = {"p": str(p), "q": str(q)}
    json.dump(out, open('/tmp/tbr-eval-glin8zxd/p3/solution_level%d.json' % k, 'w'))
    print('found', k, p.bit_length(), q.bit_length())
else:
    print('none', k)
