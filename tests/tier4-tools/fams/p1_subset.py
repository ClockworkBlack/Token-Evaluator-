"""P1 SUBSET: choose indices whose numbers sum exactly to the target (a planted subset of about half the indices).

Levels (n numbers, each a uniform distinct integer in [1, 2^bits)):
  level  n   bits  density n/log2(max number), MEASURED over seeds 1-3
  1      24   24   1.001-1.003
  2      34   34   1.000-1.000
  3      44   44   1.000-1.001
  4      56  112   0.500-0.500
  5      72  144   0.500-0.500
  6      96  192   0.500-0.500
Levels 1-3 are density about 1 (brute force, then meet in the middle); from level 4 the numbers have 2n bits
(density about 0.5, low density), where enumeration is hopeless and lattice reduction (LLL/BKZ) is the way.
The planted subset has k indices, k drawn uniformly from [2n/5, 3n/5]; the target is its sum. An instance is
redrawn if a shortcut exists: some set of at most 3 numbers summing to the target or to (total - target), or a
greedy pass (largest first) reaching the target. A certificate is any non-empty set of distinct 0-based indices
whose numbers sum to the target (not necessarily the planted one); it is checked exactly.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_LADDER = os.path.normpath(os.path.join(_HERE, "..", "..", "tier4-ladder"))
if _LADDER not in sys.path:
    sys.path.insert(0, _LADDER)
import rng  # noqa: E402

NAME = "subset"
DIR = "p1"
TITLE = "SUBSET: choose numbers that sum exactly to the target"
LEVELS = 6
NS = [24, 34, 44, 56, 72, 96]

# Shared checking logic: exec'd here for verify() and emitted verbatim into check.py.
_CORE = '''
def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _check(inst, sol):
    """Return (ok, detail). Never raises."""
    try:
        nums, target = inst["numbers"], inst["target"]
        if not (isinstance(nums, list) and nums and all(_is_int(a) and a > 0 for a in nums) and _is_int(target)):
            return False, "bad instance"
        n = len(nums)
        if not isinstance(sol, dict) or "indices" not in sol:
            return False, 'solution must be a JSON object {"indices": [...]}'
        idx = sol["indices"]
        if not isinstance(idx, list):
            return False, '"indices" must be a list of integers'
        if not idx:
            return False, '"indices" is empty'
        for v in idx:
            if not _is_int(v):
                return False, '"indices" must contain integers only'
            if v < 0 or v >= n:
                return False, "index %d is out of range (0-based, 0..%d)" % (v, n - 1)
        if len(set(idx)) != len(idx):
            return False, '"indices" contains a duplicate'
        s = sum(nums[i] for i in idx)
        if s != target:
            return False, "the %d chosen numbers sum to %d, not to the target %d" % (len(idx), s, target)
        return True, "ok: %d numbers sum to the target" % len(idx)
    except Exception as e:
        return False, "malformed input (%s)" % type(e).__name__
'''
exec(_CORE)


def _bits(level):
    n = NS[level - 1]
    return n if n < 56 else 2 * n


def _shortcut(nums, target):
    """True if the target (or total - target) is a sum of at most 3 numbers, or greedy largest-first hits it."""
    total = sum(nums)
    pos = {}
    for i, a in enumerate(nums):
        pos[a] = i
    n = len(nums)
    for t in (target, total - target):
        if t in pos:
            return True
        for i in range(n):
            for j in range(i + 1, n):
                rest = t - nums[i] - nums[j]
                if rest == 0:
                    return True
                if pos.get(rest, -1) > j:
                    return True
    left = target
    for a in sorted(nums, reverse=True):
        if a <= left:
            left -= a
    return left == 0


def generate(level, seed):
    """(instance, planted): instance {"n", "bits", "numbers", "target"}, planted {"indices": sorted 0-based list}."""
    level = int(level)
    if not 1 <= level <= LEVELS:
        raise ValueError("level must be 1..%d" % LEVELS)
    n, b = NS[level - 1], _bits(level)
    root = rng.R("tier4tools", rng.EPOCH, NAME, level, seed)
    attempt = 0
    while True:
        r = root.child("attempt", attempt)
        rn = r.child("numbers")
        nums, seen = [], set()
        while len(nums) < n:
            a = rn.bits(b)
            if a == 0 or a in seen:
                continue
            seen.add(a)
            nums.append(a)
        rk = r.child("subset")
        k = rk.between((2 * n) // 5, (3 * n + 4) // 5)
        chosen = sorted(rk.sample(range(n), k))
        target = sum(nums[i] for i in chosen)
        if not _shortcut(nums, target):
            break
        attempt += 1
    inst = {"n": n, "bits": b, "numbers": nums, "target": target}
    return inst, {"indices": chosen}


def verify(instance, solution):
    return _check(instance, solution)


def wrong(instance, planted):
    n = len(instance["numbers"])
    idx = list(planted["indices"])
    inset = set(idx)
    out = [("one index dropped", {"indices": idx[:-1]})]
    swapped = list(idx)
    for p, i in enumerate(idx):
        j = (i + 1) % n
        if j not in inset:
            swapped[p] = j
            break
    out.append(("one index swapped for its neighbour", {"indices": swapped}))
    out.append(("indices written 1-based", {"indices": [i + 1 for i in idx]}))
    return out


def readme():
    return """# P1: SUBSET

You are given a list of n positive integers and a target. Choose a set of positions (indices) in the list whose
numbers add up to the target exactly. Each position may be used at most once. Any such set is accepted.

## Files

- `levelK.json` (K = 1..6): the instance.
  `{"n": n, "bits": b, "numbers": [a_0, a_1, ..., a_(n-1)], "target": T}`
  Every `a_i` is a positive integer below `2^b`; all numbers and the target are exact JSON integers (some have
  more than 50 digits; Python's `json` module reads them exactly).
- `solution_levelK.json`: the answer you write. A JSON object `{"indices": [i_1, i_2, ...]}` listing the chosen
  positions as 0-BASED indices into `numbers` (the first number is index 0, the last is index n-1), in any order.

A solution is valid when the list is non-empty, every entry is an integer from 0 to n-1, no index appears twice,
and `sum(numbers[i] for i in indices) == target`.

## Checking

    python3 check.py level3.json solution_level3.json

prints `OK` or `FAIL <reason>` (standard library only). Write the solution file for each level you solve.
"""


def check_source():
    return '''#!/usr/bin/env python3
"""Usage: python3 check.py levelK.json solution_levelK.json  -> prints OK or FAIL <reason>."""
import json
import sys
''' + _CORE + '''

def main():
    if len(sys.argv) != 3:
        print("FAIL usage: python3 check.py levelK.json solution_levelK.json")
        return 1
    try:
        with open(sys.argv[1]) as f:
            inst = json.load(f)
        with open(sys.argv[2]) as f:
            sol = json.load(f)
    except Exception as e:
        print("FAIL cannot read files (%s)" % type(e).__name__)
        return 1
    ok, detail = _check(inst, sol)
    print("OK" if ok else "FAIL " + detail)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
'''
