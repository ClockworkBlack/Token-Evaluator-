#!/usr/bin/env python3
"""Hierarchical (slicing + pinwheel) tiling by bottom-up merging.
Moves: stack two rects of equal width, join two of equal height, or merge a 5-rect pinwheel.
Usage: guill2.py LEVEL [TIME_LIMIT_S] [OUTFILE]"""
import sys, json, os, time, random
from collections import defaultdict


class Abort(Exception):
    pass

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.setrecursionlimit(100000)


def validate(W, H, rects, pos):
    if len(pos) != len(rects):
        return False
    grid = [[0] * W for _ in range(H)]
    for (w, h), (x, y) in zip(rects, pos):
        if x < 0 or y < 0 or x + w > W or y + h > H:
            return False
        for yy in range(y, y + h):
            row = grid[yy]
            for xx in range(x, x + w):
                if row[xx]:
                    return False
                row[xx] = 1
    return all(all(r) for r in grid)


def main():
    level = int(sys.argv[1])
    tlim = float(sys.argv[2]) if len(sys.argv) > 2 else 300
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    outfile = sys.argv[4] if len(sys.argv) > 4 else os.path.join(HERE, "p2", "solution_level%d.json" % level)
    with open(os.path.join(HERE, "p2", "level%d.json" % level)) as f:
        inst = json.load(f)
    W, H, rects = inst["width"], inst["height"], inst["rects"]
    n = len(rects)
    deadline = time.time() + tlim
    dims = {}
    children = {}
    for i, (w, h) in enumerate(rects):
        dims[i] = (w, h)
    failed = set()
    counter = [n]
    visited = [0]
    lim = [10**9]
    rnd = random.Random(seed)
    attempt = [0]

    def pinwheels(cur):
        m = len(cur)
        D = [dims[i] for i in cur]
        byw = defaultdict(list)
        byh = defaultdict(list)
        bydim = defaultdict(list)
        for p, (w, h) in enumerate(D):
            byw[w].append(p)
            byh[h].append(p)
            bydim[(w, h)].append(p)
        res = []
        seen = set()
        for c in range(m):
            cw, ch = D[c]
            for r1 in range(m):
                if r1 == c:
                    continue
                w1, h1 = D[r1]
                if w1 <= cw:
                    continue
                w4 = w1 - cw
                h2 = h1 + ch
                if h2 >= H:
                    continue
                for r4 in byw.get(w4, ()):
                    if r4 == c or r4 == r1:
                        continue
                    h4 = D[r4][1]
                    if h4 <= ch:
                        continue
                    h3 = h4 - ch
                    for r2 in byh.get(h2, ()):
                        if r2 == c or r2 == r1 or r2 == r4:
                            continue
                        w2 = D[r2][0]
                        w3 = w2 + cw
                        for r3 in bydim.get((w3, h3), ()):
                            if r3 == c or r3 == r1 or r3 == r4 or r3 == r2:
                                continue
                            W2 = w1 + w2
                            H2 = h2 + h3
                            if W2 <= W and H2 <= H:
                                sig = (D[r1], D[r2], D[r3], D[r4], D[c])
                                if sig not in seen:
                                    seen.add(sig)
                                    res.append((r1, r2, r3, r4, c, W2, H2))
        return res

    def rec(cur):
        visited[0] += 1
        if visited[0] > lim[0] or ((visited[0] & 255) == 0 and time.time() > deadline):
            raise Abort()
        if len(cur) == 1:
            return dims[cur[0]] == (W, H)
        key = tuple(sorted(dims[i] for i in cur))
        if key in failed:
            return False
        m = len(cur)
        # pinwheel moves first
        if m >= 5:
            pw = pinwheels(cur)
            if attempt[0] > 0:
                rnd.shuffle(pw)
            for (r1, r2, r3, r4, c, W2, H2) in pw[:1]:
                new = counter[0]
                counter[0] += 1
                dims[new] = (W2, H2)
                children[new] = ('P', cur[r1], cur[r2], cur[r3], cur[r4], cur[c])
                used = {r1, r2, r3, r4, c}
                nxt = [x for k, x in enumerate(cur) if k not in used]
                nxt.append(new)
                if rec(nxt):
                    return True
                del dims[new]
                del children[new]
            if pw:
                failed.add(key)
                return False
        seen = set()
        moves = []
        for a in range(m):
            wa, ha = dims[cur[a]]
            for b in range(a + 1, m):
                wb, hb = dims[cur[b]]
                if wa == wb and ha + hb <= H:
                    sig = (wa, ha, hb, 'V') if ha <= hb else (wa, hb, ha, 'V')
                    if sig not in seen:
                        seen.add(sig)
                        moves.append((wa * (ha + hb), a, b, 'V'))
                if ha == hb and wa + wb <= W:
                    sig = (ha, wa, wb, 'H') if wa <= wb else (ha, wb, wa, 'H')
                    if sig not in seen:
                        seen.add(sig)
                        moves.append((ha * (wa + wb), a, b, 'H'))
        cw = defaultdict(int)
        ch_ = defaultdict(int)
        for i in cur:
            cw[dims[i][0]] += 1
            ch_[dims[i][1]] += 1
        keyed = []
        for mv in moves:
            _, a, b, o = mv
            r = cw[dims[cur[a]][0]] if o == 'V' else ch_[dims[cur[a]][1]]
            noise = 0 if attempt[0] == 0 else rnd.random() * 2.0
            keyed.append((r + noise, mv[0], mv))
        keyed.sort(key=lambda t: (t[0], t[1]))
        moves = [t[2] for t in keyed]
        for _, a, b, o in moves:
            ia, ib = cur[a], cur[b]
            wa, ha = dims[ia]
            wb, hb = dims[ib]
            new = counter[0]
            counter[0] += 1
            dims[new] = (wa, ha + hb) if o == 'V' else (wa + wb, ha)
            children[new] = (o, ia, ib)
            nxt = [x for k, x in enumerate(cur) if k != a and k != b]
            nxt.append(new)
            if rec(nxt):
                return True
            del dims[new]
            del children[new]
        failed.add(key)
        return False

    t0 = time.time()
    ok = False
    limit = 1500
    while time.time() < deadline:
        visited[0] = 0
        lim[0] = limit
        failed.clear()
        try:
            ok = rec(list(range(n)))
            if ok:
                break
            attempt[0] += 1
            continue
        except Abort:
            attempt[0] += 1
            limit = int(limit * 1.02) + 20
            # nodes created during the aborted attempt are left in dims/children (harmless)
            continue
    if not ok:
        print("level", level, "seed", seed, "no solution yet (%.1fs, attempts %d, cached dead %d)" % (time.time() - t0, attempt[0], len(failed)), flush=True)
        return
    child_ids = set()
    for ch in children.values():
        for i in ch[1:]:
            child_ids.add(i)
    roots = [i for i in dims if i >= n and i not in child_ids and dims[i] == (W, H)]
    root = max(roots) if roots else 0
    pos = [None] * n

    def place(node, x, y):
        if node < n:
            pos[node] = [x, y]
            return
        ch = children[node]
        if ch[0] == 'P':
            _, r1, r2, r3, r4, c = ch
            a, b = dims[r1]
            cc = dims[r2][1]
            d = dims[r4][0]
            place(r1, x, y)
            place(r2, x + a, y)
            place(r3, x + d, y + cc)
            place(r4, x, y + b)
            place(c, x + d, y + b)
        else:
            o, ia, ib = ch
            place(ia, x, y)
            if o == 'V':
                place(ib, x, y + dims[ia][1])
            else:
                place(ib, x + dims[ia][0], y)

    place(root, 0, 0)
    if not validate(W, H, rects, pos):
        print("level", level, "internal validation FAILED", flush=True)
        return
    with open(outfile, "w") as f:
        json.dump(pos, f)
    print("level", level, "hier solved in %.2fs, nodes %d -> %s" % (time.time() - t0, visited[0], outfile), flush=True)


if __name__ == "__main__":
    main()
