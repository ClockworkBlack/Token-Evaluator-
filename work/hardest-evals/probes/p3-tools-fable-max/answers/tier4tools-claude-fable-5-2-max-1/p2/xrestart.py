import sys, os, time, json, random
from collections import defaultdict
import xfirst

level = int(sys.argv[1])
seed0 = int(sys.argv[2])
tend = float(sys.argv[3])
per = float(sys.argv[4])
t_start = time.time()
d = json.load(open(os.path.join(xfirst.HERE, 'level%d.json' % level)))
oW, oH, orects = d['width'], d['height'], [tuple(r) for r in d['rects']]
it = 0
while time.time() - t_start < tend - 2:
    if os.path.exists(xfirst.sol_path(level)):
        break
    seed = seed0 + it
    it += 1
    rnd = random.Random(seed)
    transpose = (seed % 2 == 1)
    if transpose:
        W, H, rects = oH, oW, [(h, w) for (w, h) in orects]
    else:
        W, H, rects = oW, oH, orects
    groups = defaultdict(list)
    for i, r in enumerate(rects):
        groups[r].append(i)
    amp = rnd.choice([2, 5, 10])
    keyv = {t: -t[0] + rnd.uniform(-amp, amp) for t in groups}
    types = sorted(groups, key=lambda t: keyv[t])
    cnt0 = [len(groups[t]) for t in types]
    stats = []
    remaining = tend - (time.time() - t_start)
    res = xfirst.xsearch(W, H, types, cnt0, time.time() + min(per, remaining), rnd, stats)
    print('seed', seed, 'transpose', transpose, 'amp', amp, stats, '%.0f' % (time.time() - t_start), flush=True)
    if res:
        out = [None] * len(rects)
        pools = {t: list(groups[t]) for t in types}
        for ti, x, y in res:
            i = pools[types[ti]].pop()
            out[i] = [x, y]
        if transpose:
            out = [[y, x] for (x, y) in out]
        assert xfirst.check(oW, oH, orects, out)
        path = xfirst.sol_path(level)
        tmp = path + '.tmp%d' % os.getpid()
        with open(tmp, 'w') as f:
            json.dump(out, f)
        os.replace(tmp, path)
        print('SOLVED level', level, flush=True)
        break
