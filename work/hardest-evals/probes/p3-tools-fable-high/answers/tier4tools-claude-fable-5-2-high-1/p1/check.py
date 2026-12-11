#!/usr/bin/env python3
"""Usage: python3 check.py levelK.json solution_levelK.json  -> prints OK or FAIL <reason>."""
import json
import sys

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
