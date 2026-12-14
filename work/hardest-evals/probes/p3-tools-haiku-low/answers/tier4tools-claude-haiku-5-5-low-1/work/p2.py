import json, sys, time

k = int(sys.argv[1])
tl = float(sys.argv[2])
d = json.load(open('/tmp/tbr-eval-glin8zxd/p2/level%d.json' % k))
W, H = d['width'], d['height']
rects = d['rects']
n = len(rects)
FULL = (1 << W) - 1
rows = [0] * H
used = [False] * n
pos = [None] * n
t0 = time.time()
nodes = [0]

class TO(Exception):
    pass

def first_empty():
    for y in range(H):
        r = rows[y]
        if r != FULL:
            # lowest zero bit
            x = 0
            while (r >> x) & 1:
                x += 1
            return x, y
    return None

def mask(w, x):
    return ((1 << w) - 1) << x

def dfs(count_left):
    nodes[0] += 1
    if nodes[0] % 2000 == 0 and time.time() - t0 > tl:
        raise TO()
    fe = first_empty()
    if fe is None:
        return True
    x, y = fe
    tried = set()
    for i in range(n):
        if used[i]:
            continue
        w, h = rects[i]
        key = (w, h)
        if key in tried:
            continue
        if x + w > W or y + h > H:
            continue
        m = mask(w, x)
        ok = True
        for yy in range(y, y + h):
            if rows[yy] & m:
                ok = False
                break
        if not ok:
            continue
        tried.add(key)
        for yy in range(y, y + h):
            rows[yy] |= m
        used[i] = True
        pos[i] = [x, y]
        if dfs(count_left - 1):
            return True
        used[i] = False
        pos[i] = None
        for yy in range(y, y + h):
            rows[yy] &= ~m
    return False

# total area check
if sum(w * h for w, h in rects) != W * H:
    print('area mismatch', k)
else:
    try:
        res = dfs(n)
    except TO:
        res = False
    print('solved' if res else 'failed', k, nodes[0], round(time.time() - t0, 2))
    if res:
        json.dump(pos, open('/tmp/tbr-eval-glin8zxd/p2/solution_level%d.json' % k, 'w'))
