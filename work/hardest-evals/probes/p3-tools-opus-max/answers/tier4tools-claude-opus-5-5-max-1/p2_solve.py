import json, sys, time, random
sys.setrecursionlimit(100000)
level = int(sys.argv[1]); tl = float(sys.argv[2]); seed = int(sys.argv[3]) if len(sys.argv) > 3 else 0
order_mode = sys.argv[4] if len(sys.argv) > 4 else 'w'
rng = random.Random(seed)
d = json.load(open(f'p2/level{level}.json'))
W = d['width']; H = d['height']; rects = [tuple(r) for r in d['rects']]
assert sum(w * h for w, h in rects) == W * H
types = {}
for i, r in enumerate(rects):
    types.setdefault(r, []).append(i)
tlist = list(types.keys())
if order_mode == 'w':
    tlist.sort(key=lambda t: (-t[0], -t[1]))
elif order_mode == 'a':
    tlist.sort(key=lambda t: (-t[0] * t[1], -t[0]))
elif order_mode == 'h':
    tlist.sort(key=lambda t: (-t[1], -t[0]))
if order_mode == 'ra':
    tlist.sort(key=lambda t: -(t[0] * t[1]) * (1 + 0.35 * rng.random()))
elif seed:
    rng.shuffle(tlist)
cnt = [len(types[t]) for t in tlist]
TW = [t[0] for t in tlist]; TH = [t[1] for t in tlist]
K = len(tlist)
hgt = [0] * W
placed = []  # (type index, x, y)
t0 = time.time(); nodes = 0
class Timeout(Exception): pass
NOISE = [1 + (0.35 * rng.random() if seed else 0) for _ in range(K)]
FULL = (1 << (W + 1)) - 1
HFULL = (1 << (H + 1)) - 1

def dfs():
    global nodes
    nodes += 1
    if (nodes & 4095) == 0 and time.time() - t0 > tl:
        raise Timeout
    y = min(hgt)
    if y == H:
        return True
    key = (tuple(hgt), tuple(cnt))
    if key in FAILED:
        return False
    if not dfs_inner(y):
        if len(FAILED) < 250000:
            FAILED.add(key)
        return False
    return True

FAILED = set()

def dfs_inner(y):
    x = hgt.index(y)
    x2 = x + 1
    while x2 < W and hgt[x2] == y:
        x2 += 1
    sw = x2 - x
    room = H - y
    # reachable widths using rects that fit height at this level
    reach = 1
    gre = 1
    hre = 1
    for k in range(K):
        c = cnt[k]
        if c:
            w = TW[k]; hh = TH[k]
            for _ in range(c):
                gre = (gre | (gre << w)) & FULL
                hre = (hre | (hre << hh)) & HFULL
            if hh <= room:
                for _ in range(c):
                    reach = (reach | (reach << w)) & FULL
    if not (reach >> sw) & 1:
        return False
    for xx in range(W):
        if not (hre >> (H - hgt[xx])) & 1:
            return False
    # check all other valleys with global reach (heights ignored)
    i = 0
    while i < W:
        j = i + 1
        while j < W and hgt[j] == hgt[i]:
            j += 1
        if hgt[i] < H:
            lh = hgt[i - 1] if i > 0 else H + 1
            rh = hgt[j] if j < W else H + 1
            if lh > hgt[i] and rh > hgt[i]:
                if not (gre >> (j - i)) & 1:
                    return False
        i = j
    if order_mode == 'smart':
        lh = hgt[x - 1] - y if x > 0 else room
        rh = hgt[x2] - y if x2 < W else room
        cl = []
        for k in range(K):
            if cnt[k] and TW[k] <= sw and TH[k] <= room:
                w = TW[k]; h = TH[k]
                sc = 0
                if w == sw: sc += 2
                if h == lh: sc += 2
                if w == sw and h == rh: sc += 1
                cl.append((-sc, -(w * h) * NOISE[k], k))
        cl.sort()
        order = [t[2] for t in cl]
    else:
        order = range(K)
    for k in order:
        if cnt[k] and TW[k] <= sw and TH[k] <= room:
            w = TW[k]; h = TH[k]
            # remainder of the segment must be fillable at this level
            if w < sw:
                rem = sw - w
                if not (reach >> rem) & 1:
                    continue
            cnt[k] -= 1
            for xx in range(x, x + w):
                hgt[xx] += h
            placed.append((k, x, y))
            if dfs():
                return True
            placed.pop()
            for xx in range(x, x + w):
                hgt[xx] -= h
            cnt[k] += 1
    return False

try:
    ok = dfs()
except Timeout:
    ok = False
    print('timeout', level, 'nodes', nodes, flush=True)
if ok:
    out = [None] * len(rects)
    pools = {t: list(types[t]) for t in tlist}
    for k, x, y in placed:
        i = pools[tlist[k]].pop()
        out[i] = [x, y]
    json.dump(out, open(f'p2/solution_level{level}.json', 'w'))
    print('SAVED', level, 'nodes', nodes, 'time', time.time() - t0, flush=True)
