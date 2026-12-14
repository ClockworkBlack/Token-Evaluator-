import json, sys, time

def solve(grid, n, deadline):
    rows = [0] * n
    cols = [0] * n
    cells = []
    g = [r[:] for r in grid]
    full = (1 << (n + 1)) - 2
    for r in range(n):
        for c in range(n):
            v = g[r][c]
            if v:
                bit = 1 << v
                if rows[r] & bit or cols[c] & bit:
                    return None
                rows[r] |= bit
                cols[c] |= bit
            else:
                cells.append((r, c))
    cnt = [0]

    def rec(remaining):
        if not remaining:
            return True
        cnt[0] += 1
        if cnt[0] % 4096 == 0 and time.time() > deadline:
            raise TimeoutError
        # MRV
        best = None
        bestm = 0
        bestc = 99
        for i, (r, c) in enumerate(remaining):
            m = full & ~(rows[r] | cols[c])
            k = bin(m).count("1")
            if k < bestc:
                best, bestm, bestc = i, m, k
                if k <= 1:
                    break
        if bestc == 0:
            return False
        r, c = remaining[best]
        rest = remaining[:best] + remaining[best + 1:]
        m = bestm
        while m:
            b = m & -m
            m ^= b
            v = b.bit_length() - 1
            rows[r] |= b
            cols[c] |= b
            g[r][c] = v
            if rec(rest):
                return True
            rows[r] ^= b
            cols[c] ^= b
            g[r][c] = 0
        return False

    try:
        ok = rec(cells)
    except TimeoutError:
        return "timeout"
    return g if ok else None

if __name__ == "__main__":
    budget = float(sys.argv[1])
    for k in map(int, sys.argv[2:]):
        inst = json.load(open("p4/level%d.json" % k))
        n = inst["n"]
        t0 = time.time()
        res = solve(inst["grid"], n, time.time() + budget)
        if res is None or res == "timeout":
            print("level", k, res if res else "no solution")
            continue
        json.dump(res, open("p4/solution_level%d.json" % k, "w"))
        print("level", k, "solved in", round(time.time() - t0, 1), "s")
