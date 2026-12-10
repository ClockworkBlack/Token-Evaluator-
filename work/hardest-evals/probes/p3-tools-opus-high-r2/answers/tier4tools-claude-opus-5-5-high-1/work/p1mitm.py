import json, sys, time
D = '/tmp/tbr-eval-y1nhn_si/p1/'

def sums(arr):
    s = [0]
    for a in arr:
        s = s + [x+a for x in s]
    return s  # index bitmask -> sum

def solve(k):
    d = json.load(open(D+f'level{k}.json'))
    a = d['numbers']; T = d['target']; n = len(a)
    L = min(21, n//2)
    left = a[:L]; right = a[L:]
    ls = sums(left)
    ldict = {}
    for i, s in enumerate(ls):
        ldict.setdefault(s, i)
    R = len(right)
    rb = min(R, 16)
    base = sums(right[:rb])
    top = right[rb:]
    tops = sums(top)
    for ti, off in enumerate(tops):
        need = {T-off-x: j for j, x in enumerate(base)}
        inter = need.keys() & ldict.keys()
        if inter:
            v = next(iter(inter))
            li = ldict[v]; j = need[v]
            idx = [i for i in range(L) if li>>i & 1]
            idx += [L+i for i in range(rb) if j>>i & 1]
            idx += [L+rb+i for i in range(len(top)) if ti>>i & 1]
            assert sum(a[i] for i in idx) == T and idx
            json.dump({"indices": idx}, open(D+f'solution_level{k}.json','w'))
            print(k, 'solved', flush=True); return
    print(k, 'none')

for k in map(int, sys.argv[1:]):
    t = time.time(); solve(k); print(time.time()-t, flush=True)
