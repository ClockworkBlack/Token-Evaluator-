#!/usr/bin/env python3
"""Guillotine tiling by bottom-up merging of rectangles that share a full side.
Usage: guill.py LEVEL [TIME_LIMIT_S] [OUTFILE]"""
import sys, json, os, time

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
    outfile = sys.argv[3] if len(sys.argv) > 3 else os.path.join(HERE, "p2", "solution_level%d.json" % level)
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

    def rec(cur):
        visited[0] += 1
        if (visited[0] & 1023) == 0 and time.time() > deadline:
            raise TimeoutError()
        if len(cur) == 1:
            return dims[cur[0]] == (W, H)
        key = tuple(sorted(dims[i] for i in cur))
        if key in failed:
            return False
        m = len(cur)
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
        moves.sort()
        for _, a, b, o in moves:
            ia, ib = cur[a], cur[b]
            wa, ha = dims[ia]
            wb, hb = dims[ib]
            new = counter[0]
            counter[0] += 1
            if o == 'V':
                dims[new] = (wa, ha + hb)
            else:
                dims[new] = (wa + wb, ha)
            children[new] = (ia, ib, o)
            nxt = [x for k, x in enumerate(cur) if k != a and k != b]
            nxt.append(new)
            if rec(nxt):
                return True
        failed.add(key)
        return False

    t0 = time.time()
    try:
        ok = rec(list(range(n)))
    except TimeoutError:
        print("level", level, "guillotine search timeout after %.1fs, nodes %d" % (time.time() - t0, visited[0]), flush=True)
        return
    if not ok:
        print("level", level, "no guillotine tiling exists (%.1fs, nodes %d)" % (time.time() - t0, visited[0]), flush=True)
        return
    # root = last created node used in the successful path: find node with dims (W,H) not a child of any node
    child_ids = set()
    for a, b, o in children.values():
        child_ids.add(a)
        child_ids.add(b)
    roots = [i for i in dims if i >= n and i not in child_ids and dims[i] == (W, H)]
    # the successful chain: choose the root created last among candidates
    root = max(roots) if roots else 0
    pos = [None] * n

    def place(node, x, y):
        if node < n:
            pos[node] = [x, y]
            return
        a, b, o = children[node]
        place(a, x, y)
        if o == 'V':
            place(b, x, y + dims[a][1])
        else:
            place(b, x + dims[a][0], y)

    place(root, 0, 0)
    if not validate(W, H, rects, pos):
        print("level", level, "internal validation failed (root choice?)", flush=True)
        return
    with open(outfile, "w") as f:
        json.dump(pos, f)
    print("level", level, "guillotine solved in %.2fs, nodes %d -> %s" % (time.time() - t0, visited[0], outfile), flush=True)


if __name__ == "__main__":
    main()
