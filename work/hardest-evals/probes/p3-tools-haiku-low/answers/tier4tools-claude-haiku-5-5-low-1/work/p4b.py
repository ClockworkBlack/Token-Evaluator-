import json, sys, time

k = int(sys.argv[1])
tl = float(sys.argv[2])
base = '/tmp/tbr-eval-glin8zxd/p4/'
d = json.load(open(base + 'level%d.json' % k))
n = d['n']
full = (1 << n) - 1
g = [row[:] for row in d['grid']]
rowm = [0] * n
colm = [0] * n
for r in range(n):
    for c in range(n):
        if g[r][c]:
            b = 1 << (g[r][c] - 1)
            rowm[r] |= b
            colm[c] |= b
t0 = time.time()
nodes = [0]

class Timeout(Exception):
    pass

def solve(rowm, colm, g, empties):
    # empties: set of (r,c) still empty
    nodes[0] += 1
    if nodes[0] % 1000 == 0 and time.time() - t0 > tl:
        raise Timeout()
    if not empties:
        return g
    # candidate masks
    cand = {}
    for (r, c) in empties:
        m = full & ~(rowm[r] | colm[c])
        if m == 0:
            return None
        cand[(r, c)] = m
    # hidden singles / constraint with fewest options over rows and cols
    best = None
    bestopts = None
    for r in range(n):
        cells = [(r, c) for c in range(n) if (r, c) in cand]
        if not cells:
            continue
        for s in range(n):
            b = 1 << s
            if rowm[r] & b:
                continue
            opts = [cc for cc in cells if cand[cc] & b]
            if not opts:
                return None
            if best is None or len(opts) < len(bestopts):
                best, bestopts, bestsym = 'row', opts, b
                if len(opts) == 1:
                    break
        if best is not None and len(bestopts) == 1:
            break
    if best is None or len(bestopts) > 1:
        for c in range(n):
            cells = [(r, c) for r in range(n) if (r, c) in cand]
            if not cells:
                continue
            for s in range(n):
                b = 1 << s
                if colm[c] & b:
                    continue
                opts = [cc for cc in cells if cand[cc] & b]
                if not opts:
                    return None
                if best is None or len(opts) < len(bestopts):
                    best, bestopts, bestsym = 'col', opts, b
                    if len(opts) == 1:
                        break
            if len(bestopts) == 1:
                break
    # choose a cell with fewest candidates among those options
    if best == 'row' or best == 'col':
        choices = []
        for cc in bestopts:
            # value choices for cell cc restricted to bestsym's constraint: if a row/col has
            # exactly one place for symbol, the cell must take symbol; else branch on cell's values
            choices.append(cc)
        if len(bestopts) == 1:
            cc = bestopts[0]
            vals = [bestsym]
            cell = cc
        else:
            # pick cell with fewest candidates overall
            cell = min(cand, key=lambda x: bin(cand[x]).count('1'))
            vals = [1 << i for i in range(n) if cand[cell] >> i & 1]
    else:
        cell = min(cand, key=lambda x: bin(cand[x]).count('1'))
        vals = [1 << i for i in range(n) if cand[cell] >> i & 1]
    r, c = cell
    for b in vals:
        if not (cand[cell] & b):
            continue
        g[r][c] = b.bit_length()
        rowm[r] |= b
        colm[c] |= b
        empties.discard(cell)
        res = solve(rowm, colm, g, empties)
        if res is not None:
            return res
        empties.add(cell)
        rowm[r] &= ~b
        colm[c] &= ~b
        g[r][c] = 0
    return None

empties = set((r, c) for r in range(n) for c in range(n) if g[r][c] == 0)
try:
    res = solve(rowm, colm, g, empties)
except Timeout:
    res = None
print('solved' if res is not None else 'failed', k, nodes[0], round(time.time() - t0, 2))
if res is not None:
    json.dump(res, open(base + 'solution_level%d.json' % k, 'w'))
