"""Independent verifier for the GAME family (heaps game, take set + optional unequal split).

solve(prompt_text) parses take set, split rule and heaps from the text alone and returns a reply
ending in `ANSWER: H<i> -> <left>` or `ANSWER: H<i> -> <a> + <b>` (a < b).
winning_moves(prompt_text) returns every winning move in that form, sorted.

Two methods that must agree (a disagreement raises RuntimeError):
 1. Plain memoised win/lose search over positions (sorted tuple of heaps that still have a move,
    since a heap with no move never matters). No game theory. Run under a time budget of
    METHOD1_SECONDS (20 s) per instance; if it does not finish it is skipped.
    On the 42 prompts it finishes for levels 1-5 (up to 4 heaps, largest heap 29 without splits,
    16 with splits; L5 takes 1-18 s) and times out at 20 s from level 6 on (5 heaps, heap 18-24, splits).
 2. Sprague-Grundy values per heap (mex over takes and over splits a xor b), a winning move is
    one after which the xor of the heap values is 0. Always run.

GAME X levels (L9-L12): see the section at the end (period_free, decoys, all_winning_moves, analyse_x).
CLI: python3 verify_game.py --x DIR [--no-search]   (--no-search skips the 20 s search, Grundy only)
"""
import re
import time

METHOD1_SECONDS = 20.0


class _Timeout(Exception):
    pass


def parse(text):
    m = re.search(r"- take away exactly ([\d, ]+(?: or \d+)?) stones? from it", text)
    takes = sorted(int(x) for x in re.findall(r"\d+", m.group(1)))
    split = "- split it into two non-empty heaps of DIFFERENT sizes" in text
    hs = re.search(r"The heaps now: (.*?)\.\n", text).group(1)
    heaps = [int(x) for x in re.findall(r"H\d+ = (\d+)", hs)]
    return takes, split, heaps


def _heap_moves(h, takes, split):
    """Resulting heap-lists (tuples of nonzero sizes) with a label, for one heap of size h."""
    out = []
    for k in takes:
        if h >= k:
            out.append((("take", h - k), (h - k,) if h - k else ()))
    if split:
        for a in range(1, (h + 1) // 2):
            b = h - a
            if a < b:
                out.append((("split", a, b), (a, b)))
    return out


def _fmt(i, lab):
    if lab[0] == "take":
        return "H%d -> %d" % (i + 1, lab[1])
    return "H%d -> %d + %d" % (i + 1, lab[1], lab[2])


def _method2(takes, split, heaps):
    n = max(heaps)
    g = [0] * (n + 1)
    for h in range(1, n + 1):
        s = set()
        for lab, parts in _heap_moves(h, takes, split):
            v = 0
            for p in parts:
                v ^= g[p]
            s.add(v)
        x = 0
        while x in s:
            x += 1
        g[h] = x
    tot = 0
    for h in heaps:
        tot ^= g[h]
    res = set()
    for i, h in enumerate(heaps):
        rest = tot ^ g[h]
        for lab, parts in _heap_moves(h, takes, split):
            v = rest
            for p in parts:
                v ^= g[p]
            if v == 0:
                res.add(_fmt(i, lab))
    return res


def _method1(takes, split, heaps, budget):
    deadline = time.time() + budget
    memo = {}
    cnt = [0]

    def live(parts):
        return [p for p in parts if p >= min(takes) or (split and p >= 3)]

    def win(pos):  # player to move wins?
        r = memo.get(pos)
        if r is not None:
            return r
        cnt[0] += 1
        if cnt[0] % 2000 == 0 and time.time() > deadline:
            raise _Timeout
        r = False
        for i, h in enumerate(pos):
            if i and pos[i - 1] == h:
                continue
            rest = pos[:i] + pos[i + 1:]
            for lab, parts in _heap_moves(h, takes, split):
                nxt = tuple(sorted(rest + tuple(live(parts))))
                if not win(nxt):
                    r = True
                    break
            if r:
                break
        memo[pos] = r
        return r

    try:
        import sys
        sys.setrecursionlimit(100000)
        res = set()
        for i, h in enumerate(heaps):
            rest = [x for j, x in enumerate(heaps) if j != i]
            for lab, parts in _heap_moves(h, takes, split):
                nxt = tuple(sorted(live(rest) + live(parts)))
                if not win(nxt):
                    res.add(_fmt(i, lab))
        return res
    except (_Timeout, RecursionError):
        return None


def winning_moves(prompt_text):
    takes, split, heaps = parse(prompt_text)
    m2 = _method2(takes, split, heaps)
    m1 = _method1(takes, split, heaps, METHOD1_SECONDS)
    winning_moves.last_method1_ran = m1 is not None
    if m1 is not None and m1 != m2:
        raise RuntimeError("method disagreement: search %r vs grundy %r" % (sorted(m1), sorted(m2)))
    return sorted(m2)


def solve(prompt_text):
    ms = winning_moves(prompt_text)
    if not ms:
        raise RuntimeError("no winning move found")
    return "Found by search / Grundy values.\nANSWER: " + ms[0]


# ---------------------------------------------------------------------------------------------
# GAME X levels (L9-L12). Additions only: nothing above changes what it returns for the base levels.
# Definitions follow the solver packet game_x.md (level table, X1-X4):
#  X1 aperiodic: no (preperiod p0 >= 0, period p >= 1) with p0 + 2p <= N + 1 fits g(0..N), i.e. there is no
#     such pair with g(n) == g(n + p) for every n with p0 <= n and n + p <= N. Here N = the largest heap
#     (g(0..N) is exactly what solving the prompt needs; the packet does not name N otherwise).
#  X2 decoy under misreading mi: a move legal under BOTH the real rules and mi, that does not win under the
#     real rules, yet leaves xor-value 0 under mi's Grundy values.
#       m1: takes only (no splits);  m2: splits into equal parts also allowed;
#       m3: take any number from 1 to the largest in the take set (the split rule as read in the prompt).
#  X3 decoys >= 3, take set lacks 1, the (only) winning move is a split.
#  X4 decoys >= 4, every heap value >= 2, heap values pairwise different.
# ---------------------------------------------------------------------------------------------

MISREADINGS = ("m1", "m2", "m3")


def _rule(takes, split, reading=None):
    """(take tuple, split mode) with split mode None / 'unequal' / 'any'."""
    sm = "unequal" if split else None
    if reading is None:
        return tuple(sorted(takes)), sm
    if reading == "m1":
        return tuple(sorted(takes)), None
    if reading == "m2":
        return tuple(sorted(takes)), ("any" if split else None)
    if reading == "m3":
        return tuple(range(1, max(takes) + 1)), sm
    raise ValueError(reading)


def _rule_moves(h, rule):
    """{label: parts} for one heap of size h; labels as _heap_moves (take -> left, split a <= b)."""
    takes, sm = rule
    out = {}
    for k in takes:
        if h >= k:
            out[("take", h - k)] = (h - k,) if h - k else ()
    if sm:
        for a in range(1, h // 2 + 1):
            b = h - a
            if a < b or sm == "any":
                out[("split", a, b)] = (a, b)
    return out


def grundy_values(rule, n):
    g = [0] * (n + 1)
    for h in range(1, n + 1):
        s = set()
        for parts in _rule_moves(h, rule).values():
            v = 0
            for p in parts:
                v ^= g[p]
            s.add(v)
        x = 0
        while x in s:
            x += 1
        g[h] = x
    return g


def period_free(g):
    """X1 test on the list g = g(0..N): True when NO (p0, p) with p0 + 2p <= N + 1 fits."""
    N = len(g) - 1
    for p in range(1, (N + 1) // 2 + 1):
        for p0 in range(0, N + 2 - 2 * p):
            if all(g[n] == g[n + p] for n in range(p0, N - p + 1)):
                return False
    return True


def _after(heaps, g, i, parts):
    v = 0
    for j, h in enumerate(heaps):
        if j != i:
            v ^= g[h]
    for p in parts:
        v ^= g[p]
    return v


def all_winning_moves(takes, split, heaps):
    """Every winning move under the real rules (Grundy), sorted, in answer form."""
    rule = _rule(takes, split)
    g = grundy_values(rule, max(heaps))
    res = []
    for i, h in enumerate(heaps):
        for lab, parts in _rule_moves(h, rule).items():
            if _after(heaps, g, i, parts) == 0:
                res.append(_fmt(i, lab))
    return sorted(res)


def decoys(takes, split, heaps):
    """{reading: sorted list of decoy moves} for m1, m2, m3 as defined in the packet (X2)."""
    real = _rule(takes, split)
    n = max(heaps)
    g = grundy_values(real, n)
    out = {}
    for r in MISREADINGS:
        mr = _rule(takes, split, r)
        gm = grundy_values(mr, n)
        lst = []
        for i, h in enumerate(heaps):
            rm = _rule_moves(h, real)
            mm = _rule_moves(h, mr)
            for lab in rm:
                if lab not in mm:
                    continue  # must be legal under both
                parts = rm[lab]
                if _after(heaps, g, i, parts) != 0 and _after(heaps, gm, i, parts) == 0:
                    lst.append(_fmt(i, lab))
        out[r] = sorted(lst)
    return out


def _stated_dead(text):
    """Heap sizes the prompt says have no move ('here: a heap of 1 or 2 stones'), or [] if no sentence."""
    m = re.search(r"If no action is allowed on a heap \(here: a heap of ([^)]*?) stones?\)", text)
    return sorted(int(x) for x in re.findall(r"\d+", m.group(1))) if m else []


def analyse_x(text, run_method1=True):
    t0 = time.time()
    takes, split, heaps = parse(text)
    real = _rule(takes, split)
    g = grundy_values(real, max(heaps))
    wins = all_winning_moves(takes, split, heaps)
    m1note = "grundy only"
    old2 = sorted(_method2(takes, split, heaps))  # the existing Grundy code (method 2)
    if old2 != wins:
        raise RuntimeError("new Grundy code disagrees with existing method 2: %r vs %r" % (wins, old2))
    if not wins:
        ans = "(none)"
    elif run_method1:
        try:
            # the existing entry point on the X prompt: runs search (time budget) + Grundy, raises on disagreement
            ans = solve(text).splitlines()[-1]
            m1note = "search agrees" if winning_moves.last_method1_ran else "search timed out"
        except MemoryError:
            ans = "ANSWER: " + wins[0]
            m1note = "search out of memory"
        if ans != "ANSWER: " + wins[0]:
            raise RuntimeError("solve() answer %r is not the first winning move %r" % (ans, wins[0]))
    else:
        ans = "ANSWER: " + wins[0]  # same choice solve() makes (first of the sorted list)
    dec = decoys(takes, split, heaps)
    union = sorted(set(m for r in MISREADINGS for m in dec[r]))
    dead = [h for h in range(1, max(heaps) + 1) if not _rule_moves(h, real)]
    return {
        "takes": takes, "split": split, "heaps": heaps, "answer": ans, "wins": wins,
        "aperiodic": period_free(g), "decoys": dec, "decoy_union": union,
        "decoy_sum": sum(len(dec[r]) for r in MISREADINGS),
        "values": [g[h] for h in heaps], "dead": dead, "stated_dead": _stated_dead(text),
        "method1": m1note, "seconds": time.time() - t0,
    }


def check_x_claims(level, a):
    """Packet claims for ladder level 9..12 (X1..X4). Returns list of (claim, ok)."""
    x = level - 8
    c = [("exactly one winning move", len(a["wins"]) == 1),
         ("no-move sentence matches rules", a["stated_dead"] == a["dead"])]
    if x >= 1:
        c.append(("aperiodic (X1)", a["aperiodic"]))
    need = {2: 2, 3: 3, 4: 4}.get(x)
    if need:
        c.append(("decoys >= %d (distinct moves)" % need, len(a["decoy_union"]) >= need))
    if x == 3:
        c.append(("take set lacks 1", 1 not in a["takes"]))
        c.append(("winning move is a split", len(a["wins"]) == 1 and "+" in a["wins"][0]))
    if x == 4:
        v = a["values"]
        c.append(("every heap value >= 2", min(v) >= 2))
        c.append(("heap values pairwise different", len(set(v)) == len(v)))
    return c


def _main_x(d, run_method1=True):
    import os
    fails = 0
    slow = 0.0
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".txt"):
            continue
        text = open(os.path.join(d, fn)).read()
        a = analyse_x(text, run_method1)
        mlev = re.match(r"L(\d+)", fn)
        level = int(mlev.group(1)) if mlev else 0
        claims = check_x_claims(level, a) if level >= 9 else []
        bad = [k for k, ok in claims if not ok]
        fails += len(bad)
        slow = max(slow, a["seconds"])
        print("%s  %s" % (fn, a["answer"]))
        print("   winning moves: %d %s  (%s)" % (len(a["wins"]), a["wins"], a["method1"]))
        print("   aperiodic: %s   takes %s" % ("yes" if a["aperiodic"] else "no", a["takes"]))
        print("   decoys: " + "  ".join("%s=%d %s" % (r, len(a["decoys"][r]), a["decoys"][r]) for r in MISREADINGS)
              + "  distinct=%d sum=%d" % (len(a["decoy_union"]), a["decoy_sum"]))
        print("   heap values: %s   seconds: %.2f" % (a["values"], a["seconds"]))
        print("   claims: %d/%d ok%s" % (len(claims) - len(bad), len(claims), ("  FAILED: " + "; ".join(bad)) if bad else ""))
    print("failed claims: %d   slowest: %.2f s" % (fails, slow))
    return fails


if __name__ == "__main__":
    import sys
    args = sys.argv[1:]
    if args and args[0] == "--x" and len(args) >= 2:
        sys.exit(1 if _main_x(args[1], "--no-search" not in args) else 0)
    print("usage: verify_game.py --x DIR [--no-search]")
    sys.exit(2)
