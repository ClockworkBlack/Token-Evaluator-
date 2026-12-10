import json, sys, time
sys.setrecursionlimit(100000)
D = '/tmp/tbr-eval-y1nhn_si/p2/'

def solve(k, tlimit, tr=False, seed=None):
    import random
    rnd = random.Random(seed)
    d = json.load(open(D+f'level{k}.json'))
    W, H = d['width'], d['height']; rects = d['rects']
    if tr:
        W, H = H, W; rects = [[h, w] for w, h in rects]
    types = {}
    for i, (w, h) in enumerate(rects):
        types.setdefault((w, h), []).append(i)
    keys = sorted(types, key=lambda t: -t[0]*t[1])
    cnt = {t: len(types[t]) for t in keys}
    placed = {t: [] for t in keys}
    sky = [0]*W
    t0 = time.time(); nodes = [0]

    failed = set()
    def dfs(remaining):
        if remaining == 0: return True
        key = (tuple(sky), tuple(cnt[t] for t in keys))
        if key in failed: return False
        r = dfs2(remaining)
        if not r and len(failed) < 3000000: failed.add(key)
        return r
    def dfs2(remaining):
        nodes[0] += 1
        if nodes[0] & 255 == 0 and time.time()-t0 > tlimit: raise TimeoutError
        avail = [t for t in keys if cnt[t]]
        minw = min(t[0] for t in avail)
        ws = 1; hs = 1
        for t in avail:
            for _ in range(cnt[t]):
                ws |= ws << t[0]; hs |= hs << t[1]
        # segments
        segs = []
        x = 0
        while x < W:
            gx = x
            while gx < W and sky[gx] == sky[x]: gx += 1
            segs.append((x, gx-x, sky[x])); x = gx
        for (_, _, hv) in segs:
            if hv < H and not (hs >> (H - hv)) & 1: return False
        for L in set(s[2] for s in segs):
            if L >= H: continue
            run = 0
            for c in range(W+1):
                if c < W and sky[c] <= L: run += 1
                else:
                    if run and not (ws >> run) & 1: return False
                    run = 0
        best = None
        for i, (x, g, m) in enumerate(segs):
            if m >= H: continue
            lh = segs[i-1][2] if i > 0 else H
            rh = segs[i+1][2] if i+1 < len(segs) else H
            if lh < m or rh < m: continue
            cands = []
            for t in avail:
                w, h = t
                if w > g or m + h > H: continue
                if w < g and g - w < minw: continue
                if m + h < H and not (hs >> (H - m - h)) & 1: continue
                sc = (w == g)*4 + (m+h == lh)*2 + (w == g and m+h == rh)
                cands.append((-sc, rnd.random() if seed is not None else 0, t))
            if not cands: return False
            if best is None or len(cands) < len(best[1]):
                best = ((x, m), cands)
                if len(cands) == 1: break
        (x, m), cands = best
        cands.sort()
        for _, _, t in cands:
            w, h = t
            cnt[t] -= 1
            for c in range(x, x+w): sky[c] += h
            placed[t].append((x, m))
            if dfs(remaining-1): return True
            placed[t].pop()
            for c in range(x, x+w): sky[c] -= h
            cnt[t] += 1
        return False
    try:
        ok = dfs(len(rects))
    except TimeoutError:
        print(k, 'timeout', nodes[0], flush=True); return False
    if ok:
        sol = [None]*len(rects)
        for t in keys:
            for i, pos in zip(types[t], placed[t]): sol[i] = list(pos)[::-1] if tr else list(pos)
        json.dump(sol, open(D+f'solution_level{k}.json', 'w'))
        print(k, 'solved', nodes[0], time.time()-t0, flush=True); return True
    else:
        print(k, 'nosol', flush=True)

if sys.argv[1] == 'r':
    k = int(sys.argv[2]); tl = float(sys.argv[3]); seed = int(sys.argv[4]); tr = sys.argv[5] == '1'
    while not solve(k, tl, tr, seed):
        seed += 1; tl *= 1.2
else:
    for k in map(int, sys.argv[2:]):
        solve(k, float(sys.argv[1]))
