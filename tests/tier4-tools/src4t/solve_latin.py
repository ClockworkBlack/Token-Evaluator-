"""Reference solver for P4 LATIN: bitmask candidates, naked and hidden singles, MRV backtracking. Stdlib only."""
import time


class _Timeout(Exception):
    pass


def solve(instance, time_limit_s=300):
    n = instance["n"]
    grid = instance["grid"]
    full = (1 << n) - 1
    deadline = time.time() + time_limit_s
    N = n * n
    cand = [full] * N
    val = [0] * N
    rowc = [[r * n + c for c in range(n)] for r in range(n)]
    colc = [[r * n + c for r in range(n)] for c in range(n)]
    peers = []
    for i in range(N):
        r, c = divmod(i, n)
        peers.append([r * n + k for k in range(n) if k != c] + [k * n + c for k in range(n) if k != r])

    def assign(cand, val, i, v, queue):
        bit = 1 << v
        cand[i] = bit
        val[i] = v + 1
        for p in peers[i]:
            m = cand[p]
            if m & bit:
                m &= ~bit
                if not m:
                    return False
                cand[p] = m
                if not (m & (m - 1)) and not val[p]:
                    queue.append(p)
        return True

    def propagate(cand, val, queue):
        while True:
            while queue:
                i = queue.pop()
                if val[i]:
                    continue
                m = cand[i]
                if not m:
                    return False
                if not assign(cand, val, i, m.bit_length() - 1, queue):
                    return False
            # hidden singles in rows and columns
            for units in (rowc, colc):
                for cells in units:
                    once = 0
                    twice = 0
                    allm = 0
                    for i in cells:
                        m = cand[i]
                        twice |= once & m
                        once |= m
                    if once != full:
                        return False
                    hid = once & ~twice
                    if hid:
                        for i in cells:
                            h = cand[i] & hid
                            if h and not val[i]:
                                if h & (h - 1):
                                    return False
                                if not assign(cand, val, i, h.bit_length() - 1, queue):
                                    return False
            if not queue:
                return True

    def search(cand, val):
        if time.time() > deadline:
            raise _Timeout()
        best = -1
        bc = 99
        for i in range(N):
            if not val[i]:
                m = cand[i]
                k = bin(m).count("1")
                if k < bc:
                    bc = k
                    best = i
                    if k == 2:
                        break
        if best < 0:
            return val
        m = cand[best]
        while m:
            low = m & -m
            m ^= low
            c2 = cand[:]
            v2 = val[:]
            q = []
            if assign(c2, v2, best, low.bit_length() - 1, q) and propagate(c2, v2, q):
                res = search(c2, v2)
                if res is not None:
                    return res
        return None

    q = []
    for r in range(n):
        for c in range(n):
            g = grid[r][c]
            if g:
                i = r * n + c
                if val[i]:
                    return None
                if not (cand[i] >> (g - 1)) & 1:
                    return None
                if not assign(cand, val, i, g - 1, q):
                    return None
    import sys
    sys.setrecursionlimit(10000)
    try:
        if not propagate(cand, val, q):
            return None
        res = search(cand, val)
    except _Timeout:
        return None
    if res is None:
        return None
    return [[res[r * n + c] for c in range(n)] for r in range(n)]
