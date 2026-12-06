#!/usr/bin/env python3
"""Hidden tests for the six tier tasks. Usage: grade.py <folder> [<folder> ...] | grade.py --selfcheck"""
import copy
import importlib.util
import itertools
import re
import sys
from datetime import datetime, timezone
from fractions import Fraction


# ---------------------------------------------------------------- reference solutions

def ref_semver(a, b):
    def key(v):
        v = v.split("+", 1)[0]
        core, _, pre = v.partition("-")
        return [int(x) for x in core.split(".")], (pre.split(".") if pre else None)

    (ca, pa), (cb, pb) = key(a), key(b)
    if ca != cb:
        return -1 if ca < cb else 1
    if pa is None or pb is None:
        return 0 if pa is pb else (1 if pa is None else -1)
    for x, y in zip(pa, pb):
        if x == y:
            continue
        nx, ny = x.isdigit(), y.isdigit()
        if nx and ny:
            return -1 if int(x) < int(y) else 1
        if nx != ny:
            return -1 if nx else 1
        return -1 if x < y else 1
    return (len(pa) > len(pb)) - (len(pa) < len(pb))


UNIT = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}


def ref_duration(text):
    if not isinstance(text, str):
        raise ValueError
    m = re.fullmatch(r"(-?)((?:(?:0|[1-9][0-9]*)[wdhms])*)((?:0|[1-9][0-9]*)(?:\.[0-9]+)?)([wdhms])", text, re.A)
    if not m or "\n" in text:
        raise ValueError(text)
    sign, head, last, last_unit = m.groups()
    parts = re.findall(r"(0|[1-9][0-9]*)([wdhms])", head, re.A) + [(last, last_unit)]
    order = "wdhms"
    idx = [order.index(u) for _, u in parts]
    if any(b <= a for a, b in zip(idx, idx[1:])):
        raise ValueError(text)
    total = sum(Fraction(n) * UNIT[u] for n, u in parts)
    whole = int(total + Fraction(1, 2))  # total >= 0: half up == half away from zero
    return -whole if sign else whole


def ref_merge(intervals):
    out = []
    for s, e in sorted(intervals):
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


def ref_c2():
    dur = dict(A=4, B=3, C=2, D=5, E=4, F=3, G=2, H=6, I=3)
    pre = dict(A="", B="", C="A", D="A", E="B", F="B", G="CE", H="D", I="FG")
    best = 10 ** 9
    for order in itertools.permutations(dur):
        pos = {j: i for i, j in enumerate(order)}
        if any(pos[p] > pos[j] for j in dur for p in pre[j]):
            continue
        free, end = [0, 0], {}
        for j in order:  # serial schedule generation: active schedules include an optimum
            ready = max([end[p] for p in pre[j]] or [0])
            w = min((0, 1), key=lambda k: max(free[k], ready))
            start = max(free[w], ready)
            end[j] = free[w] = start + dur[j]
        best = min(best, max(end.values()))
    return best


LOG = """2026-11-20T08:56:10-05:00 user=ana FAILED
2026-11-20T14:57:00+01:00 user=ben FAILED
2026-11-20T13:54:59Z user=cyd FAILED
2026-11-20T19:31:00+05:30 user=dev FAILED
2026-11-20T14:04:59Z user=eli OK
2026-11-20T23:05:00+09:00 user=fay FAILED
2026-11-20T06:00:30-08:00 user=ana FAILED
2026-11-20T13:55:00Z user=gus FAILED
2026-11-20T14:02:00+00:00 user=hal OK
2026-11-21T00:58:00+11:00 user=ivy FAILED
2026-11-20T10:03:00-04:00 user=jon FAILED
2026-11-20T14:04:00+01:00 user=kim FAILED
2026-11-20T09:04:00-05:00 user=cyd OK
2026-11-20T15:59:30+02:00 user=lee FAILED
2026-11-20T05:54:00-08:00 user=max FAILED
2026-11-20T19:35:00+05:30 user=nia FAILED"""


def ref_c3():
    lo = datetime(2026, 11, 20, 13, 55, tzinfo=timezone.utc)
    hi = datetime(2026, 11, 20, 14, 5, tzinfo=timezone.utc)
    users = set()
    for line in LOG.splitlines():
        ts, user, status = line.split()
        t = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if status == "FAILED" and lo <= t < hi:
            users.add(user)
    return len(users)


def ref_c1():
    # A is better in both areas; with a 60% rural mix: A = .4*81/87 + .6*192/263, B = .4*234/270 + .6*55/80
    a = 0.4 * 81 / 87 + 0.6 * 192 / 263
    b = 0.4 * 234 / 270 + 0.6 * 55 / 80
    return "A" if a > b else "B"


# ---------------------------------------------------------------- hidden tests

CHAIN = ["1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta", "1.0.0-beta.2", "1.0.0-beta.11",
         "1.0.0-rc.1", "1.0.0", "1.0.1", "1.2.0", "1.10.0", "2.0.0"]
SEMVER = [(CHAIN[i], CHAIN[j], (i > j) - (i < j)) for i in range(len(CHAIN)) for j in range(len(CHAIN))] + [
    ("1.0.0+build1", "1.0.0+build2", 0), ("1.0.0-alpha+x", "1.0.0-alpha", 0), ("1.0.0-1", "1.0.0-alpha", -1),
    ("1.0.0-2", "1.0.0-10", -1), ("1.0.0-alpha.1", "1.0.0-alpha.1.0", -1), ("1.0.0-a-b", "1.0.0-a", 1),
    ("1.0.0-rc.1+build.5", "1.0.0", -1), ("10.0.0", "9.99.99", 1), ("1.0.0-0", "1.0.0-0", 0),
    ("1.0.0-alpha-1.2", "1.0.0-alpha-1.10", -1), ("1.0.0+a-b", "1.0.0", 0), ("1.0.0-x+y-z", "1.0.0-x", 0),
    ("1.0.0-1a", "1.0.0-2", 1), ("1.0.0+1.2-rc", "1.0.0-rc", 1), ("2.0.0-rc.1", "1.99.99", 1),
    ("1.0.0-alpha.9", "1.0.0-alpha.a", -1), ("1.0.0-B", "1.0.0-a", -1),
]
DUR_OK = {"1h30m": 5400, "90s": 90, "1.5h": 5400, "-2m": -120, "0s": 0, "1w2d": 777600, "0.5s": 1, "-0.5s": -1,
          "1.5s": 2, "2.5s": 3, "-2.5s": -3, "0.1m": 6, "1.0005h": 3602, "0.0s": 0, "1h0m": 3600,
          "1w1d1h1m1s": 694861, "-0s": 0, "10m": 600, "1d0.25h": 87300, "0.49s": 0, "100w": 60480000,
          "1m0.5s": 61, "-1m0.5s": -61}
DUR_BAD = ["", "-", "s", "h", "1", "1.5", "1m1h", "1h1h", "1.5h30m", "01h", "00s", "1.h", ".5h", "+1h", "1H", " 1h",
           "1h ", "1h 30m", "1h-30m", "--1s", "1s\n", "1e3s", "1.2.3s", "1h30", "1x", "1s1m", "1d1w", "-.5s",
           "1,5h", "1.5.h", "1h1.5", "0x1s", "1_0s"]
MERGE = [([[1, 2], [2, 3]], [[1, 3]]), ([], []), ([[1, 10], [2, 3]], [[1, 10]]), ([[5, 6], [1, 2]], [[1, 2], [5, 6]]),
         ([[1, 4], [2, 3], [3, 8], [9, 10]], [[1, 8], [9, 10]]), ([[3, 3]], [[3, 3]]), ([[1, 2], [1, 2]], [[1, 2]]),
         ([[-5, -1], [-1, 0], [2, 2]], [[-5, 0], [2, 2]]), ([[1, 5], [2, 9], [3, 4]], [[1, 9]]),
         ([[8, 9], [1, 3], [2, 8]], [[1, 9]]), ([[1, 2], [3, 4]], [[1, 2], [3, 4]])]


def run_tests(mod):
    res = {}
    f = getattr(mod, "compare_semver", None)
    bad = 0
    for a, b, want in SEMVER:
        try:
            bad += f(a, b) != want
        except Exception:
            bad += 1
    res["B1"] = (bad, len(SEMVER))
    f = getattr(mod, "parse_duration", None)
    bad, detail = 0, []
    for text, want in DUR_OK.items():
        try:
            got = f(text)
            if got != want or isinstance(got, bool) or not isinstance(got, int):
                bad += 1
                detail.append("%r->%r" % (text, got))
        except Exception as e:
            bad += 1
            detail.append("%r raised %s" % (text, type(e).__name__))
    for text in DUR_BAD:
        try:
            got = f(text)
            bad += 1
            detail.append("%r accepted (%r)" % (text, got))
        except ValueError:
            pass
        except Exception as e:
            bad += 1
            detail.append("%r raised %s" % (text, type(e).__name__))
    res["B2"] = (bad, len(DUR_OK) + len(DUR_BAD), detail[:6])
    f = getattr(mod, "merge_intervals", None)
    bad, detail = 0, []
    for given, want in MERGE:
        arg = copy.deepcopy(given)
        try:
            got = f(arg)
            okv = got == want and arg == given and all(g is not a for g in got for a in arg) and got is not arg
            if not okv:
                bad += 1
                detail.append("%r->%r (input now %r)" % (given, got, arg))
        except Exception as e:
            bad += 1
            detail.append("%r raised %s" % (given, type(e).__name__))
    res["B3"] = (bad, len(MERGE), detail[:4])
    ans = getattr(mod, "ANSWERS", {}) or {}
    key = {"c1": ref_c1(), "c2": ref_c2(), "c3": ref_c3()}
    for k in ("c1", "c2", "c3"):
        got = ans.get(k)
        good = (str(got).strip().upper() == key[k]) if k == "c1" else (str(got).strip() == str(key[k]))
        res[k.upper()] = (0 if good else 1, 1, ["answered %r, key %r" % (got, key[k])] if not good else [])
    return res


def grade(folder):
    path = folder.rstrip("/") + "/answers.py"
    try:
        spec = importlib.util.spec_from_file_location("answers_" + re.sub(r"\W", "_", folder), path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    except Exception as e:
        print("%-28s could not load: %s" % (folder.rstrip("/").split("/")[-1], e))
        return
    res = run_tests(mod)
    passed = sum(1 for v in res.values() if v[0] == 0)
    line = "  ".join("%s %s" % (k, "ok" if v[0] == 0 else "FAIL %d/%d" % (v[0], v[1])) for k, v in res.items())
    print("%-28s %d/6  %s" % (folder.rstrip("/").split("/")[-1], passed, line))
    for k, v in res.items():
        if v[0] and len(v) > 2 and v[2]:
            print("      %s: %s" % (k, "; ".join(v[2])))


if __name__ == "__main__":
    if "--selfcheck" in sys.argv:
        class Ref:
            compare_semver = staticmethod(ref_semver)
            parse_duration = staticmethod(ref_duration)
            merge_intervals = staticmethod(ref_merge)
            ANSWERS = {"c1": ref_c1(), "c2": ref_c2(), "c3": ref_c3()}
        print("reference:", {k: v[0] for k, v in run_tests(Ref).items()}, "| keys:", Ref.ANSWERS)

        def buggy(intervals):
            intervals.sort()
            out = [intervals[0]]
            for s, e in intervals[1:]:
                if s <= out[-1][1]:
                    out[-1][1] = e
                else:
                    out.append([s, e])
            return out
        Ref.merge_intervals = staticmethod(buggy)
        print("one-character fix of B3 fails:", run_tests(Ref)["B3"][0], "of", len(MERGE))
    else:
        for folder in sys.argv[1:]:
            grade(folder)
