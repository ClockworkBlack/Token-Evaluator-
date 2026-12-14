import json, sys, time

class Timeout(Exception):
    pass

def solve(W, H, rects, deadline):
    n = len(rects)
    used = [False] * n
    h = [0] * W
    place = [None] * n
    cnt = [0]

    def rec(filled):
        if filled == n:
            return True
        cnt[0] += 1
        if cnt[0] % 2048 == 0 and time.time() > deadline:
            raise Timeout
        # lowest, leftmost column
        mn = min(h)
        x = h.index(mn)
        # run length of columns at height mn starting at x
        L = 0
        while x + L < W and h[x + L] == mn:
            L += 1
        tried = set()
        for i in range(n):
            if used[i]:
                continue
            w, hh = rects[i]
            if (w, hh) in tried:
                continue
            if w > L or mn + hh > H:
                continue
            tried.add((w, hh))
            used[i] = True
            for j in range(x, x + w):
                h[j] += hh
            place[i] = (x, mn)
            if rec(filled + 1):
                return True
            for j in range(x, x + w):
                h[j] -= hh
            used[i] = False
            place[i] = None
        return False

    try:
        ok = rec(0)
    except Timeout:
        return "timeout"
    return place if ok else None

if __name__ == "__main__":
    budget = float(sys.argv[1])
    sys.setrecursionlimit(10000)
    for k in map(int, sys.argv[2:]):
        inst = json.load(open("p2/level%d.json" % k))
        t0 = time.time()
        res = solve(inst["width"], inst["height"], inst["rects"], time.time() + budget)
        if res is None or res == "timeout":
            print("level", k, res if res else "no solution")
            continue
        json.dump([[x, y] for x, y in res], open("p2/solution_level%d.json" % k, "w"))
        print("level", k, "solved in", round(time.time() - t0, 1), "s")
