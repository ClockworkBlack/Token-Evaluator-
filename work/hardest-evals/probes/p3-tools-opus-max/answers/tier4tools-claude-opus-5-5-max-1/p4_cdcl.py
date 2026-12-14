import json, sys, time, heapq, random
level = int(sys.argv[1]); tl = float(sys.argv[2]); seed = int(sys.argv[3]) if len(sys.argv) > 3 else 0
rng = random.Random(seed)
d = json.load(open(f'p4/level{level}.json'))
n = d['n']; g = d['grid']
rowhas = [set(v for v in g[r] if v) for r in range(n)]
colhas = [set(g[r][c] for r in range(n) if g[r][c]) for c in range(n)]
vid = {}; cands = [None]
for r in range(n):
    for c in range(n):
        if g[r][c] == 0:
            for v in range(1, n + 1):
                if v not in rowhas[r] and v not in colhas[c]:
                    vid[(r, c, v)] = len(cands); cands.append((r, c, v))
nv = len(cands) - 1
groups = {}
for (r, c, v), i in vid.items():
    groups.setdefault(('c', r, c), []).append(i)
    groups.setdefault(('r', r, v), []).append(i)
    groups.setdefault(('k', c, v), []).append(i)
for r in range(n):
    for c in range(n):
        if g[r][c] == 0: groups.setdefault(('c', r, c), [])
    for v in range(1, n + 1):
        if v not in rowhas[r]: groups.setdefault(('r', r, v), [])
for c in range(n):
    for v in range(1, n + 1):
        if v not in colhas[c]: groups.setdefault(('k', c, v), [])

vals = [0] * (2 * nv + 2)
lev = [0] * (nv + 1)
reason = [None] * (nv + 1)
act = [0.0] * (nv + 1)
phase = [True] * (nv + 1)
trail = []; trail_lim = []
qhead = 0
watches = [[] for _ in range(2 * nv + 2)]
var_inc = 1.0

def enqueue(l, c):
    vals[l] = 1; vals[l ^ 1] = -1
    v = l >> 1
    lev[v] = len(trail_lim); reason[v] = c
    trail.append(l)

unsat = False
init_units = []
for key, ids in groups.items():
    lits = [2 * i for i in ids]
    if not lits:
        unsat = True
    elif len(lits) == 1:
        init_units.append(lits[0])
    else:
        c = lits[:]
        watches[c[0]].append(c); watches[c[1]].append(c)
    for a in range(len(ids)):
        for b in range(a + 1, len(ids)):
            c = [2 * ids[a] + 1, 2 * ids[b] + 1]
            watches[c[0]].append(c); watches[c[1]].append(c)
assert not unsat
for l in init_units:
    if vals[l] == 0: enqueue(l, None)
    elif vals[l] == -1: raise SystemExit('unsat')

def propagate():
    global qhead
    while qhead < len(trail):
        p = trail[qhead]; qhead += 1
        fl = p ^ 1
        ws = watches[fl]
        i = 0; j = 0; nws = len(ws)
        while i < nws:
            c = ws[i]; i += 1
            if c[0] == fl:
                c[0] = c[1]; c[1] = fl
            first = c[0]
            if vals[first] == 1:
                ws[j] = c; j += 1; continue
            found = False
            for k in range(2, len(c)):
                lk = c[k]
                if vals[lk] != -1:
                    c[1] = lk; c[k] = fl
                    watches[lk].append(c)
                    found = True; break
            if found: continue
            ws[j] = c; j += 1
            if vals[first] == -1:
                while i < nws:
                    ws[j] = ws[i]; j += 1; i += 1
                del ws[j:]
                return c
            enqueue(first, c)
        del ws[j:]
    return None

seen = [False] * (nv + 1)
heap = [(0.0, v) for v in range(1, nv + 1)]
rng.shuffle(heap)
heapq.heapify(heap)

def bump(v):
    global var_inc
    act[v] += var_inc
    if act[v] > 1e100:
        for u in range(1, nv + 1): act[u] *= 1e-100
        var_inc *= 1e-100
    if vals[2 * v] == 0:
        heapq.heappush(heap, (-act[v], v))

def analyze(confl):
    dl = len(trail_lim)
    learnt = [0]; pathC = 0; p = None; idx = len(trail) - 1
    c = confl
    while True:
        start = 0 if p is None else 1
        for k in range(start, len(c)):
            q = c[k]; v = q >> 1
            if not seen[v] and lev[v] > 0:
                seen[v] = True; bump(v)
                if lev[v] >= dl: pathC += 1
                else: learnt.append(q)
        while not seen[trail[idx] >> 1]:
            idx -= 1
        p = trail[idx]; idx -= 1
        v = p >> 1
        c = reason[v]; seen[v] = False; pathC -= 1
        if pathC == 0: break
    learnt[0] = p ^ 1
    for q in learnt[1:]: seen[q >> 1] = False
    if len(learnt) == 1:
        return learnt, 0
    mi = 1; ml = lev[learnt[1] >> 1]
    for k in range(2, len(learnt)):
        lv = lev[learnt[k] >> 1]
        if lv > ml: ml = lv; mi = k
    learnt[1], learnt[mi] = learnt[mi], learnt[1]
    return learnt, ml

def backtrack(lv):
    global qhead
    if len(trail_lim) <= lv: return
    lim = trail_lim[lv]
    for k in range(len(trail) - 1, lim - 1, -1):
        l = trail[k]; v = l >> 1
        vals[l] = 0; vals[l ^ 1] = 0
        phase[v] = (l & 1) == 0
        reason[v] = None
        heapq.heappush(heap, (-act[v], v))
    del trail[lim:]
    del trail_lim[lv:]
    qhead = len(trail)

def luby(i):
    k = 1
    while (1 << k) - 1 < i: k += 1
    while True:
        if i == (1 << k) - 1: return 1 << (k - 1)
        if i >= (1 << (k - 1)):
            i -= (1 << (k - 1)) - 1
            k = 1
            while (1 << k) - 1 < i: k += 1
        else:
            k -= 1

t0 = time.time()
conflicts = 0; restarts = 0
result = None
confl = propagate()
if confl is not None: raise SystemExit('unsat at root')
budget = 100 * luby(1); since = 0
while True:
    confl = propagate()
    if confl is not None:
        conflicts += 1; since += 1
        if len(trail_lim) == 0:
            result = False; break
        learnt, bl = analyze(confl)
        backtrack(bl)
        if len(learnt) == 1:
            enqueue(learnt[0], None)
        else:
            watches[learnt[0]].append(learnt); watches[learnt[1]].append(learnt)
            enqueue(learnt[0], learnt)
        var_inc /= 0.95
        if (conflicts & 255) == 0 and time.time() - t0 > tl:
            break
    else:
        if since >= budget:
            restarts += 1; since = 0
            budget = 100 * luby(restarts + 1)
            backtrack(0)
            continue
        # decide
        v = 0
        while heap:
            _, u = heapq.heappop(heap)
            if vals[2 * u] == 0:
                v = u; break
        if v == 0:
            # check all assigned
            free = [u for u in range(1, nv + 1) if vals[2 * u] == 0]
            if not free:
                result = True; break
            v = free[0]
        trail_lim.append(len(trail))
        enqueue(2 * v if phase[v] else 2 * v + 1, None)

print('result', result, 'conflicts', conflicts, 'restarts', restarts, 'time', round(time.time() - t0, 2), flush=True)
if result:
    out = [row[:] for row in g]
    for i in range(1, nv + 1):
        if vals[2 * i] == 1:
            r, c, v = cands[i]
            out[r][c] = v
    okk = all(sorted(out[r]) == list(range(1, n + 1)) for r in range(n)) and \
        all(sorted(out[r][c] for r in range(n)) == list(range(1, n + 1)) for c in range(n))
    print('valid', okk, flush=True)
    if okk:
        json.dump(out, open(f'p4/solution_level{level}.json', 'w'))
        print('SAVED', level, flush=True)
