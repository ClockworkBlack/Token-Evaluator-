import json, sys, time
level = int(sys.argv[1])
d = json.load(open(f'p1/level{level}.json'))
a = d['numbers']; T = d['target']; n = len(a)
h = n // 2
A = a[:h]; B = a[h:]
t0 = time.time()
def sums(arr):
    s = [0]
    for x in arr:
        s = s + [v + x for v in s]
    return s
SA = sums(A)
dA = {}
for i, v in enumerate(SA):
    if v not in dA: dA[v] = i
del SA
print('built A', time.time() - t0, flush=True)
SB = sums(B)
found = None
for j, v in enumerate(SB):
    i = dA.get(T - v)
    if i is not None and (i or j):
        found = (i, j); break
print('search done', time.time() - t0, found, flush=True)
if found:
    i, j = found
    idx = [k for k in range(h) if (i >> k) & 1] + [h + k for k in range(n - h) if (j >> k) & 1]
    assert sum(a[k] for k in idx) == T
    json.dump({"indices": idx}, open(f'p1/solution_level{level}.json', 'w'))
    print('SAVED', level)
