#!/usr/bin/env python3
"""P1 SUBSET by exact meet-in-the-middle (fine up to about n = 46).

Usage: python3 solve_p1.py [LEVEL ...]     env T_LIMIT = seconds per level (default 300)
Levels with more than 46 numbers are skipped here (they need a lattice method).
A solution is written to solution_levelK.json only after check.py prints OK.
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def subset_sums(vals, base):
    """All subset sums of vals with bitmasks; bit (base + i) stands for vals[i]."""
    sums = [0]
    masks = [0]
    for i, a in enumerate(vals):
        bit = 1 << (base + i)
        sums += [s + a for s in sums]
        masks += [m | bit for m in masks]
    return sums, masks


def mitm(nums, T):
    n = len(nums)
    h = n // 2 - 1 if n >= 30 else n // 2          # stored half (dict); the rest is enumerated
    A, B = nums[:h], nums[h:]
    sa, ma = subset_sums(A, 0)
    table = dict(zip(sa, ma))
    del sa, ma
    b1 = len(B) // 2
    s1, m1 = subset_sums(B[:b1], h)
    s2, m2 = subset_sums(B[b1:], h + b1)
    for x2, mm2 in zip(s2, m2):
        t = T - x2
        for x1, mm1 in zip(s1, m1):
            mm = table.get(t - x1)
            if mm is not None:
                mask = mm | mm1 | mm2
                if mask:
                    return [i for i in range(n) if (mask >> i) & 1]
    return None


def run_check(inst_path, sol_path):
    r = subprocess.run([sys.executable, os.path.join(HERE, "check.py"), inst_path, sol_path],
                       capture_output=True, text=True)
    return r.stdout.strip()


def main():
    levels = [int(a) for a in sys.argv[1:]] or [1, 2, 3, 4, 5, 6]
    for k in levels:
        inst_path = os.path.join(HERE, "level%d.json" % k)
        with open(inst_path) as f:
            inst = json.load(f)
        nums, T = inst["numbers"], inst["target"]
        if len(nums) > 46:
            print("level %d: n=%d too large for meet-in-the-middle, skipped" % (k, len(nums)), flush=True)
            continue
        t0 = time.time()
        idx = mitm(nums, T)
        if idx is None:
            print("level %d: no subset found" % k, flush=True)
            continue
        cand = os.path.join(HERE, "cand_level%d.json" % k)
        with open(cand, "w") as f:
            json.dump({"indices": idx}, f)
        res = run_check(inst_path, cand)
        print("level %d: %.2fs %s" % (k, time.time() - t0, res), flush=True)
        if res.startswith("OK"):
            os.replace(cand, os.path.join(HERE, "solution_level%d.json" % k))
        else:
            os.remove(cand)


if __name__ == "__main__":
    main()
