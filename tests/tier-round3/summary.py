#!/usr/bin/env python3
"""Every tier-round-3 figure quoted in RESULTS.md and SKILL.md, recomputed from the stored runs.

  results3.json          first sample, 7 tasks x 4 settings (70 runs)
  results3_confirm.json  second sample, the 3 tasks where anything had gone wrong (96 runs)
  results3_rule.json     the same 3 tasks with one sentence put before the request (72 runs, no Opus)
  results3_fable.json    Fable 5.2 at low, medium, high and xhigh effort on 3 of the tasks, no sentence (36 runs)

  python3 summary.py
"""
import json
import os
from math import comb

HERE = os.path.dirname(os.path.abspath(__file__))
ARMS = ("haiku/low", "haiku/high", "sonnet/medium", "opus/high")
HARD = "trap-revenue"


def rows(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        d = json.load(f)
    return d["rows"], d.get("prompt_prefix")


def fisher(a, n1, b, n2):
    """Two-sided Fisher exact test: a of n1 right against b of n2 right."""
    k, total = a + b, comb(n1 + n2, a + b)
    p0 = comb(n1, a) * comb(n2, b) / total
    return sum(comb(n1, x) * comb(n2, k - x) / total for x in range(max(0, k - n2), min(n1, k) + 1)
               if comb(n1, x) * comb(n2, k - x) / total <= p0 + 1e-12)


def tally(rs, keep):
    out = {}
    for r in rs:
        if keep(r):
            t = out.setdefault(r["model"] + "/" + r["effort"], [0, 0, 0.0, 0])
            t[0] += 1 if r["passed"] else 0
            t[1] += 1
            t[2] += r.get("usd") or r.get("cost_usd") or 0
            t[3] += r["requests"]
    return out


def line(label, t):
    print("  %-38s" % label + "".join("%-16s" % ("%d of %d" % tuple(t[a][:2]) if a in t else "-") for a in ARMS))


def main():
    first, _ = rows("results3.json")
    confirm, _ = rows("results3_confirm.json")
    rule, prefix = rows("results3_rule.json")
    plain = first + confirm
    print("  %-38s" % "" + "".join("%-16s" % a for a in ARMS))
    hard = tally(plain, lambda r: r["task"] == HARD)
    rest = tally(plain, lambda r: r["task"] != HARD)
    line("definition task, no sentence", hard)
    line("six other tasks, no sentence", rest)
    line("second sample alone, 3 tasks", tally(confirm, lambda r: True))
    ruled = tally(rule, lambda r: r["task"] == HARD)
    line("definition task, with the sentence", ruled)
    line("all 3 tasks, with the sentence", tally(rule, lambda r: True))
    print("\nthe sentence: %r" % prefix)
    print("\ndefinition task, without against with the sentence (two-sided Fisher exact):")
    for a in ARMS[:3]:
        print("  %-14s %d of %d -> %d of %d   p = %.4f" % (a, hard[a][0], hard[a][1], ruled[a][0], ruled[a][1],
                                                           fisher(hard[a][0], hard[a][1], ruled[a][0], ruled[a][1])))
    c = tally(confirm, lambda r: True)
    print("\nsecond sample, Opus at high effort against each cheaper setting:")
    for a in ARMS[:3]:
        print("  %-14s %d of %d against %d of %d   p = %.4f" % (a, c[a][0], c[a][1], c["opus/high"][0], c["opus/high"][1],
                                                                 fisher(c[a][0], c[a][1], c["opus/high"][0], c["opus/high"][1])))
    print("\nlist price and requests per run on the definition task:")
    for label, t in (("no sentence", hard), ("with the sentence", ruled)):
        print("  %-18s" % label + "  ".join("%s $%.4f, %.1f requests" % (a, t[a][2] / t[a][1], t[a][3] / t[a][1])
                                            for a in ARMS if a in t))
    asked = [(r["effort"], tuple(r.get("efforts_in_log") or [])) for r in plain + rule]
    same = sum(1 for want, got in asked if got == (want,))
    print("\neffort recorded in the log equals the effort asked for: %d of %d runs" % (same, len(asked)))
    wrong = {}
    for r in plain:
        if r["task"] == HARD and not r["passed"]:
            wrong[r.get("note") or "other"] = wrong.get(r.get("note") or "other", 0) + 1
    print("wrong answers on the definition task, no sentence: %s" % wrong)
    fable, _ = rows("results3_fable.json")
    f = tally(fable, lambda r: True)
    fh = tally(fable, lambda r: r["task"] == HARD)
    print("\nFable 5.2, no sentence (trap-revenue, trap-levels, context-port):")
    for a in sorted(f, key=lambda x: ["low", "medium", "high", "xhigh"].index(x.split("/")[1])):
        print("  %-14s all 3 tasks %d of %d, definition task %d of %d, $%.4f and %.1f requests a run" % (
            a, f[a][0], f[a][1], fh[a][0], fh[a][1], f[a][2] / f[a][1], f[a][3] / f[a][1]))
    right = sum(t[0] for t in fh.values())
    total = sum(t[1] for t in fh.values())
    print("definition task, Fable (all efforts) against each setting without the sentence (two-sided Fisher exact):")
    for a in ARMS:
        print("  %-14s %d of %d against %d of %d   p = %.4f" % (a, hard[a][0], hard[a][1], right, total,
                                                             fisher(hard[a][0], hard[a][1], right, total)))
    same = sum(1 for r in fable if tuple(r.get("efforts_in_log") or []) == (r["effort"],))
    print("Fable runs whose logged effort equals the effort asked for: %d of %d" % (same, len(fable)))


if __name__ == "__main__":
    main()
