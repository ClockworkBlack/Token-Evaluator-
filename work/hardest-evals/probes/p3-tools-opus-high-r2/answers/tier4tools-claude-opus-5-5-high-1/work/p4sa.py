import json, sys, time, random, math
D = '/tmp/tbr-eval-y1nhn_si/p4/'
k = int(sys.argv[1]); tlimit = float(sys.argv[2]); seed = int(sys.argv[3])
rnd = random.Random(seed)
d = json.load(open(D+f'level{k}.json'))
n = d['n']; g = [row[:] for row in d['grid']]
free = []
for r in range(n):
    used = set(v for v in g[r] if v)
    miss = [v for v in range(1, n+1) if v not in used]
    rnd.shuffle(miss)
    fc = [c for c in range(n) if g[r][c] == 0]
    for c, v in zip(fc, miss): g[r][c] = v
    free.append(fc)
rows = [r for r in range(n) if len(free[r]) >= 2]
cnt = [[0]*(n+1) for _ in range(n)]
for r in range(n):
    for c in range(n): cnt[c][g[r][c]] += 1
cost = sum(max(0, x-1) for c in range(n) for x in cnt[c])
t0 = time.time(); T = 0.6; it = 0; best = cost
rr = rnd.random; ri = rnd.randrange
while cost > 0:
    it += 1
    if it % 200000 == 0:
        if time.time()-t0 > tlimit: break
        print(it, cost, best, round(T,3), flush=True)
    r = rows[ri(len(rows))]
    fc = free[r]
    c1 = fc[ri(len(fc))]; c2 = fc[ri(len(fc))]
    if c1 == c2: continue
    gr = g[r]; v1 = gr[c1]; v2 = gr[c2]
    k1 = cnt[c1]; k2 = cnt[c2]
    dlt = (-1 if k1[v1] > 1 else 0) + (1 if k1[v2] >= 1 else 0) + (-1 if k2[v2] > 1 else 0) + (1 if k2[v1] >= 1 else 0)
    if dlt <= 0 or rr() < math.exp(-dlt / T):
        k1[v1] -= 1; k1[v2] += 1; k2[v2] -= 1; k2[v1] += 1
        gr[c1] = v2; gr[c2] = v1
        cost += dlt
        if cost < best: best = cost
    if it % 1000 == 0:
        T = max(0.15, T * 0.9995)
if cost == 0:
    json.dump(g, open(D+f'solution_level{k}.json', 'w'))
    print('solved', it, time.time()-t0)
else:
    print('fail', cost)
