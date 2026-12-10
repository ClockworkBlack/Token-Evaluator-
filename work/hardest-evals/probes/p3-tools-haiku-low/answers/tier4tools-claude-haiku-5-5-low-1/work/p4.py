import json, sys, time

k = int(sys.argv[1])
tl = float(sys.argv[2])
base = '/tmp/tbr-eval-glin8zxd/p4/'
d = json.load(open(base + 'level%d.json' % k))
n = d['n']
g = [row[:] for row in d['grid']]
rows = [set() for _ in range(n)]
cols = [set() for _ in range(n)]
for r in range(n):
    for c in range(n):
        v = g[r][c]
        if v:
            rows[r].add(v)
            cols[c].add(v)
empties = [(r, c) for r in range(n) for c in range(n) if g[r][c] == 0]
t0 = time.time()
nodes = [0]

def cands(r, c):
    used = rows[r] | cols[c]
    return [v for v in range(1, n + 1) if v not in used]

def solve():
    if not empties_left[0]:
        return True
    nodes[0] += 1
    if time.time() - t0 > tl:
        raise TimeoutError
    best = None
    bestc = None
    for (r, c) in empties_left[0]:
        if g[r][c]:
            continue
        cs = cands(r, c)
        if best is None or len(cs) < len(bestc):
            best, bestc = (r, c), cs
            if len(cs) <= 1:
                break
    if best is None:
        return False
    r, c = best
    left = [e for e in empties_left[0] if e != best]
    for v in bestc:
        g[r][c] = v
        rows[r].add(v)
        cols[c].add(v)
        empties_left[0] = left
        if solve():
            return True
        empties_left[0] = left + [best]
        rows[r].discard(v)
        cols[c].discard(v)
        g[r][c] = 0
    return False

empties_left = [list(empties)]
try:
    ok = solve()
except TimeoutError:
    ok = False
print('solved' if ok else 'failed', k, nodes[0], round(time.time() - t0, 2))
if ok:
    json.dump(g, open(base + 'solution_level%d.json' % k, 'w'))
