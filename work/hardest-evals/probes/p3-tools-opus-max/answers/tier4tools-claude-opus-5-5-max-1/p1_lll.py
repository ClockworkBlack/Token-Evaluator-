import json, sys, time, math, random
level = int(sys.argv[1]); tl = float(sys.argv[2]); seed = int(sys.argv[3]) if len(sys.argv) > 3 else 0
d = json.load(open(f'p1/level{level}.json'))
a = d['numbers']; T = d['target']; n = len(a)
rng = random.Random(seed)
perm = list(range(n))
if seed:
    rng.shuffle(perm)
ap = [a[p] for p in perm]
Nw = math.isqrt(n) + 1
t0 = time.time()

def check_vec(v):
    if v[-1] != 0: return None
    if not all(x == 1 or x == -1 for x in v[:-1]): return None
    for sgn in (1, -1):
        xs = [(sgn * x + 1) // 2 for x in v[:-1]]
        if sum(ap[i] for i in range(n) if xs[i]) == T:
            return sorted(perm[i] for i in range(n) if xs[i])
    return None

def save(idx):
    assert sum(a[i] for i in idx) == T and len(set(idx)) == len(idx) and idx
    json.dump({"indices": idx}, open(f'p1/solution_level{level}.json', 'w'))
    print('SAVED', level, 'time', time.time() - t0, flush=True)

B = []
for i in range(n):
    row = [0] * (n + 1)
    row[i] = 2
    row[n] = Nw * ap[i]
    B.append(row)
B.append([1] * n + [Nw * T])
m = len(B); dim = n + 1

class Done(Exception): pass

def lll(B, delta, tlimit):
    m = len(B)
    Bf = [[float(x) for x in b] for b in B]
    nrm = [sum(x * x for x in b) for b in Bf]
    mu = [[0.0] * m for _ in range(m)]
    c = [0.0] * m
    c[0] = nrm[0]
    k = 1
    it = 0
    eps = 2.0 ** -26
    while k < m:
        it += 1
        if (it & 255) == 0:
            if time.time() - t0 > tlimit:
                return False
        while True:
            bk = Bf[k]; muk = mu[k]
            ck = nrm[k]
            for j in range(k):
                bj = Bf[j]
                s = sum([x * y for x, y in zip(bk, bj)])
                if abs(s) < eps * math.sqrt(nrm[k] * nrm[j]):
                    s = float(sum([x * y for x, y in zip(B[k], B[j])]))
                muj = mu[j]
                for i in range(j):
                    s -= muj[i] * muk[i] * c[i]
                mkj = s / c[j]
                muk[j] = mkj
                ck -= mkj * mkj * c[j]
            c[k] = ck
            Fc = False; changed = False
            Bk = B[k]
            for j in range(k - 1, -1, -1):
                if abs(muk[j]) > 0.5:
                    r = round(muk[j])
                    if abs(r) > 2 ** 26: Fc = True
                    Bj = B[j]
                    Bk = [x - r * y for x, y in zip(Bk, Bj)]
                    muj = mu[j]
                    for i in range(j):
                        muk[i] -= r * muj[i]
                    muk[j] -= r
                    changed = True
            if changed:
                B[k] = Bk
                Bf[k] = [float(x) for x in Bk]
                nrm[k] = sum(x * x for x in Bf[k])
            if Fc:
                continue
            break
        res = check_vec(B[k])
        if res: raise Done(res)
        if delta * c[k - 1] > c[k] + muk[k - 1] ** 2 * c[k - 1]:
            B[k], B[k - 1] = B[k - 1], B[k]
            Bf[k], Bf[k - 1] = Bf[k - 1], Bf[k]
            nrm[k], nrm[k - 1] = nrm[k - 1], nrm[k]
            if k - 1 == 0:
                c[0] = nrm[0]
            k = max(k - 1, 1)
        else:
            k += 1
    return True

try:
    ok = lll(B, 0.99, tl)
    print('lll done', ok, time.time() - t0, flush=True)
    for v in B:
        r = check_vec(v)
        if r: raise Done(r)
    # pairwise combos
    small = [v for v in B if v[-1] == 0]
    for i in range(len(small)):
        for j in range(i + 1, len(small)):
            for s in (1, -1):
                v = [x + s * y for x, y in zip(small[i], small[j])]
                r = check_vec(v)
                if r: raise Done(r)
    print('not found', flush=True)
    norms = sorted(sum(x * x for x in v[:-1]) for v in small)[:5]
    print('shortest norms', norms, 'target norm', n)
except Done as e:
    save(e.args[0])
