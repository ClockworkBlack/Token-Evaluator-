import json, sys, time

k = int(sys.argv[1])
d = json.load(open('/tmp/tbr-eval-glin8zxd/p1/level%d.json' % k))
a = d['numbers']
T = d['target']
n = len(a)
h = n // 2
A = a[:h]
B = a[h:]
t0 = time.time()
# enumerate subset sums of A with masks
def enum(vals):
    sums = [(0, 0)]
    for i, v in enumerate(vals):
        sums += [(s + v, m | (1 << i)) for (s, m) in sums]
    return sums
SA = enum(A)
table = {}
for s, m in SA:
    table.setdefault(s, m)
found = None
for s, m in enum(B):
    need = T - s
    if need in table:
        ma = table[need]
        idx = [i for i in range(len(A)) if ma >> i & 1]
        idx += [h + i for i in range(len(B)) if m >> i & 1]
        found = idx
        break
if found is None or len(found) == 0:
    print('none', k, round(time.time() - t0, 2))
else:
    assert sum(a[i] for i in found) == T
    json.dump({"indices": found}, open('/tmp/tbr-eval-glin8zxd/p1/solution_level%d.json' % k, 'w'))
    print('found', k, len(found), round(time.time() - t0, 2))
