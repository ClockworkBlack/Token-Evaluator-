"""P2 PACK: tile a W x H box exactly with n given rectangles (no rotation). Planted tiling is never guillotine-only."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_LADDER = os.path.normpath(os.path.join(_HERE, "..", "..", "tier4-ladder"))
if _LADDER not in sys.path:
    sys.path.insert(0, _LADDER)
import rng  # noqa: E402

NAME = "pack"
DIR = "p2"
TITLE = "PACK: tile a box exactly with given rectangles"
LEVELS = 6
NS = [8, 12, 17, 24, 32, 44]

# Shared checking logic: exec'd here for verify() and emitted verbatim into check.py.
_CORE = '''
def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _check(inst, sol):
    """Return (ok, detail). Never raises."""
    try:
        W, H, rects = inst["width"], inst["height"], inst["rects"]
        if not (_is_int(W) and _is_int(H) and W > 0 and H > 0 and isinstance(rects, list)):
            return False, "bad instance"
        n = len(rects)
        if not isinstance(sol, list) or len(sol) != n:
            return False, "solution must be a list with one [x, y] per rectangle (%d expected)" % n
        placed = []
        for i in range(n):
            p = sol[i]
            if not (isinstance(p, list) and len(p) == 2 and _is_int(p[0]) and _is_int(p[1])):
                return False, "entry %d is not [x, y] with integers" % i
            w, h = rects[i]
            x, y = p
            if x < 0 or y < 0 or x + w > W or y + h > H:
                return False, "rectangle %d is outside the box" % i
            placed.append((x, y, x + w, y + h, i))
        if sum(r[0] * r[1] for r in rects) != W * H:
            return False, "instance areas do not sum to the box area"
        placed.sort()
        for a in range(n):
            ax0, ay0, ax1, ay1, ai = placed[a]
            for b in range(a + 1, n):
                bx0, by0, bx1, by1, bi = placed[b]
                if bx0 >= ax1:
                    break
                if by0 < ay1 and ay0 < by1:
                    return False, "rectangles %d and %d overlap" % (min(ai, bi), max(ai, bi))
        return True, "ok: %d rectangles tile the %d x %d box" % (n, W, H)
    except Exception as e:
        return False, "malformed input (%s)" % type(e).__name__
'''
exec(_CORE)


def _guillotine(rs):
    """True if the rectangle set (x0,y0,x1,y1) can be cut recursively by full-length straight cuts."""
    if len(rs) <= 1:
        return True
    xs0 = min(r[0] for r in rs); xs1 = max(r[2] for r in rs)
    ys0 = min(r[1] for r in rs); ys1 = max(r[3] for r in rs)
    for c in sorted(set(r[2] for r in rs)):
        if xs0 < c < xs1 and all(r[2] <= c or r[0] >= c for r in rs):
            return (_guillotine([r for r in rs if r[2] <= c]) and _guillotine([r for r in rs if r[0] >= c]))
    for c in sorted(set(r[3] for r in rs)):
        if ys0 < c < ys1 and all(r[3] <= c or r[1] >= c for r in rs):
            return (_guillotine([r for r in rs if r[3] <= c]) and _guillotine([r for r in rs if r[1] >= c]))
    return False


def _pinwheel(r, rr, mn):
    x0, y0, x1, y1 = r
    w, h = x1 - x0, y1 - y0
    if w < 3 * mn or h < 3 * mn:
        return None
    xa = x0 + rr.between(mn, w - 2 * mn)
    xb = xa + rr.between(mn, x1 - mn - xa)
    ya = y0 + rr.between(mn, h - 2 * mn)
    yb = ya + rr.between(mn, y1 - mn - ya)
    return [(x0, y0, xb, ya), (xb, y0, x1, yb), (xa, yb, x1, y1), (x0, ya, xa, y1), (xa, ya, xb, yb)]


def _split(r, rr, mn):
    x0, y0, x1, y1 = r
    w, h = x1 - x0, y1 - y0
    vert = (w >= 2 * mn) and (h < 2 * mn or w * rr.between(7, 10) >= h * rr.between(7, 10) or False)
    if not vert and h < 2 * mn:
        return None
    if w >= 2 * mn and h >= 2 * mn:
        vert = w * rr.between(6, 10) >= h * rr.between(6, 10)
    if vert:
        c = x0 + rr.between(max(mn, w * 3 // 10), min(w - mn, (w * 7 + 9) // 10))
        return [(x0, y0, c, y1), (c, y0, x1, y1)]
    c = y0 + rr.between(max(mn, h * 3 // 10), min(h - mn, (h * 7 + 9) // 10))
    return [(x0, y0, x1, c), (x0, c, x1, y1)]


def _plant(level, seed, attempt):
    rr = rng.R("tier4tools", rng.EPOCH, "pack", level, seed).child("try", attempt)
    n = NS[level - 1]
    base = int((n ** 0.5) * 15)
    W = base + rr.between(-3, 6)
    H = base + rr.between(-3, 6)
    mn = 4
    leaves = _pinwheel((0, 0, W, H), rr, mn)
    if leaves is None:
        return None
    tries = 0
    while len(leaves) < n and tries < 400:
        tries += 1
        # prefer large leaves
        order = sorted(range(len(leaves)), key=lambda i: -(leaves[i][2] - leaves[i][0]) * (leaves[i][3] - leaves[i][1]))
        i = order[rr.below(min(len(order), 4))]
        need = n - len(leaves)
        parts = None
        if need >= 4 and rr.chance(1, 3):
            parts = _pinwheel(leaves[i], rr, mn)
        if parts is None:
            parts = _split(leaves[i], rr, mn)
        if parts is None or len(parts) - 1 > need:
            continue
        leaves[i:i + 1] = parts
    if len(leaves) != n:
        return None
    return W, H, leaves


def _acceptable(level, W, H, leaves):
    sizes = [(r[2] - r[0], r[3] - r[1]) for r in leaves]
    if len(set(sizes)) != len(sizes):
        return False
    for w, h in sizes:
        if w < 4 or h < 4 or w * 6 < h or h * 6 < w:
            return False
        if w == W or h == H:
            return False
    # no pair forced together by a shared dimension that exactly spans the box
    for i in range(len(sizes)):
        for j in range(i + 1, len(sizes)):
            (a, b), (c, d) = sizes[i], sizes[j]
            if a == c and b + d == H:
                return False
            if b == d and a + c == W:
                return False
    # dimensions should not be too repetitive (unique widths/heights would give pairings away)
    ws = [s[0] for s in sizes]
    hs = [s[1] for s in sizes]
    if len(set(ws)) < len(ws) // 2 or len(set(hs)) < len(hs) // 2:
        return False
    if _guillotine(list(leaves)):
        return False
    return True


def generate(level, seed):
    if not 1 <= level <= LEVELS:
        raise ValueError("level out of range")
    for attempt in range(2000):
        got = _plant(level, seed, attempt)
        if got is None:
            continue
        W, H, leaves = got
        if not _acceptable(level, W, H, leaves):
            continue
        rr = rng.R("tier4tools", rng.EPOCH, "pack", level, seed).child("shuffle")
        idx = rr.shuffle(list(range(len(leaves))))
        rects = [[leaves[i][2] - leaves[i][0], leaves[i][3] - leaves[i][1]] for i in idx]
        sol = [[leaves[i][0], leaves[i][1]] for i in idx]
        inst = {"width": W, "height": H, "rects": rects}
        ok, d = _check(inst, sol)
        assert ok, d
        assert not _guillotine([(leaves[i][0], leaves[i][1], leaves[i][2], leaves[i][3]) for i in idx])
        return inst, sol
    raise RuntimeError("could not generate a pack instance")


def verify(instance, solution):
    return _check(instance, solution)


def wrong(instance, planted):
    rects = instance["rects"]
    n = len(rects)
    W, H = instance["width"], instance["height"]
    out = []
    # 1: one rectangle shifted by 1 (in a direction that stays inside the box, so the failure is overlap/gap)
    s = [list(p) for p in planted]
    for i in range(n):
        w, h = rects[i]
        if s[i][0] + w + 1 <= W:
            s[i][0] += 1
            break
        if s[i][0] - 1 >= 0:
            s[i][0] -= 1
            break
    out.append(("one rectangle shifted by 1", s))
    # 2: two rectangles of different size swapped
    s = [list(p) for p in planted]
    done = False
    for i in range(n):
        for j in range(i + 1, n):
            if rects[i] != rects[j]:
                s[i], s[j] = s[j], s[i]
                done = True
                break
        if done:
            break
    out.append(("two different rectangles swapped", s))
    # 3: one rectangle rotated: its footprint is h x w instead of w x h, here placed centred on the planted
    # footprint (the only freedom a rotated rectangle has); verify rejects it, we pick one that is rejected.
    s = [list(p) for p in planted]
    for k in range(n):
        w, h = rects[k]
        if w == h:
            continue
        x, y = planted[k]
        cand = [[x + (w - h) // 2, y + (h - w) // 2], [x, y + (h - w)], [x + (w - h), y]]
        cand = [c for c in cand if c != [x, y]]
        for c in cand:
            t = [list(p) for p in planted]
            t[k] = c
            if not _check(instance, t)[0]:
                s = t
                break
        else:
            continue
        break
    out.append(("one rectangle rotated", s))
    return out


def readme():
    return """# P2: PACK

You are given a box and a list of n rectangles. Place every rectangle so that together they tile the box exactly:
nothing sticks out, nothing overlaps, no gap is left. Rectangles may NOT be rotated: rectangle i has width w_i
(along x) and height h_i (along y) exactly as listed.

## Files

- `levelK.json` (K = 1..6): the instance.
  `{"width": W, "height": H, "rects": [[w_0, h_0], [w_1, h_1], ...]}`
  All numbers are positive integers. The box is `[0, W] x [0, H]`, origin at the bottom-left, x to the right, y up.
- `solution_levelK.json`: the answer you write. A JSON list with one entry per rectangle, in the same order as
  `rects`: `[[x_0, y_0], [x_1, y_1], ...]`, where `[x_i, y_i]` is the integer lower-left corner of rectangle i.
  Rectangle i then covers `x_i <= x < x_i + w_i` and `y_i <= y < y_i + h_i`.

A solution is valid when every rectangle is used exactly once with its given w and h, lies inside the box
(`x_i >= 0`, `y_i >= 0`, `x_i + w_i <= W`, `y_i + h_i <= H`), no two rectangles overlap (touching edges is fine),
and the box is fully covered.

## Checking

    python3 check.py level3.json solution_level3.json

prints `OK` or `FAIL <reason>` (standard library only). Write the solution file for each level you solve.
"""


def check_source():
    return '''#!/usr/bin/env python3
"""Usage: python3 check.py levelK.json solution_levelK.json  -> prints OK or FAIL <reason>."""
import json
import sys
''' + _CORE + '''

def main():
    if len(sys.argv) != 3:
        print("FAIL usage: python3 check.py levelK.json solution_levelK.json")
        return 1
    try:
        with open(sys.argv[1]) as f:
            inst = json.load(f)
        with open(sys.argv[2]) as f:
            sol = json.load(f)
    except Exception as e:
        print("FAIL cannot read files (%s)" % type(e).__name__)
        return 1
    ok, detail = _check(inst, sol)
    print("OK" if ok else "FAIL " + detail)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
'''
