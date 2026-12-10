#!/usr/bin/env python3
"""P1 subset sum by LLL, variant: weight W on the numeric coordinate, plus a check of
pairwise sums/differences of the reduced basis for a 0/+-1 vector with zero last coordinate.
Usage: python3 lll2.py LEVEL [W]
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from lll import lll  # the LLL routine in this folder


def is_sol(v):
    return v[-1] == 0 and all(x == 1 or x == -1 for x in v[:-1])


def main():
    level = int(sys.argv[1])
    W = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    cap = float(os.environ.get("P1_CAP", "900"))
    inst = json.load(open(os.path.join(HERE, "level%d.json" % level)))
    nums, T = inst["numbers"], inst["target"]
    n = len(nums)
    rows = []
    for i, a in enumerate(nums):
        row = [0] * n
        row[i] = 2
        rows.append(row + [2 * W * a])
    rows.append([1] * n + [2 * W * T])
    t0 = time.time()
    reduced = lll(rows, t0 + cap)
    print("L%d W=%d: LLL finished in %.1fs" % (level, W, time.time() - t0), flush=True)
    found = next((v for v in reduced if is_sol(v)), None)
    if found is None:
        for i in range(len(reduced)):
            for j in range(i + 1, len(reduced)):
                for s in (1, -1):
                    v = [x + s * y for x, y in zip(reduced[i], reduced[j])]
                    if is_sol(v):
                        found = v
                        break
                if found is not None:
                    break
            if found is not None:
                break
    if found is None:
        print("L%d W=%d: no 0/+-1 vector found in the reduced basis or its pairwise combinations" % (level, W), flush=True)
        return
    for S in ([i for i in range(n) if found[i] == 1], [i for i in range(n) if found[i] == -1]):
        if S and sum(nums[i] for i in S) == T:
            out = os.path.join(HERE, "solution_level%d.json" % level)
            with open(out, "w") as fh:
                json.dump({"indices": S}, fh)
            print("L%d W=%d: wrote %s (%d indices)" % (level, W, out, len(S)), flush=True)
            return
    print("L%d W=%d: candidate vector did not verify" % (level, W), flush=True)


if __name__ == "__main__":
    main()
