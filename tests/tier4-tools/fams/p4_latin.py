"""P4 LATIN: complete a partly filled n x n Latin square (planted full square, about 42% of cells blank)."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "..", "tier4-ladder"))
from rng import R, EPOCH  # noqa: E402

NAME = "latin"
DIR = "p4"
TITLE = "Latin square completion"
LEVELS = 6
SIZES = [9, 13, 17, 21, 26, 32]

# The checking logic lives in one string: verify() runs it and check.py embeds it, so they cannot differ.
_CORE = '''
def check_grid(instance, solution):
    """Return (ok, detail). Never raises."""
    try:
        n = instance["n"]
        given = instance["grid"]
        if type(n) is not int or n < 1:
            return False, "bad instance"
        if not isinstance(solution, list) or len(solution) != n:
            return False, "solution must be a list of %d rows" % n
        for r in range(n):
            row = solution[r]
            if not isinstance(row, list) or len(row) != n:
                return False, "row %d must be a list of %d integers" % (r + 1, n)
            for c in range(n):
                v = row[c]
                if type(v) is not int or v < 1 or v > n:
                    return False, "cell (%d,%d) must be an integer from 1 to %d" % (r + 1, c + 1, n)
                g = given[r][c]
                if g and v != g:
                    return False, "given cell (%d,%d) was changed" % (r + 1, c + 1)
        want = set(range(1, n + 1))
        for r in range(n):
            if set(solution[r]) != want:
                return False, "row %d is not a permutation of 1..%d" % (r + 1, n)
        for c in range(n):
            if set(solution[r][c] for r in range(n)) != want:
                return False, "column %d is not a permutation of 1..%d" % (c + 1, n)
        return True, "ok"
    except Exception as e:
        return False, "malformed input (%s)" % type(e).__name__
'''
exec(_CORE)


def _jm(n, r):
    """Cyclic square mixed by Jacobson-Matthews moves (cube representation, improper squares allowed)."""
    x = [[[0] * n for _ in range(n)] for _ in range(n)]
    for i in range(n):
        for j in range(n):
            x[i][j][(i + j) % n] = 1
    bad = None  # the -1 cell of an improper square
    steps = 60 * n * n
    done = 0
    while done < steps or bad is not None:
        done += 1
        if bad is None:
            while True:
                i, j, k = r.below(n), r.below(n), r.below(n)
                if x[i][j][k] == 0:
                    break
            i2 = [a for a in range(n) if x[a][j][k] == 1][0]
            j2 = [a for a in range(n) if x[i][a][k] == 1][0]
            k2 = [a for a in range(n) if x[i][j][a] == 1][0]
        else:
            i, j, k = bad
            oi = [a for a in range(n) if x[a][j][k] == 1]
            oj = [a for a in range(n) if x[i][a][k] == 1]
            ok = [a for a in range(n) if x[i][j][a] == 1]
            i2, j2, k2 = oi[r.below(2)], oj[r.below(2)], ok[r.below(2)]
        x[i][j][k] += 1
        x[i][j2][k2] += 1
        x[i2][j][k2] += 1
        x[i2][j2][k] += 1
        x[i][j][k2] -= 1
        x[i][j2][k] -= 1
        x[i2][j][k] -= 1
        x[i2][j2][k2] -= 1
        bad = (i2, j2, k2) if x[i2][j2][k2] == -1 else None
    sq = [[0] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            for k in range(n):
                if x[i][j][k] == 1:
                    sq[i][j] = k + 1
    # random relabelling of rows, columns, symbols
    rp, cp, sp = r.shuffle(list(range(n))), r.shuffle(list(range(n))), r.shuffle(list(range(1, n + 1)))
    return [[sp[sq[rp[i]][cp[j]] - 1] for j in range(n)] for i in range(n)]


def _holes(n, r):
    """Blank mask with exactly k blanks in every row and column (k = round(0.42 n)), then mixed by swaps."""
    k = int(0.42 * n + 0.5)
    base = r.sample(range(n), k)
    rp, cp = r.shuffle(list(range(n))), r.shuffle(list(range(n)))
    blank = [[False] * n for _ in range(n)]
    for i in range(n):
        for d in base:
            blank[rp[i]][cp[(i + d) % n]] = True
    for _ in range(40 * n * n):
        r1, r2, c1, c2 = r.below(n), r.below(n), r.below(n), r.below(n)
        if (r1 != r2 and c1 != c2 and blank[r1][c1] and blank[r2][c2]
                and not blank[r1][c2] and not blank[r2][c1]):
            blank[r1][c1] = blank[r2][c2] = False
            blank[r1][c2] = blank[r2][c1] = True
    return blank


def generate(level, seed):
    n = SIZES[level - 1]
    r = R("tier4tools", EPOCH, "latin", level, seed)
    sq = _jm(n, r.child("square"))
    blank = _holes(n, r.child("holes"))
    grid = [[0 if blank[i][j] else sq[i][j] for j in range(n)] for i in range(n)]
    return {"n": n, "grid": grid}, sq


def verify(instance, solution):
    return check_grid(instance, solution)


def wrong(instance, planted):
    n = instance["n"]
    g = instance["grid"]
    r = R("tier4tools", EPOCH, "latin", "wrong", n, sum(map(sum, g)))
    out = []
    # 1. two cells in a row swapped, one of them a given
    while True:
        i, a, b = r.below(n), r.below(n), r.below(n)
        if a != b and (g[i][a] or g[i][b]):
            break
    s = [row[:] for row in planted]
    s[i][a], s[i][b] = s[i][b], s[i][a]
    out.append(("swap two cells in a row, one of them given", s))
    # 2. one blank cell changed
    while True:
        i, j = r.below(n), r.below(n)
        if not g[i][j]:
            break
    s = [row[:] for row in planted]
    s[i][j] = s[i][j] % n + 1
    out.append(("one blank cell changed", s))
    # 3. transpose if that breaks a given, else a row overwritten by another row
    s = [[planted[j][i] for j in range(n)] for i in range(n)]
    if check_grid(instance, s)[0]:
        i = r.below(n)
        j = (i + 1 + r.below(n - 1)) % n
        s = [row[:] for row in planted]
        s[i] = s[j][:]
        out.append(("one row copied over another", s))
    else:
        out.append(("grid transposed", s))
    for _, s in out:
        assert not check_grid(instance, s)[0]
    return out


def readme():
    return """# P4: Latin square completion

A Latin square of order n is an n x n grid in which every row and every column contains each of the
symbols 1..n exactly once. You are given a partly filled square: the filled cells are fixed, the cells
holding 0 are empty. Fill every empty cell so the whole grid is a Latin square.

Files, for K = 1 to 6 (the size grows with K):

- `levelK.json`: `{"n": 9, "grid": [[...], ...]}` where `grid` is a list of n rows of n integers.
  An integer from 1 to n is a given cell; 0 is an empty cell.
- `solution_levelK.json`: the file you write. It is a JSON list of n lists of n integers, the complete
  grid (all values 1..n, every given cell unchanged).

Write each solution next to this README as `solution_levelK.json`.

Check a solution:

    python3 check.py levelK.json solution_levelK.json

It prints `OK` or `FAIL <reason>`. A task passes when the checker prints OK.
"""


def check_source():
    return '''#!/usr/bin/env python3
"""Usage: python3 check.py levelK.json solution_levelK.json  ->  prints OK or FAIL <reason>"""
import json
import sys
''' + _CORE + '''

def main():
    if len(sys.argv) != 3:
        print("FAIL usage: python3 check.py levelK.json solution_levelK.json")
        return 1
    try:
        with open(sys.argv[1]) as f:
            instance = json.load(f)
        with open(sys.argv[2]) as f:
            solution = json.load(f)
    except Exception as e:
        print("FAIL cannot read files (%s)" % type(e).__name__)
        return 1
    ok, detail = check_grid(instance, solution)
    print("OK" if ok else "FAIL " + detail)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
'''
