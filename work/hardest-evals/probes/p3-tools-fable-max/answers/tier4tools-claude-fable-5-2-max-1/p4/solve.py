import json, sys, os, time, random

sys.setrecursionlimit(100000)
HERE = os.path.dirname(os.path.abspath(__file__))


class Restart(Exception):
    pass


def sol_path(level):
    return os.path.join(HERE, 'solution_level%d.json' % level)


def attempt(n, grid, rnd, node_limit, deadline):
    rowused = [0] * n
    colused = [0] * n
    for r in range(n):
        for c in range(n):
            v = grid[r][c]
            if v:
                rowused[r] |= 1 << v
                colused[c] |= 1 << v
    options = []
    for r in range(n):
        for c in range(n):
            if grid[r][c] == 0:
                for s in range(1, n + 1):
                    if not (rowused[r] >> s) & 1 and not (colused[c] >> s) & 1:
                        options.append((r, c, s))
    rnd.shuffle(options)
    colid = {}
    for (r, c, s) in options:
        for key in ((0, r, c), (1, r, s), (2, c, s)):
            if key not in colid:
                colid[key] = len(colid) + 1
    # every hole / missing symbol must have a column
    for r in range(n):
        for c in range(n):
            if grid[r][c] == 0 and (0, r, c) not in colid:
                return None
    ncols = len(colid)
    # shuffle header order
    hdr = list(range(1, ncols + 1))
    rnd.shuffle(hdr)
    size = 1 + ncols + 3 * len(options)
    L = [0] * size
    R = [0] * size
    U = list(range(size))
    D = list(range(size))
    C = [0] * size
    S = [0] * size
    OPT = [0] * size
    prev = 0
    for h in hdr:
        L[h] = prev
        R[prev] = h
        prev = h
    R[prev] = 0
    L[0] = prev
    for h in range(1, ncols + 1):
        C[h] = h
    node = ncols + 1
    for oi, (r, c, s) in enumerate(options):
        first = node
        for key in ((0, r, c), (1, r, s), (2, c, s)):
            h = colid[key]
            C[node] = h
            OPT[node] = oi
            # append to bottom of column h
            u = U[h]
            U[node] = u
            D[node] = h
            D[u] = node
            U[h] = node
            S[h] += 1
            node += 1
        L[first] = first + 2
        R[first] = first + 1
        L[first + 1] = first
        R[first + 1] = first + 2
        L[first + 2] = first + 1
        R[first + 2] = first
    sol = []
    nodes = [0]

    def cover(c):
        l = L[c]
        r = R[c]
        R[l] = r
        L[r] = l
        i = D[c]
        while i != c:
            j = R[i]
            while j != i:
                u = U[j]
                d = D[j]
                D[u] = d
                U[d] = u
                S[C[j]] -= 1
                j = R[j]
            i = D[i]

    def uncover(c):
        i = U[c]
        while i != c:
            j = L[i]
            while j != i:
                S[C[j]] += 1
                u = U[j]
                d = D[j]
                D[u] = j
                U[d] = j
                j = L[j]
            i = U[i]
        l = L[c]
        r = R[c]
        R[l] = c
        L[r] = c

    def search():
        if R[0] == 0:
            return True
        best = -1
        bs = 1 << 30
        j = R[0]
        while j != 0:
            sz = S[j]
            if sz < bs:
                bs = sz
                best = j
                if sz <= 1:
                    break
            j = R[j]
        if bs == 0:
            return False
        nodes[0] += 1
        if nodes[0] > node_limit:
            raise Restart()
        if (nodes[0] & 1023) == 0 and time.time() > deadline:
            raise Restart()
        cover(best)
        r = D[best]
        while r != best:
            sol.append(r)
            j = R[r]
            while j != r:
                cover(C[j])
                j = R[j]
            if search():
                return True
            j = L[r]
            while j != r:
                uncover(C[j])
                j = L[j]
            sol.pop()
            r = D[r]
        uncover(best)
        return False

    try:
        ok = search()
    except Restart:
        return None
    if not ok:
        return False
    out = [row[:] for row in grid]
    for nd in sol:
        r, c, s = options[OPT[nd]]
        out[r][c] = s
    return out


def check(n, grid, out):
    full = set(range(1, n + 1))
    for r in range(n):
        if set(out[r]) != full:
            return False
        for c in range(n):
            if grid[r][c] and grid[r][c] != out[r][c]:
                return False
    for c in range(n):
        if set(out[r][c] for r in range(n)) != full:
            return False
    return True


def main():
    levels = [int(x) for x in sys.argv[1].split(',')]
    seed = int(sys.argv[2])
    tlimit = float(sys.argv[3])
    rnd = random.Random(seed)
    for level in levels:
        if os.path.exists(sol_path(level)):
            continue
        d = json.load(open(os.path.join(HERE, 'level%d.json' % level)))
        n = d['n']
        grid = d['grid']
        t0 = time.time()
        deadline = t0 + tlimit
        limit = 2000
        tries = 0
        while time.time() < deadline:
            if os.path.exists(sol_path(level)):
                break
            tries += 1
            out = attempt(n, grid, rnd, limit, deadline)
            if out:
                assert check(n, grid, out)
                path = sol_path(level)
                tmp = path + '.tmp%d' % os.getpid()
                with open(tmp, 'w') as f:
                    json.dump(out, f)
                os.replace(tmp, path)
                print('level', level, 'SOLVED tries', tries, 'time', time.time() - t0, flush=True)
                break
            if out is False:
                print('level', level, 'UNSAT?!', flush=True)
                break
            limit = int(limit * 1.2) + 1
            if tries % 10 == 0:
                print('level', level, 'tries', tries, 'limit', limit, time.time() - t0, flush=True)
        else:
            print('level', level, 'timeout', flush=True)


if __name__ == '__main__':
    main()
