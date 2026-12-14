import json, sys, time
sys.setrecursionlimit(100000)
D = '/tmp/tbr-eval-y1nhn_si/p2/'

def solve(k, tlimit):
    d = json.load(open(D+f'level{k}.json'))
    W, H = d['width'], d['height']; rects = d['rects']
    types = {}
    for i, (w, h) in enumerate(rects):
        types.setdefault((w, h), []).append(i)
    keys = sorted(types, key=lambda t: -t[0]*t[1])
    cnt = {t: len(types[t]) for t in keys}
    placed = {t: [] for t in keys}
    # skyline as heights per column
    sky = [0]*W
    t0 = time.time(); nodes = [0]

    def dfs(remaining):
        if remaining == 0: return True
        nodes[0] += 1
        if nodes[0] & 1023 == 0 and time.time()-t0 > tlimit: raise TimeoutError
        m = min(sky); x = sky.index(m)
        gx = x
        while gx < W and sky[gx] == m: gx += 1
        gap = gx - x
        avail = [t for t in keys if cnt[t]]
        minw = min(t[0] for t in avail)
        if minw > gap: return False
        # subset-sum prunes
        ws = 1; hs = 1
        for t in avail:
            for _ in range(cnt[t]):
                ws |= ws << t[0]; hs |= hs << t[1]
        for hv in set(sky):
            if hv < H and not (hs >> (H - hv)) & 1: return False
        for L in set(sky):
            if L >= H: continue
            run = 0
            for c in range(W+1):
                if c < W and sky[c] <= L: run += 1
                else:
                    if run and not (ws >> run) & 1: return False
                    run = 0
        for t in avail:
            w, h = t
            if w > gap or m + h > H: continue
            if w < gap and gap - w < minw:
                # leftover may be filled by another same-type; check min of others
                continue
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
        print(k, 'timeout', nodes[0], flush=True); return
    if ok:
        sol = [None]*len(rects)
        for t in keys:
            for i, pos in zip(types[t], placed[t]): sol[i] = list(pos)
        json.dump(sol, open(D+f'solution_level{k}.json', 'w'))
        print(k, 'solved', nodes[0], time.time()-t0, flush=True)
    else:
        print(k, 'nosol', flush=True)

for k in map(int, sys.argv[2:]):
    solve(k, float(sys.argv[1]))
