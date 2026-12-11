import json, sys, time, random
sys.setrecursionlimit(100000)
level = int(sys.argv[1]); tl = float(sys.argv[2]); seed = int(sys.argv[3]) if len(sys.argv) > 3 else 0
rng = random.Random(seed)
d = json.load(open(f'p4/level{level}.json'))
n = d['n']; g = d['grid']
rowhas = [set(v for v in g[r] if v) for r in range(n)]
colhas = [set(g[r][c] for r in range(n) if g[r][c]) for c in range(n)]
Y = {}
for r in range(n):
    for c in range(n):
        if g[r][c] == 0:
            for v in range(1, n + 1):
                if v not in rowhas[r] and v not in colhas[c]:
                    Y[(r, c, v)] = [('c', r, c), ('r', r, v), ('k', c, v)]
X = {}
for cand, cons in Y.items():
    for k in cons:
        X.setdefault(k, set()).add(cand)
# sanity: every needed constraint present
need = set()
for r in range(n):
    for c in range(n):
        if g[r][c] == 0: need.add(('c', r, c))
    for v in range(1, n + 1):
        if v not in rowhas[r]: need.add(('r', r, v))
for c in range(n):
    for v in range(1, n + 1):
        if v not in colhas[c]: need.add(('k', c, v))
for k in need:
    X.setdefault(k, set())
assert set(X) == need

def select(r):
    cols = []
    for j in Y[r]:
        for i in X[j]:
            for k in Y[i]:
                if k != j:
                    X[k].remove(i)
        cols.append(X.pop(j))
    return cols

def deselect(r, cols):
    for j in reversed(Y[r]):
        X[j] = cols.pop()
        for i in X[j]:
            for k in Y[i]:
                if k != j:
                    X[k].add(i)

t0 = time.time()
nodes = 0
class Timeout(Exception): pass

def solve(sol):
    global nodes
    if not X:
        return True
    nodes += 1
    if (nodes & 1023) == 0 and time.time() - t0 > tl:
        raise Timeout
    best = None; bl = 10 ** 9
    for k, s in X.items():
        l = len(s)
        if l < bl:
            bl = l; best = k
            if l <= 1: break
    if bl == 0:
        return False
    cands = list(X[best])
    if seed: rng.shuffle(cands)
    for r in cands:
        sol.append(r)
        cols = select(r)
        if solve(sol):
            return True
        deselect(r, cols)
        sol.pop()
    return False

sol = []
try:
    ok = solve(sol)
except Timeout:
    ok = False
    print('timeout', level, 'nodes', nodes, flush=True)
if ok:
    out = [row[:] for row in g]
    for (r, c, v) in sol:
        out[r][c] = v
    for r in range(n):
        assert sorted(out[r]) == list(range(1, n + 1))
    for c in range(n):
        assert sorted(out[r][c] for r in range(n)) == list(range(1, n + 1))
    json.dump(out, open(f'p4/solution_level{level}.json', 'w'))
    print('SAVED', level, 'nodes', nodes, 'time', time.time() - t0, flush=True)
