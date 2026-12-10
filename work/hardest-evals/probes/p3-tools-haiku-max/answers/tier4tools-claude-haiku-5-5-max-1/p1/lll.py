#!/usr/bin/env python3
"""P1 subset sum by lattice reduction (Lagarias-Odlyzko style), for low-density levels.

Lattice basis (dimension n+1):  r_i = (2 e_i | 2 a_i) for i < n,  r_n = (1,...,1 | 2 T).
A lattice vector sum_i x_i r_i - r_n = (2x - 1 | 2(sum x_i a_i - T)) has last coordinate 0
exactly when the subset {i : x_i = 1} sums to T, and then its first n entries are all +-1.
LLL runs on the exact integer basis (Gram matrix kept exact), with Gram-Schmidt in Decimal.
Standard library only.

Usage: python3 lll.py LEVEL
"""
import json
import os
import sys
import time
from decimal import ROUND_FLOOR, Decimal, getcontext

getcontext().prec = 160
HALF = Decimal("0.5")
DELTA = Decimal("0.99")
HERE = os.path.dirname(os.path.abspath(__file__))


def lll(B, deadline):
    n = len(B)
    G = [[sum(x * y for x, y in zip(B[i], B[j])) for j in range(n)] for i in range(n)]
    mu = [[Decimal(0)] * n for _ in range(n)]
    Bs = [Decimal(0)] * n

    def gso_row(i):
        mi = mu[i]
        Gi = G[i]
        R = []  # R[l] = r_il = mu[i][l] * Bs[l]
        for j in range(i):
            s = Decimal(Gi[j])
            mj = mu[j]
            for l in range(j):
                s -= mj[l] * R[l]
            R.append(s)
            mi[j] = s / Bs[j]
        s = Decimal(Gi[i])
        for l in range(i):
            s -= mi[l] * R[l]
        Bs[i] = s

    gso_row(0)
    k = 1
    need = True
    steps = 0
    while k < n:
        steps += 1
        if steps % 2000 == 0 and time.time() > deadline:
            raise TimeoutError("LLL time limit")
        if need:
            gso_row(k)
            need = False
        mk = mu[k]
        Gk = G[k]
        # size reduction of b_k against b_{k-1}, ..., b_0
        for j in range(k - 1, -1, -1):
            if abs(mk[j]) > HALF:
                q = int((mk[j] + HALF).to_integral_value(rounding=ROUND_FLOOR))
                bj = B[j]
                B[k] = [x - q * y for x, y in zip(B[k], bj)]
                Gj = G[j]
                old_kj = Gk[j]
                old_kk = Gk[k]
                for m in range(n):
                    Gk[m] -= q * Gj[m]
                Gk[k] = old_kk - 2 * q * old_kj + q * q * Gj[j]
                for m in range(n):
                    G[m][k] = Gk[m]
                mj = mu[j]
                for m in range(j):
                    mk[m] -= q * mj[m]
                mk[j] -= q
        # Lovasz condition
        if Bs[k] >= (DELTA - mk[k - 1] * mk[k - 1]) * Bs[k - 1]:
            k += 1
            need = True
        else:
            B[k - 1], B[k] = B[k], B[k - 1]
            G[k - 1], G[k] = G[k], G[k - 1]
            for row in G:
                row[k - 1], row[k] = row[k], row[k - 1]
            gso_row(k - 1)
            if k - 1 >= 1:
                k -= 1
                need = False
            else:
                k = 1
                need = True
    return B


def main():
    level = int(sys.argv[1])
    cap = float(os.environ.get("P1_CAP", "900"))
    inst = json.load(open(os.path.join(HERE, "level%d.json" % level)))
    nums, T = inst["numbers"], inst["target"]
    n = len(nums)
    rows = []
    for i, a in enumerate(nums):
        row = [0] * n
        row[i] = 2
        rows.append(row + [2 * a])
    rows.append([1] * n + [2 * T])
    t0 = time.time()
    reduced = lll(rows, t0 + cap)
    print("LLL finished in %.1fs" % (time.time() - t0), flush=True)
    for row in reduced:
        if row[-1] == 0 and all(abs(x) == 1 for x in row[:-1]):
            for S in ([i for i in range(n) if row[i] == 1], [i for i in range(n) if row[i] == -1]):
                if S and sum(nums[i] for i in S) == T:
                    out = os.path.join(HERE, "solution_level%d.json" % level)
                    with open(out, "w") as fh:
                        json.dump({"indices": S}, fh)
                    print("L%d: wrote %s (%d indices)" % (level, out, len(S)), flush=True)
                    return
    print("L%d: no 0/+-1 vector with zero last coordinate in the reduced basis" % level, flush=True)


if __name__ == "__main__":
    main()
