import json, sys, time, math, random

def is_prime(n):
    if n < 2:
        return False
    for p in [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37]:
        if n % p == 0:
            return n == p
    d, s = n - 1, 0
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

def fermat(N, tries=200000):
    a = math.isqrt(N)
    if a * a < N:
        a += 1
    for _ in range(tries):
        b2 = a * a - N
        b = math.isqrt(b2)
        if b * b == b2:
            return a - b, a + b
        a += 1
    return None

def brent(N, deadline):
    if N % 2 == 0:
        return 2
    while time.time() < deadline:
        y, c, m = random.randrange(1, N), random.randrange(1, N), 128
        g = r = q = 1
        x = ys = y
        while g == 1 and time.time() < deadline:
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
            r *= 2
        if g == N:
            g = 1
            while g == 1:
                ys = (ys * ys + c) % N
                g = math.gcd(abs(x - ys), N)
        if 1 < g < N:
            return g
    return None

def factor(N, budget):
    deadline = time.time() + budget
    f = fermat(N, 20000)
    if f:
        return f
    g = brent(N, deadline)
    if g is None:
        return None
    p, q = sorted([g, N // g])
    return p, q

if __name__ == "__main__":
    budget = float(sys.argv[1])
    for k in map(int, sys.argv[2:]):
        N = int(json.load(open("p3/level%d.json" % k))["N"])
        t0 = time.time()
        r = factor(N, budget)
        if r is None:
            print("level", k, "not factored in budget")
            continue
        p, q = r
        assert p * q == N
        if not (is_prime(p) and is_prime(q)):
            print("level", k, "factor not prime (composite split?)")
            continue
        json.dump({"p": str(p), "q": str(q)}, open("p3/solution_level%d.json" % k, "w"))
        print("level", k, "solved in", round(time.time() - t0, 1), "s")
