#!/usr/bin/env python3
"""Usage: python3 check.py levelK.json solution_levelK.json  ->  prints OK or FAIL <reason>"""
import json
import sys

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
