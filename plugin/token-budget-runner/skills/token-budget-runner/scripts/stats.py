#!/usr/bin/env python3
"""Small statistics helpers (stdlib only): Wilson CI, Fisher exact, Mann-Whitney U, bootstrap median CI."""
import argparse
import json
import math
import random
import sys

MIN_N = 5
ALPHA = 0.05


def wilson(k, n, z=1.959964):
    """95% Wilson score interval for k successes out of n -> (low, high)."""
    if n <= 0:
        return (0.0, 1.0)
    p = k / float(n)
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def _log_choose(n, k):
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)


def fisher_exact(table):
    """Two-sided Fisher exact p for [[a, b], [c, d]] (sum of tables no more likely than observed)."""
    (a, b), (c, d) = table
    r1, r2, c1, n = a + b, c + d, a + c, a + b + c + d
    denom = _log_choose(n, c1)

    def logp(x):
        return _log_choose(r1, x) + _log_choose(r2, c1 - x) - denom

    lo, hi = max(0, c1 - r2), min(r1, c1)
    ref = logp(a)
    total = sum(math.exp(logp(x)) for x in range(lo, hi + 1) if logp(x) <= ref + 1e-9)
    return min(1.0, total)


def _norm_sf2(z):
    return math.erfc(abs(z) / math.sqrt(2))  # two-sided


def mann_whitney(x, y):
    """Two-sided Mann-Whitney U, normal approximation with tie correction -> (U1, p)."""
    n1, n2 = len(x), len(y)
    if n1 == 0 or n2 == 0:
        return (0.0, 1.0)
    pooled = sorted([(v, 0) for v in x] + [(v, 1) for v in y])
    ranks, ties, i = [0.0] * len(pooled), [], 0
    while i < len(pooled):
        j = i
        while j + 1 < len(pooled) and pooled[j + 1][0] == pooled[i][0]:
            j += 1
        for k in range(i, j + 1):
            ranks[k] = (i + j) / 2.0 + 1
        ties.append(j - i + 1)
        i = j + 1
    r1 = sum(r for r, (_, g) in zip(ranks, pooled) if g == 0)
    u1 = r1 - n1 * (n1 + 1) / 2.0
    n = n1 + n2
    mean = n1 * n2 / 2.0
    var = n1 * n2 / 12.0 * ((n + 1) - sum(t ** 3 - t for t in ties) / (n * (n - 1.0)))
    if var <= 0:
        return (u1, 1.0)
    z = (abs(u1 - mean) - 0.5) / math.sqrt(var)  # continuity correction
    return (u1, _norm_sf2(max(z, 0.0)))


def _median(v):
    s = sorted(v)
    m = len(s) // 2
    return s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2.0


def bootstrap_median_ci(values, n_boot=2000, seed=12345):
    """Seeded 95% percentile bootstrap CI for the median -> (low, high)."""
    if not values:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    k = len(values)
    meds = sorted(_median([values[rng.randrange(k)] for _ in range(k)]) for _ in range(n_boot))
    return (meds[int(0.025 * n_boot)], meds[min(n_boot - 1, int(0.975 * n_boot))])


def significant(a, b, kind):
    """Compare two groups. kind 'pass': a, b are lists of 0/1 (or bool); kind 'sample': numeric lists.
    Returns (bool, p, plain-English sentence). Needs n >= 5 per side and p < 0.05."""
    na, nb = len(a), len(b)
    if na == 0 or nb == 0:
        return (False, 1.0, "no significant difference yet (n=%d vs %d)" % (na, nb))
    if kind in ("pass", "rate", "binary"):
        ka, kb = sum(1 for v in a if v), sum(1 for v in b if v)
        p = fisher_exact([[ka, na - ka], [kb, nb - kb]])
        what = "pass rates %d/%d vs %d/%d" % (ka, na, kb, nb)
    elif kind in ("sample", "tokens", "time", "numeric"):
        p = mann_whitney(a, b)[1]
        what = "medians %.4g vs %.4g" % (_median(a), _median(b))
    else:
        raise ValueError("kind must be 'pass' or 'sample'")
    if min(na, nb) < MIN_N:
        return (False, p, "no significant difference yet (n=%d vs %d; need at least %d each; %s)" % (na, nb, MIN_N, what))
    if p < ALPHA:
        return (True, p, "significant difference (%s, p=%.3g, n=%d vs %d)" % (what, p, na, nb))
    return (False, p, "no significant difference yet (%s, p=%.2g, n=%d vs %d)" % (what, p, na, nb))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Statistics helpers. Example: stats.py compare --kind pass --a 1,1,0,1,1 --b 0,0,1,0,0")
    ap.add_argument("--json", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("compare")
    c.add_argument("--kind", choices=["pass", "sample"], required=True)
    c.add_argument("--a", required=True, help="comma-separated values")
    c.add_argument("--b", required=True)
    w = sub.add_parser("wilson")
    w.add_argument("k", type=int)
    w.add_argument("n", type=int)
    a = ap.parse_args(argv)
    if a.cmd == "wilson":
        lo, hi = wilson(a.k, a.n)
        print(json.dumps([lo, hi]) if a.json else "%d/%d = %.0f%% (95%% CI %.0f%%-%.0f%%)" % (a.k, a.n, 100.0 * a.k / max(a.n, 1), 100 * lo, 100 * hi))
        return 0
    parse = lambda s: [float(v) for v in s.split(",") if v.strip()]
    ok, p, msg = significant(parse(a.a), parse(a.b), a.kind)
    print(json.dumps({"significant": ok, "p": p, "message": msg}) if a.json else msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
