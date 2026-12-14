#!/usr/bin/env python3
"""P1 subset sum by LLL on a randomly permuted order of the numbers.

Permuting the basis changes LLL's reduction path, so a different seed can succeed where
another failed. Indices are mapped back to the original positions before writing.
Usage: python3 perm.py LEVEL SEED [W]
"""
import json
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lll as lllmod  # to set the Lovasz constant when requested
from decimal import Decimal
from lll import lll  # the LLL routine in this folder


def is_sol(v):
    return v[-1] == 0 and all(x == 1 or x == -1 for x in v[:-1])


def main():
    level, seed = int(sys.argv[1]), int(sys.argv[2])
    W = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    lllmod.DELTA = Decimal(sys.argv[4]) if len(sys.argv) > 4 else Decimal("0.99")
    cap = float(os.environ.get("P1_CAP", "900"))
    inst = json.load(open(os.path.join(HERE, "level%d.json" % level)))
    nums, T = inst["numbers"], inst["target"]
    n = len(nums)
    perm = list(range(n))
    random.Random(seed).shuffle(perm)  # position p holds original index perm[p]
    rows = []
    for p, orig in enumerate(perm):
        row = [0] * n
        row[p] = 2
        rows.append(row + [2 * W * nums[orig]])
    rows.append([1] * n + [2 * W * T])
    t0 = time.time()
    reduced = lll(rows, t0 + cap)
    print("L%d seed=%d W=%d: LLL finished in %.1fs" % (level, seed, W, time.time() - t0), flush=True)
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
        print("L%d seed=%d: no 0/+-1 vector found" % (level, seed), flush=True)
        return
    for pos in ([p for p in range(n) if found[p] == 1], [p for p in range(n) if found[p] == -1]):
        S = [perm[p] for p in pos]
        if S and sum(nums[i] for i in S) == T:
            out = os.path.join(HERE, "solution_level%d.json" % level)
            with open(out, "w") as fh:
                json.dump({"indices": S}, fh)
            print("L%d seed=%d: wrote %s (%d indices)" % (level, seed, out, len(S)), flush=True)
            return
    print("L%d seed=%d: candidate did not verify" % (level, seed), flush=True)


if __name__ == "__main__":
    main()
