#!/usr/bin/env python3
"""Reviewer's independent solve of B1, B2, B3 from the spec text in DESIGN.md."""
import itertools, datetime, calendar
from fractions import Fraction

# ---- B1
used = Fraction(32, 10) * 2**30
incl = 2 * 10**9
over = used - incl
blocks = -(-over // (100 * 10**6))            # started blocks = ceiling
print("B1 overage bytes", float(over), "blocks", blocks, "charge %.2f" % (blocks * 0.15))
# trap values
print("  GiB read as GB        :", "%.2f" % (-(-(Fraction(32, 10) * 10**9 - incl) // 10**8) * 0.15))
print("  floor instead of ceil :", "%.2f" % ((over // 10**8) * 0.15))
print("  both in binary units  :", "%.2f" % (-(-(Fraction(32, 10) * 2**30 - 2 * 2**30) // 10**8) * 0.15))
print("  MB read as MiB blocks :", "%.2f" % (-(-over // (100 * 2**20)) * 0.15))
print("  all binary (GiB, MiB) :", "%.2f" % (-(-(Fraction(12, 10) * 2**30) // (100 * 2**20)) * 0.15))
print("  pro-rata no blocks    :", "%.2f" % float(over / 10**8 * Fraction(15, 100)))

# ---- B2 (datetime) and again with a hand-rolled day count (no datetime)
def actual(y, m):
    d = min(30, calendar.monthrange(y, m)[1])
    dt = datetime.date(y, m, d)
    while dt.weekday() >= 5:
        dt += datetime.timedelta(days=1)
    return dt
dates = [actual(2027, m) for m in range(1, 13)]
print("B2 dates", [d.isoformat() for d in dates])
have = {(d.year, d.month) for d in dates} | {(actual(2026, 12).year, actual(2026, 12).month)}
print("B2 Dec-2026 nominal lands on", actual(2026, 12), actual(2026, 12).strftime("%A"))
print("B2 empty", ["2027-%02d" % m for m in range(1, 13) if (2027, m) not in have])
# second method: 1 Jan 2027 is a Friday (index 4 with Monday=0), count days by hand
ml = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
out = []
for m in range(12):
    d = min(30, ml[m]); doy = sum(ml[:m]) + d - 1; wd = (4 + doy) % 7
    add = {5: 2, 6: 1}.get(wd, 0); d2, m2 = d + add, m
    if d2 > ml[m]:
        d2 -= ml[m]; m2 += 1
    out.append("2027-%02d-%02d" % (m2 + 1, d2))
print("B2 by hand", out == [d.isoformat() for d in dates])

# ---- B3 brute force and transfer-state count
def brute(n, bad=("AA", "BCB", "ACB"), ends="diff"):
    c = 0
    for t in itertools.product("ABC", repeat=n):
        s = "".join(t)
        if any(b in s for b in bad):
            continue
        if ends == "diff" and s[0] == s[-1]:
            continue
        if ends == "same" and s[0] != s[-1]:
            continue
        c += 1
    return c

def dp(n, bad=("AA", "BCB", "ACB")):
    # state = (first letter, last two letters)
    st = {}
    for a in "ABC":
        for b in "ABC":
            if a + b not in bad:
                st[(a, a + b)] = 1
    for _ in range(n - 2):
        nx = {}
        for (f, l2), v in st.items():
            for ch in "ABC":
                if l2[1] + ch in bad or l2 + ch in bad:
                    continue
                nx[(f, l2[1] + ch)] = nx.get((f, l2[1] + ch), 0) + v
        st = nx
    return sum(v for (f, l2), v in st.items() if f != l2[1]), sum(st.values())

print("B3 brute", brute(9), "dp", dp(9))
print("  no end condition", brute(9, ends="any"), " same ends", brute(9, ends="same"))
print("  ABC for ACB", brute(9, ("AA", "BCB", "ABC")), " CBC for BCB", brute(9, ("AA", "CBC", "ACB")))
print("  length 8", brute(8), " length 10", brute(10))
print("  CAB for ACB", brute(9, ("AA", "BCB", "CAB")), " BAB?", brute(9, ("AA", "BAB", "ACB")), " drop AA", brute(9, ("BCB", "ACB")),
      " drop BCB", brute(9, ("AA", "ACB")), " drop ACB", brute(9, ("AA", "BCB")))
print("  per-length totals (no end cond) :", [brute(n, ends="any") for n in range(1, 10)])
