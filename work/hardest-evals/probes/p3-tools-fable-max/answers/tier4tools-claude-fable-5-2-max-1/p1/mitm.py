import json, sys, os, time

HERE = os.path.dirname(os.path.abspath(__file__))


def mitm(nums, T):
    n = len(nums)
    h = n // 2
    A = nums[:h]
    B = nums[h:]
    sa = [0]
    for a in A:
        sa += [s + a for s in sa]
    sb = [0]
    for b in B:
        sb += [s + b for s in sb]
    sset = set(sa)
    for j, s in enumerate(sb):
        if T - s in sset:
            i = sa.index(T - s)
            return [k for k in range(h) if i >> k & 1] + [h + k for k in range(n - h) if j >> k & 1]
    return None


for level in [int(x) for x in sys.argv[1].split(',')]:
    d = json.load(open(os.path.join(HERE, 'level%d.json' % level)))
    t0 = time.time()
    idx = mitm(d['numbers'], d['target'])
    if idx and sum(d['numbers'][i] for i in idx) == d['target']:
        path = os.path.join(HERE, 'solution_level%d.json' % level)
        with open(path + '.tmp', 'w') as f:
            json.dump({"indices": idx}, f)
        os.replace(path + '.tmp', path)
        print('level', level, 'SOLVED', len(idx), time.time() - t0, flush=True)
    else:
        print('level', level, 'no solution found', flush=True)
