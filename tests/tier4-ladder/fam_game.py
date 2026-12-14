"""GAME: find a winning move in a heaps game (adversarial look-ahead).

Rules (stated exactly in the prompt): heaps H1, H2, ...; a move picks ONE heap and either takes exactly t stones from it,
t from a stated take set (only if the heap has at least t), or, from level 5 on, splits it into two non-empty heaps of
DIFFERENT sizes. A heap of 0 stones is gone; a heap with no allowed action just stays. Whoever cannot move loses.
The model is to move and names one winning move: `H2 -> 9` (heap and its new size) or `H2 -> 4 + 8` (a split).

Levels: (heaps, largest heap N, take-set size, splitting) = 1: (2, 7, 2, no)  2: (3, 12, 2, no)  3: (3, 20, 3, no)
4: (4, 30, 3, no)  5: (4, 16, 2, yes)  6: (5, 24, 2, yes)  7: (5, 36, 3, yes)  8: (6, 50, 3, yes); beyond 8: N x1.4 per
level (rounded), one more heap every second level (L10, L12, ...), take-set size 3 from 1..9, splitting.
Offered up to level 18 (MAX_LEVEL; measured generate time at most 6.4 s for seeds 1-3, under 0.2 s up to level 14);
level 19 took up to 61 s, past the 30 s target.
Take sets are drawn by the seed from 1..m, m = 5, 5, 7, 9 (levels 1-4), 4, 5, 7, 9 (levels 5-8), then 9; level 1 uses
exactly {1, 2}. Every heap is between ceil(N/2) and N stones, all sizes different, at least min(6, the most legal moves
any position of the level can have) legal moves (4 at level 1, else 6), and from level 5 at least one legal split.
Winning moves: exactly one at every level from 2 on. At level 1 (2 heaps, takes {1, 2}, heaps of 4 to 7) exactly one is
impossible (each heap can reach the value of the other, so a won position always has two winning moves), so level 1
allows at most 2 and `check` accepts either. Measured share of random positions with exactly one winning move:
L1 0, L2 18%, L3 6.2%, L4 2.3%, L5 3.3%, L6 1.6%, L7 3.1%, L8 4.5%, L9 2.0%, L10-13 1.1-1.4%, L14 0.45%.
The prompt never claims uniqueness ("At least one move wins ... Give one winning move.") so the wording is the same at
every level. The seed also picks whether a take or a split should win (split levels), so neither kind is a giveaway.

In the head: the value of every heap size up to N under these rules (a table built from the bottom, each entry looking
back at all takes and, with splitting, at every unequal split), then the combination over all heaps, then a search over
all moves for the one that leaves a lost position for the opponent. No move can be judged on its own.

Two-way key: (1) Grundy numbers by dynamic programming (g(n) = mex over g(n - t) and g(a) xor g(n - a), a != n - a);
the winning moves are those that leave xor 0. (2) A separately written recursive Grundy computation with a memo must give
the same set of winning moves on the real instance, every level. (3) A brute-force win/lose search over positions as
sorted tuples of heap sizes (no Grundy numbers) must find the same set of winning moves: on the real instance when it
is small enough (without splitting: always, i.e. levels 1-4 completely, up to 160 stones in all; with splitting: up to
34 stones in all, which no level-5+ instance meets, as level 5 starts at 38), otherwise on three scaled-down sibling
positions with exactly the same rules (same take set, same splitting rule, at most 30 stones in all).
"""
import re

from rng import R, EPOCH

NAME = "game"
TITLE = "Find the winning move"
SKILL = "adversarial look-ahead"
ANSWER_KIND = "line"
MAX_LEVEL = 18           # the highest level whose generate stays under 30 s (seeds 1-3 measured)

# level: (heaps, N, take-set size, splitting, takes drawn from 1..m)
_TABLE = {1: (2, 7, 2, False, 2), 2: (3, 12, 2, False, 5), 3: (3, 20, 3, False, 7), 4: (4, 30, 3, False, 9),
          5: (4, 16, 2, True, 4), 6: (5, 24, 2, True, 5), 7: (5, 36, 3, True, 7), 8: (6, 50, 3, True, 9)}
BF_TOTAL_SPLIT = 34      # brute force on the real instance up to this many stones when splitting is allowed
BF_TOTAL_PLAIN = 160     # ... and without splitting
SIBLING_TOTAL = 30
_BF_MAX_STATES = 400000


def knobs(level):
    level = max(1, int(level))
    if level in _TABLE:
        h, n, k, split, m = _TABLE[level]
    else:
        h, n, k, split, m = 6 + (level - 8) // 2, int(round(50 * 1.4 ** (level - 8))), 3, True, 9
    return {"heaps": h, "N": n, "takes": k, "split": split, "take_max": m, "max_winners": 2 if level == 1 else 1}


# ---------------------------------------------------------------- way 1: Grundy table by dynamic programming
def _table(n_max, takes, split):
    """g[n] and opts[n] = list of (move, value), move = (new size,) for a take or (a, b), a < b, for a split."""
    g = [0] * (n_max + 1)
    opts = [[] for _ in range(n_max + 1)]
    for n in range(n_max + 1):
        o = [((n - t,), g[n - t]) for t in takes if t <= n]
        if split:
            o.extend(((a, n - a), g[a] ^ g[n - a]) for a in range(1, (n + 1) // 2) if a != n - a)
        seen = set(v for _, v in o)
        m = 0
        while m in seen:
            m += 1
        g[n], opts[n] = m, o
    return g, opts


def _wins_dp(heaps, g, opts):
    x = 0
    for n in heaps:
        x ^= g[n]
    wins = []
    for i, n in enumerate(heaps):
        for mv, v in opts[n]:
            if x ^ g[n] ^ v == 0:
                wins.append([i + 1] + list(mv))
    return x, wins


# ---------------------------------------------------------------- way 2: a second Grundy computation (recursive, memo)
def _wins_grundy2(heaps, takes, split):
    memo = {}

    def gr(n):
        if n in memo:
            return memo[n]
        reach = set()
        for t in takes:
            if n - t >= 0:
                reach.add(gr(n - t))
        if split:
            for a in range(1, n):
                b = n - a
                if a < b:
                    reach.add(gr(a) ^ gr(b))
        v = 0
        while v in reach:
            v += 1
        memo[n] = v
        return v

    for n in range(max(heaps) + 1):   # ascending, so the recursion stays shallow
        gr(n)
    total = 0
    for n in heaps:
        total ^= gr(n)
    found = []
    for idx in range(len(heaps)):
        n = heaps[idx]
        rest = total ^ gr(n)
        for t in sorted(takes):
            if t <= n and rest ^ gr(n - t) == 0:
                found.append([idx + 1, n - t])
        if split:
            for a in range(1, n):
                if a < n - a and rest ^ gr(a) ^ gr(n - a) == 0:
                    found.append([idx + 1, a, n - a])
    return total, found


# ---------------------------------------------------------------- way 3: brute-force win/lose search, no Grundy numbers
class _TooBig(Exception):
    pass


def _bf_wins(heaps, takes, split):
    """Winning moves found by plain game-tree search with a memo over sorted tuples of the heaps that still allow an
    action. Raises _TooBig past _BF_MAX_STATES positions."""
    memo = {}

    def can_act(n):
        return n > 0 and (any(t <= n for t in takes) or (split and n >= 3))

    def norm(xs):
        return tuple(sorted(x for x in xs if can_act(x)))

    def children(s):
        for i in range(len(s)):
            n = s[i]
            if i and s[i - 1] == n:
                continue
            rest = s[:i] + s[i + 1:]
            for t in takes:
                if t <= n:
                    yield norm(rest + (n - t,))
            if split:
                for a in range(1, n):
                    if a < n - a:
                        yield norm(rest + (a, n - a))

    def mover_wins(s):
        r = memo.get(s)
        if r is None:
            r = False
            for c in children(s):
                if not mover_wins(c):
                    r = True
                    break
            memo[s] = r
            if len(memo) > _BF_MAX_STATES:
                raise _TooBig()
        return r

    found = []
    for i, n in enumerate(heaps):
        rest = tuple(heaps[:i]) + tuple(heaps[i + 1:])
        for t in sorted(takes):
            if t <= n and not mover_wins(norm(rest + (n - t,))):
                found.append([i + 1, n - t])
        if split:
            for a in range(1, n):
                if a < n - a and not mover_wins(norm(rest + (a, n - a))):
                    found.append([i + 1, a, n - a])
    return found


def _bf_feasible(heaps, split):
    return sum(heaps) <= (BF_TOTAL_SPLIT if split else BF_TOTAL_PLAIN)


def _siblings(key, count=3):
    """Scaled-down positions with exactly the same rules (same take set, same splitting rule)."""
    r = R("tier4", EPOCH, NAME, "sibling", key["takes"], key["split"], key["heaps"])
    out = []
    while len(out) < count:
        h = r.between(2, min(4, len(key["heaps"])))
        hs = r.sample(range(3, SIBLING_TOTAL // h + 2), h)
        if sum(hs) <= SIBLING_TOTAL:
            out.append(hs)
    return out


def crosscheck(key):
    """(failures, how): the key's winning moves against the second Grundy computation (real instance) and the brute
    force (real instance or siblings)."""
    fails = []
    heaps, takes, split = key["heaps"], key["takes"], key["split"]
    x2, w2 = _wins_grundy2(heaps, takes, split)
    if x2 == 0 or sorted(w2) != sorted(key["wins"]):
        fails.append("second Grundy computation disagrees on the instance")
    how = "second Grundy"
    try:
        if not _bf_feasible(heaps, split):
            raise _TooBig()
        if sorted(_bf_wins(heaps, takes, split)) != sorted(key["wins"]):
            fails.append("brute force disagrees on the instance")
        how = "brute force on instance + " + how
    except _TooBig:
        g, opts = _table(SIBLING_TOTAL, takes, split)
        for sib in _siblings(key):
            try:
                if sorted(_bf_wins(sib, takes, split)) != sorted(_wins_dp(sib, g, opts)[1]):
                    fails.append("brute force disagrees on sibling %s" % sib)
            except _TooBig:
                fails.append("sibling %s too large for brute force" % sib)
        how = "brute force on 3 siblings + " + how
    return fails, how


# ---------------------------------------------------------------- generator
def _canon(mv):
    return ("H%d -> %d" % (mv[0], mv[1])) if len(mv) == 2 else ("H%d -> %d + %d" % (mv[0], mv[1], mv[2]))


def _words(nums):
    nums = [str(v) for v in nums]
    return nums[0] if len(nums) == 1 else ", ".join(nums[:-1]) + " or " + nums[-1]


def _position(level, seed):
    kn = knobs(level)
    h, big, k, split, m = kn["heaps"], kn["N"], kn["takes"], kn["split"], kn["take_max"]
    lo = (big + 1) // 2
    root = R("tier4", EPOCH, NAME, level, seed)
    want = "split" if (split and root.child("shape").chance(1, 2)) else "take"
    tries = 0
    for a in range(400):
        takes = [1, 2] if level == 1 else sorted(root.child("rules", a).sample(range(1, m + 1), k))
        g, opts = _table(big, takes, split)
        need = min(6, sum(sorted(len(opts[n]) for n in range(lo, big + 1))[-h:]))
        for b in range(300):
            tries += 1
            r = root.child("pos", a, b)
            heaps = r.sample(range(lo, big + 1), h)
            if sum(len(opts[n]) for n in heaps) < need:
                continue
            if split and not any(n >= 3 for n in heaps):
                continue
            x, wins = _wins_dp(heaps, g, opts)
            if x == 0 or not 1 <= len(wins) <= kn["max_winners"]:
                continue
            kind = "split" if len(wins[0]) == 3 else "take"
            if kind != want and tries < 20000:
                continue
            return kn, takes, heaps, g, opts, wins, need
    raise RuntimeError("game: no position for level %s seed %s" % (level, seed))


def _wrongs(heaps, takes, split, opts, wins):
    out = []
    win_heap = wins[0][0]
    legal = [[i + 1] + list(mv) for i, n in enumerate(heaps) for mv, _ in opts[n]]
    lose_same = [mv for mv in legal if mv[0] == win_heap and mv not in wins]
    lose_other = [mv for mv in legal if mv[0] != win_heap and mv not in wins]
    if lose_same:
        out.append(["a legal move in the same heap that loses", _canon(lose_same[0])])
    if lose_other:
        out.append(["a legal move in another heap that loses", _canon(lose_other[len(lose_other) // 2])])
    n = heaps[win_heap - 1]
    bad = [t for t in range(1, n + 1) if t not in takes]
    if bad:
        out.append(["an illegal take (amount not allowed)", _canon([win_heap, n - bad[0]])])
    if split:
        if n % 2 == 0:
            out.append(["an illegal split into equal parts", "H%d -> %d + %d" % (win_heap, n // 2, n // 2)])
        out.append(["an illegal split whose parts do not add up", "H%d -> %d + %d" % (win_heap, 1, n)])
    else:
        out.append(["a split, which these rules do not allow", "H%d -> %d + %d" % (win_heap, 1, n - 1)])
    out.append(["a heap that does not exist", "H%d -> 1" % (len(heaps) + 1)])
    return out


def generate(level, seed):
    kn, takes, heaps, g, opts, wins, need = _position(level, seed)
    h, split = len(heaps), kn["split"]
    lines = ["You and an opponent play a game with heaps of stones. The players move in turn. A move consists of "
             "choosing ONE heap and doing one of the following with it:",
             "- take away exactly %s stones from it (you can take a number only if the heap has at least that many "
             "stones);" % _words(takes)]
    if split:
        lines.append("- split it into two non-empty heaps of DIFFERENT sizes. A heap of 1 or 2 stones cannot be split; "
                     "a heap of 6 stones can become 1 + 5 or 2 + 4, but not 3 + 3. The two parts are ordinary heaps "
                     "from then on, and either can be chosen in a later move.")
    lines.append("Nothing else is a move, and a move changes exactly one heap. A heap that reaches 0 stones is gone.")
    if 1 not in takes:
        dead = [n for n in range(1, max(takes) + 1) if not any(t <= n for t in takes) and not (split and n >= 3)]
        lines.append("If no action is allowed on a heap (here: a heap of %s stone%s), the heap simply stays as it is "
                     "and nobody can move in it." % (_words(dead), "" if dead == [1] else "s"))
    lines.append("The player who cannot make any move on their turn loses (so the player who makes the last move wins).")
    lines.append("")
    lines.append("The heaps now: %s." % ", ".join("H%d = %d" % (i + 1, n) for i, n in enumerate(heaps)))
    lines.append("")
    lines.append("It is your turn. At least one move wins against perfect play. Give one winning move: a move after "
                 "which you can force a win however the opponent plays.")
    lines.append("")
    ex = h + 1
    form = ("Give the heap and what becomes of it. After a take, give the number of stones left in that heap (0 if you "
            "take the whole heap): `H%d -> 6` would mean heap H%d is left with 6 stones." % (ex, ex))
    if split:
        form += " For a split, give the two new heaps: `H%d -> 2 + 7`." % ex
    form += " (There is no heap H%d here; this only shows the form.)" % ex
    lines.append(form)
    lines.append("Finish with one line, for example: `ANSWER: H%d -> 6`" % ex)
    prompt = "\n".join(lines) + "\n"
    key = {"heaps": heaps, "takes": takes, "split": split, "wins": wins,
           "wrong": _wrongs(heaps, takes, split, opts, wins)}
    meta = dict(kn, take_set=takes, moves=sum(len(opts[n]) for n in heaps), min_moves=need, winners=len(wins),
                chars=len(prompt))
    return {"prompt": prompt, "key": key, "meta": meta}


# ---------------------------------------------------------------- grading
_ANS_RE = re.compile(r"^h\s*(\d+)\s*(?:-+>|=+>|→|:|=)\s*(\d+)\s*(?:\+\s*(\d+))?$")


def _parse(text):
    t = str(text).strip()
    while len(t) >= 2 and t[0] in "`'\"*" and t[-1] == t[0]:
        t = t[1:-1].strip()
    t = t.rstrip(".").strip().lower()
    m = _ANS_RE.match(t)
    if not m:
        return None
    nums = [int(m.group(1)), int(m.group(2))]
    if m.group(3) is not None:
        nums.append(int(m.group(3)))
    return nums


def check(key, answer):
    try:
        mv = _parse(answer)
        if mv is None:
            return False, "unreadable: expected `Hk -> n` or `Hk -> a + b`"
        heaps, takes = key["heaps"], key["takes"]
        i = mv[0]
        if not 1 <= i <= len(heaps):
            return False, "there is no heap H%d" % i
        n = heaps[i - 1]
        if len(mv) == 2:
            if mv[1] >= n:
                return False, "illegal: a take must leave fewer stones than the heap has"
            if n - mv[1] not in takes:
                return False, "illegal: that take removes a number of stones the rules do not allow"
            mv_c = mv
        else:
            if not key["split"]:
                return False, "illegal: splitting is not allowed in this game"
            a, b = sorted(mv[1:])
            if a < 1:
                return False, "illegal: both parts of a split must be non-empty"
            if a + b != n:
                return False, "illegal: the two parts do not add up to the heap"
            if a == b:
                return False, "illegal: the two parts must have different sizes"
            mv_c = [i, a, b]
        if mv_c in [list(w) for w in key["wins"]]:
            return True, "ok"
        return False, "a legal move, but it loses: the opponent can force a win after it"
    except Exception as e:  # never raise
        return False, "unreadable answer (%s)" % type(e).__name__


def reference(key):
    return _canon(key["wins"][0])


def wrong(key):
    return [(lab, ans) for lab, ans in key["wrong"]]


def _lenient(mv):
    i = mv[0]
    if len(mv) == 2:
        return ["H%d->%d" % (i, mv[1]), "  h%d  ->  %d " % (i, mv[1]), "`H%d -> %d`" % (i, mv[1]),
                "H%d -> %d." % (i, mv[1]), "H%d => %d" % (i, mv[1])]
    return ["H%d->%d+%d" % (i, mv[1], mv[2]), "H%d -> %d + %d" % (i, mv[2], mv[1]), " h%d ->  %d+ %d" % (i, mv[2], mv[1]),
            "`H%d -> %d + %d`" % (i, mv[1], mv[2])]


def shape(level, seeds=range(1, 31)):
    """(share of instances whose winning moves are all in the largest heap, kinds of winning moves seen)."""
    largest, kinds = 0, set()
    for s in seeds:
        key = generate(level, s)["key"]
        top = key["heaps"].index(max(key["heaps"])) + 1
        if all(w[0] == top for w in key["wins"]):
            largest += 1
        kinds.update("split" if len(w) == 3 else "take" for w in key["wins"])
    return largest / float(len(list(seeds))), sorted(kinds)


def selfcheck(levels=(1, 2, 3, 4), seeds=(1, 2)):
    fails = []
    for level in levels:
        kn = knobs(level)
        for seed in seeds:
            tag = "%s L%s s%s" % (NAME, level, seed)
            a, b = generate(level, seed), generate(level, seed)
            if a != b:
                fails.append(tag + ": not deterministic")
            key, prompt = a["key"], a["prompt"]
            heaps, takes, split = key["heaps"], key["takes"], key["split"]
            lo = (kn["N"] + 1) // 2
            if len(set(heaps)) != len(heaps) or not all(lo <= n <= kn["N"] for n in heaps):
                fails.append(tag + ": heap sizes out of range or repeated")
            if len(takes) != kn["takes"] or (level == 1 and takes != [1, 2]):
                fails.append(tag + ": wrong take set")
            f, _ = crosscheck(key)
            fails.extend(tag + ": " + x for x in f)
            if not 1 <= len(key["wins"]) <= kn["max_winners"]:
                fails.append(tag + ": wrong number of winning moves")
            g, opts = _table(kn["N"], takes, split)
            legal = [[i + 1] + list(mv) for i, n in enumerate(heaps) for mv, _ in opts[n]]
            if len(legal) < a["meta"]["min_moves"] or a["meta"]["min_moves"] < min(6, kn["heaps"] * kn["takes"]):
                fails.append(tag + ": too few legal moves")
            if split and not any(len(mv) == 3 for mv in legal):
                fails.append(tag + ": no legal split")
            for mv in legal:  # every legal move: accepted exactly when it wins
                if check(key, _canon(mv))[0] != (mv in key["wins"]):
                    fails.append(tag + ": check wrong on legal move %s" % _canon(mv))
            if not check(key, reference(key))[0]:
                fails.append(tag + ": reference rejected")
            for w in key["wins"]:
                for form in _lenient(w):
                    if not check(key, form)[0]:
                        fails.append(tag + ": lenient form rejected: %r" % form)
                if _canon(w) in prompt:
                    fails.append(tag + ": a winning move occurs in the prompt")
            ws = wrong(key)
            if len(ws) < 2:
                fails.append(tag + ": fewer than 2 wrong answers")
            labels = " ".join(lab for lab, _ in ws)
            if "illegal" not in labels or "loses" not in labels:
                fails.append(tag + ": wrong answers lack a losing or an illegal move")
            for lab, ans in ws:
                ok, detail = check(key, ans)
                if ok:
                    fails.append(tag + ": wrong answer accepted (%s)" % lab)
                if reference(key) in detail:
                    fails.append(tag + ": detail holds the answer")
            if ("ANSWER: " + reference(key)) in prompt or reference(key) in prompt:
                fails.append(tag + ": the answer occurs in the prompt")
            ex = re.findall(r"`ANSWER: (.*?)`", prompt)
            if not ex or check(key, ex[-1])[1].startswith(("ok", "a legal")):
                fails.append(tag + ": the format example is a legal move")
            if any(ord(c) > 126 or (ord(c) < 32 and c != "\n") for c in prompt):
                fails.append(tag + ": prompt not plain ASCII")
            if any(line != line.rstrip() for line in prompt.split("\n")):
                fails.append(tag + ": trailing spaces")
        share, kinds = shape(level)
        if share >= 0.7:
            fails.append("%s L%s: the winning heap is the largest in %d%% of 30 seeds" % (NAME, level, share * 100))
        if "take" not in kinds or (kn["split"] and "split" not in kinds):
            fails.append("%s L%s: winning moves over 30 seeds lack a kind: %s" % (NAME, level, kinds))
    return fails


if __name__ == "__main__":
    f = selfcheck()
    print("selfcheck %s: %s" % (NAME, "OK" if not f else "; ".join(f)))
    raise SystemExit(1 if f else 0)
