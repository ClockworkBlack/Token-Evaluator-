#!/usr/bin/env python3
"""Usage: python3 check.py levelK.json solution_levelK.json  -> prints OK or FAIL <reason>."""
import json
import sys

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
