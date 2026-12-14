import json, sys, time, random
sys.setrecursionlimit(100000)
D = '/tmp/tbr-eval-y1nhn_si/p4/'

def solve(k, tlimit, seed=None):
    d = json.load(open(D+f'level{k}.json'))
    n = d['n']; g = [row[:] for row in d['grid']]
    full = (1<<n)-1
    # rowv[r]: bitmask of values used in row r; colv[c]
    rowv = [0]*n; colv = [0]*n
    # rowE[r]: bitmask of empty columns in row r; colE[c]: bitmask of empty rows
    rowE = [0]*n; colE = [0]*n
    # colAllow[v]: columns where v not used; rowAllow[v]: rows where v not used
    for r in range(n):
        for c in range(n):
            v = g[r][c]
            if v:
                rowv[r] |= 1<<(v-1); colv[c] |= 1<<(v-1)
            else:
                rowE[r] |= 1<<c; colE[c] |= 1<<r
    colAllow = [0]*n; rowAllow = [0]*n
    for v in range(n):
        for c in range(n):
            if not colv[c]>>v & 1: colAllow[v] |= 1<<c
        for r in range(n):
            if not rowv[r]>>v & 1: rowAllow[v] |= 1<<r
    nodes = [0]
    t0 = time.time()
    rnd = random.Random(k if seed is None else seed)

    def place(r, c, v):
        g[r][c] = v+1
        rowv[r] |= 1<<v; colv[c] |= 1<<v
        rowE[r] &= ~(1<<c); colE[c] &= ~(1<<r)
        colAllow[v] &= ~(1<<c); rowAllow[v] &= ~(1<<r)
    def unplace(r, c, v):
        g[r][c] = 0
        rowv[r] &= ~(1<<v); colv[c] &= ~(1<<v)
        rowE[r] |= 1<<c; colE[c] |= 1<<r
        colAllow[v] |= 1<<c; rowAllow[v] |= 1<<r

    def bits(m):
        while m:
            b = m & -m
            yield b.bit_length()-1
            m ^= b

    def choose():
        best = None; bc = n+1
        for r in range(n):
            E = rowE[r]
            if not E: continue
            for c in bits(E):
                m = full & ~(rowv[r] | colv[c])
                cnt = m.bit_count()
                if cnt < bc:
                    bc = cnt; best = ('cell', r, c, m)
                    if cnt <= 1: return best
            miss = full & ~rowv[r]
            for v in bits(miss):
                m = E & colAllow[v]
                cnt = m.bit_count()
                if cnt < bc:
                    bc = cnt; best = ('row', r, v, m)
                    if cnt <= 1: return best
        for c in range(n):
            E = colE[c]
            if not E: continue
            miss = full & ~colv[c]
            for v in bits(miss):
                m = E & rowAllow[v]
                cnt = m.bit_count()
                if cnt < bc:
                    bc = cnt; best = ('col', c, v, m)
                    if cnt <= 1: return best
        return best

    def dfs():
        nodes[0] += 1
        if time.time()-t0 > tlimit: raise TimeoutError
        ch = choose()
        if ch is None: return True
        typ, a, b, m = ch
        opts = list(bits(m)); rnd.shuffle(opts)
        for x in opts:
            if typ == 'cell': r, c, v = a, b, x
            elif typ == 'row': r, c, v = a, x, b
            else: r, c, v = x, a, b
            place(r, c, v)
            if dfs(): return True
            unplace(r, c, v)
        return False
    try:
        ok = dfs()
    except TimeoutError:
        print(k, 'timeout', nodes[0], flush=True); return False
    if ok:
        json.dump(g, open(D+f'solution_level{k}.json', 'w'))
        print(k, 'solved', nodes[0], time.time()-t0, flush=True)
    else:
        print(k, 'unsat?')
    return ok

if __name__ == '__main__':
    if sys.argv[1] == 'restart':
        k = int(sys.argv[2]); tl = float(sys.argv[3]); seed = int(sys.argv[4]) if len(sys.argv) > 4 else 100
        while not solve(k, tl, seed):
            seed += 1; tl *= 1.3
    else:
        for k in map(int, sys.argv[2:]):
            solve(k, float(sys.argv[1]))
