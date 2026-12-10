"""Reference solver for P2 PACK: fill the lowest-leftmost empty cell (skyline backtracking) with pruning."""
import time


class _Timeout(Exception):
    pass


def solve(instance, time_limit_s):
    W, H = instance["width"], instance["height"]
    rects = [tuple(r) for r in instance["rects"]]
    n = len(rects)
    deadline = time.time() + time_limit_s
    # group identical sizes: only try one representative per size at each node
    kinds = {}
    for i, r in enumerate(rects):
        kinds.setdefault(r, []).append(i)
    ks = sorted(kinds, key=lambda r: (-r[0] * r[1], r))
    avail = [len(kinds[k]) for k in ks]
    nk = len(ks)
    heights = [0] * W
    placed = []  # (kind index, x, y)
    nodes = [0]

    def sums_mask():
        m = 1
        for t in range(nk):
            if avail[t]:
                w = ks[t][0]
                for _ in range(avail[t]):
                    m |= m << w
        return m

    def rec(left):
        if left == 0:
            return True
        nodes[0] += 1
        if (nodes[0] & 1023) == 0 and time.time() > deadline:
            raise _Timeout()
        y = min(heights)
        x = heights.index(y)
        e = x
        while e < W and heights[e] == y:
            e += 1
        gap = e - x
        # the gap's bottom row must be filled exactly by widths of remaining rectangles
        if not (sums_mask() >> gap) & 1:
            return False
        for t in range(nk):
            if not avail[t]:
                continue
            w, h = ks[t]
            if w > gap or y + h > H:
                continue
            rest = gap - w
            avail[t] -= 1
            if rest == 0 or (sums_mask() >> rest) & 1:
                for c in range(x, x + w):
                    heights[c] = y + h
                placed.append((t, x, y))
                if rec(left - 1):
                    return True
                placed.pop()
                for c in range(x, x + w):
                    heights[c] = y
            avail[t] += 1
        return False

    try:
        ok = rec(n)
    except _Timeout:
        return None
    if not ok:
        return None
    out = [None] * n
    pools = {k: list(v) for k, v in kinds.items()}
    for t, x, y in placed:
        out[pools[ks[t]].pop()] = [x, y]
    return out
