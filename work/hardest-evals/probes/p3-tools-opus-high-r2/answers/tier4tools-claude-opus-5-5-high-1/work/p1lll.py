import json, sys, time, random, math
from operator import mul
D = '/tmp/tbr-eval-y1nhn_si/p1/'

def dot(u, v): return sum(map(mul, u, v))

def lll(b, delta=0.99, check=None, tlimit=1e9):
    t0 = time.time()
    n = len(b)
    mu = [[0.0]*n for _ in range(n)]
    B = [0.0]*n
    def gs_row(k):
        bk = b[k]
        for j in range(k):
            r = float(dot(bk, b[j]))
            mj = mu[j]; mk = mu[k]
            for l in range(j):
                r -= mj[l]*mk[l]*B[l]
            mu[k][j] = r / B[j] if B[j] != 0 else 0.0
        s = float(dot(bk, bk))
        mk = mu[k]
        for l in range(k):
            s -= mk[l]*mk[l]*B[l]
        B[k] = s
    gs_row(0)
    k = 1
    steps = 0
    while k < n:
        steps += 1
        if steps % 200 == 0:
            if time.time()-t0 > tlimit: return False
            if check and check(b): return True
        # size reduce with repeats
        while True:
            gs_row(k)
            big = False
            bk = b[k]
            for j in range(k-1, -1, -1):
                m = mu[k][j]
                if abs(m) > 0.51:
                    q = round(m)
                    if abs(m) > 2**40: big = True
                    bj = b[j]
                    bk = [x - q*y for x, y in zip(bk, bj)]
                    mj = mu[j]
                    mk = mu[k]
                    for l in range(j): mk[l] -= q*mj[l]
                    mk[j] -= q
            b[k] = bk
            if not big: break
        gs_row(k)
        if B[k] < (delta - mu[k][k-1]**2) * B[k-1]:
            b[k], b[k-1] = b[k-1], b[k]
            gs_row(k-1)
            k = max(k-1, 1)
        else:
            k += 1
    return True

def solve(k, tlimit):
    d = json.load(open(D+f'level{k}.json'))
    a = d['numbers']; T = d['target']; n = len(a)
    t0 = time.time()
    found = [None]
    def check(bas):
        for v in bas:
            if v[-1] != 0: continue
            if all(x in (1, -1) for x in v[:-1]):
                for sgn in (1, -1):
                    idx = [i for i in range(n) if v[i]*sgn == -1]
                    if idx and sum(a[i] for i in idx) == T:
                        found[0] = idx; return True
        return False
    rnd = random.Random(k)
    trial = 0
    while time.time()-t0 < tlimit:
        perm = list(range(n))
        if trial: rnd.shuffle(perm)
        Nw = n
        b = []
        for i in perm:
            row = [0]*(n+1); row[i] = 2; row[n] = Nw*a[i]
            b.append(row)
        b.append([1]*n + [Nw*T])
        if trial: rnd.shuffle(b)
        lll(b, 0.99, check, tlimit-(time.time()-t0))
        if check(b) or found[0]:
            idx = found[0]
            assert sum(a[i] for i in idx) == T
            json.dump({"indices": idx}, open(D+f'solution_level{k}.json','w'))
            print(k, 'solved', trial, time.time()-t0, flush=True); return
        print(k, 'trial', trial, 'failed', time.time()-t0, flush=True)
        trial += 1
    print(k, 'timeout')

if __name__ == '__main__':
    for k in map(int, sys.argv[2:]):
        solve(k, float(sys.argv[1]))
