#!/usr/bin/env python3
"""P1 solver: subset of positions whose numbers sum exactly to the target.

Meet-in-the-middle: enumerate the subset sums of the first half (kept in a dict,
sum -> bitmask of positions) and look up target - s for every subset s of the
second half. Practical for n up to about 44. Standard library only.

Usage: python3 solve.py [LEVEL ...]     (default 1 2 3)
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def subset_sums(values, offset):
    sums = [0]
    masks = [0]
    for i, a in enumerate(values):
        bit = 1 << (offset + i)
        sums += [s + a for s in sums]
        masks += [m | bit for m in masks]
    return sums, masks


def meet_in_middle(nums, target):
    n = len(nums)
    h = n // 2
    A, B = nums[:h], nums[h:]
    sa, ma = subset_sums(A, 0)
    table = dict(zip(sa, ma))
    del sa, ma
    sb, mb = subset_sums(B, h)
    for s, m in zip(sb, mb):
        need = target - s
        if need in table:
            mask = table[need] | m
            if mask:
                return [i for i in range(n) if mask >> i & 1]
    return None


def main():
    levels = [int(a) for a in sys.argv[1:]] or [1, 2, 3]
    for k in levels:
        inst = json.load(open(os.path.join(HERE, "level%d.json" % k)))
        nums, target = inst["numbers"], inst["target"]
        t0 = time.time()
        idx = meet_in_middle(nums, target)
        if not idx:
            print("L%d (n=%d): no subset found (%.1fs)" % (k, len(nums), time.time() - t0), flush=True)
            continue
        out = os.path.join(HERE, "solution_level%d.json" % k)
        with open(out, "w") as fh:
            json.dump({"indices": idx}, fh)
        print("L%d (n=%d): wrote %s after %.2fs" % (k, len(nums), out, time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
