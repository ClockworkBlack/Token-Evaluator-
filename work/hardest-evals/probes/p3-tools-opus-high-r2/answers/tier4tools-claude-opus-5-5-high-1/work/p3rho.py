import json, math, sys, random, time, subprocess
D = '/tmp/tbr-eval-y1nhn_si/p3/'

def is_prime(n):
    if n < 2: return False
    for p in [2,3,5,7,11,13,17,19,23,29,31,37]:
        if n % p == 0: return n == p
    d = n-1; s = 0
    while d % 2 == 0: d//=2; s+=1
    for a in [2,3,5,7,11,13,17,19,23,29,31,37]:
        x = pow(a,d,n)
        if x in (1,n-1): continue
        for _ in range(s-1):
            x = x*x % n
            if x == n-1: break
        else: return False
    return True

def save(k, N, p):
    q = N//p
    p, q = min(p,q), max(p,q)
    assert p*q == N and is_prime(p) and is_prime(q)
    json.dump({"p": str(p), "q": str(q)}, open(D+f'solution_level{k}.json','w'))
    print(k, p, q, flush=True)

def fermat(N, iters):
    a = math.isqrt(N)
    if a*a < N: a += 1
    for i in range(iters):
        b2 = a*a-N; b = math.isqrt(b2)
        if b*b == b2: return a-b
        a += 1
    return None

def brent(N, tlimit):
    t0 = time.time()
    while time.time()-t0 < tlimit:
        y = random.randrange(1,N); c = random.randrange(1,N); m = 256
        g = r = q = 1
        while g == 1:
            x = y
            for _ in range(r): y = (y*y+c) % N
            k = 0
            while k < r and g == 1:
                ys = y
                for _ in range(min(m, r-k)):
                    y = (y*y+c) % N
                    q = q*abs(x-y) % N
                g = math.gcd(q, N)
                k += m
            r *= 2
            if time.time()-t0 > tlimit: return None
        if g == N:
            g = 1
            while g == 1:
                ys = (ys*ys+c) % N
                g = math.gcd(abs(x-ys), N)
        if g != N: return g
    return None

for k in map(int, sys.argv[1:]):
    N = int(json.load(open(D+f'level{k}.json'))['N'])
    p = fermat(N, 200000)
    if p: print('fermat'); save(k, N, p); continue
    p = brent(N, 600)
    if p: save(k, N, p)
    else: print(k, 'fail')
