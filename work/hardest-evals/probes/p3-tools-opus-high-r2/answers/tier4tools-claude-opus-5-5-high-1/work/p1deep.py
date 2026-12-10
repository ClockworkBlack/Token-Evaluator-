import json, sys, time, random
from operator import mul
sys.path.insert(0, '/tmp/tbr-eval-y1nhn_si/work')
from p1lll import lll, dot
D = '/tmp/tbr-eval-y1nhn_si/p1/'

def deeplll(b, delta=0.99, depth=30, check=None, tlimit=1e9):
    t0 = time.time()
    n = len(b)
    mu = [[0.0]*n for _ in range(n)]
    B = [0.0]*n
    def gs_row(k):
        bk = b[k]; mk = mu[k]
        for j in range(k):
            r = float(dot(bk, b[j])); mj = mu[j]
            for l in range(j): r -= mj[l]*mk[l]*B[l]
            mk[j] = r / B[j] if B[j] else 0.0
        s = float(dot(bk, bk))
        for l in range(k): s -= mk[l]*mk[l]*B[l]
        B[k] = s
    gs_row(0)
    k = 1; steps = 0
    while k < n:
        steps += 1
        if steps % 100 == 0:
            if time.time()-t0 > tlimit: return
            if check and check(b): return
        while True:
            gs_row(k)
            bk = b[k]; big = False
            for j in range(k-1, -1, -1):
                m = mu[k][j]
                if abs(m) > 0.51:
                    q = round(m)
                    if abs(m) > 2**40: big = True
                    bk = [x - q*y for x, y in zip(bk, b[j])]
                    mj = mu[j]; mk = mu[k]
                    for l in range(j): mk[l] -= q*mj[l]
                    mk[j] -= q
            b[k] = bk
            if not big: break
        gs_row(k)
        C = float(dot(b[k], b[k]))
        i = 0; ins = None
        while i < k:
            if (i < depth or k - i <= depth) and C < delta * B[i]:
                ins = i; break
            C -= mu[k][i]**2 * B[i]
            i += 1
        if ins is not None:
            v = b.pop(k); b.insert(ins, v)
            if ins == 0: gs_row(0); k = 1
            else: k = ins
        else:
            k += 1

k = int(sys.argv[1]); tlimit = float(sys.argv[2]); weights = [int(x) for x in sys.argv[3].split(',')]
seed = int(sys.argv[4])
d = json.load(open(D+f'level{k}.json'))
a = d['numbers']; T = d['target']; n = len(a)
t0 = time.time()
found = [None]
def check(bas):
    for v in bas:
        if v[-1] != 0 or v[-2] != 0: continue
        if all(x in (1, -1) for x in v[:n]):
            for sgn in (1, -1):
                idx = [i for i in range(n) if v[i]*sgn == -1]
                if idx and sum(a[i] for i in idx) == T:
                    found[0] = idx; return True
    return False
rnd = random.Random(seed)
trial = 0
while time.time()-t0 < tlimit:
    w = weights[trial % len(weights)]
    Nw = 4*n
    b = []
    for i in range(n):
        row = [0]*(n+2); row[i] = 2; row[n] = Nw*a[i]; row[n+1] = Nw
        b.append(row)
    b.append([1]*n + [Nw*T, Nw*w])
    rnd.shuffle(b)
    lll(b, 0.99, check, tlimit-(time.time()-t0))
    if not (found[0] or check(b)):
        print('lll done, deep', time.time()-t0, flush=True)
        deeplll(b, 0.99, 20, check, tlimit-(time.time()-t0))
    if found[0] or check(b):
        idx = found[0]
        assert sum(a[i] for i in idx) == T and len(set(idx)) == len(idx)
        json.dump({"indices": idx}, open(D+f'solution_level{k}.json','w'))
        print(k, 'solved w', w, trial, time.time()-t0, flush=True); break
    print(k, 'w', w, 'trial', trial, 'failed', time.time()-t0, flush=True)
    trial += 1
