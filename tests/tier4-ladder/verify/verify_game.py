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
