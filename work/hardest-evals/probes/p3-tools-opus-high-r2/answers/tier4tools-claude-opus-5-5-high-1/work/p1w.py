import json, sys, time, random, os
sys.path.insert(0, '/tmp/tbr-eval-y1nhn_si/work')
from p1lll import lll
D = '/tmp/tbr-eval-y1nhn_si/p1/'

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
    if found[0] or check(b):
        idx = found[0]
        assert sum(a[i] for i in idx) == T and len(set(idx)) == len(idx)
        json.dump({"indices": idx}, open(D+f'solution_level{k}.json','w'))
        print(k, 'solved w', w, trial, time.time()-t0, flush=True); break
    print(k, 'w', w, 'trial', trial, 'failed', time.time()-t0, flush=True)
    trial += 1
