"""COUNT: count strings that avoid forbidden blocks (modelling plus exact big-number arithmetic).

Levels (k letters, length n, forbidden blocks, extra rule "first letter differs from last"):
(2,6,1,no) (2,10,2,no) (3,9,2,no) (3,12,3,yes) (3,18,4,yes) (4,20,4,yes) (4,30,5,yes) (4,44,6,yes);
beyond level 8: n x1.5 per level, one more block per level up to 8, k stays 4.
Blocks have length 2 to 4, none contains another; from level 3 one has length >= 3; from level 4 two different blocks
overlap (a proper suffix of one is a prefix of the other) and one block overlaps itself (like ABA);
the count is positive and at least k^(n/3).
In the head: build the "how much of a forbidden block am I in the middle of" states, run a table over n positions
(with the first letter remembered when the extra rule applies) and add up numbers that grow to 10+ digits exactly.
Two-way key: automaton DP (state = longest suffix that starts a block) against a memoised recursion on the last
3 letters, plus brute-force enumeration whenever k^n <= 300000.
"""
import itertools
import re

from rng import R, EPOCH

NAME = "count"
TITLE = "Count the strings that avoid forbidden blocks"
SKILL = "modelling plus exact big-number arithmetic"
ANSWER_KIND = "line"

_TABLE = {1: (2, 6, 1), 2: (2, 10, 2), 3: (3, 9, 2), 4: (3, 12, 3), 5: (3, 18, 4), 6: (4, 20, 4), 7: (4, 30, 5),
          8: (4, 44, 6)}
_LETTERS = "ABCD"


def knobs(level):
    level = max(1, int(level))
    if level in _TABLE:
        k, n, p = _TABLE[level]
    else:
        k = 4
        n = int(round(_TABLE[8][1] * 1.5 ** (level - 8)))
        p = min(8, 6 + level - 8)
    return {"letters": k, "length": n, "patterns": p, "extra": level >= 4}


def _self_overlap(p):
    return any(p[:j] == p[-j:] for j in range(1, len(p)))


def _overlap(a, b):
    return any(a[-j:] == b[:j] for j in range(1, min(len(a), len(b))))


def _count_dp(k, n, pats, extra):
    """Automaton DP. A state is the longest suffix of the text so far that is a proper prefix of a block."""
    alpha = _LETTERS[:k]
    prefixes = set()
    for p in pats:
        for j in range(len(p)):
            prefixes.add(p[:j])

    def step(s, c):
        t = s + c
        if any(t.endswith(p) for p in pats):
            return None
        for j in range(len(t) + 1):
            if t[j:] in prefixes:
                return t[j:]
        return ""

    total = 0
    for f in (alpha if extra else [None]):
        start = {}
        if f is None:
            start[("", "")] = 1
        else:
            s0 = step("", f)
            if s0 is not None:
                start[(s0, f)] = 1
        cur = start
        for _ in range(n if f is None else n - 1):
            nxt = {}
            for (s, last), v in cur.items():
                for c in alpha:
                    t = step(s, c)
                    if t is not None:
                        nxt[(t, c)] = nxt.get((t, c), 0) + v
            cur = nxt
        for (s, last), v in cur.items():
            if f is None or last != f:
                total += v
    return total


def _count_rec(k, n, pats, extra):
    """Memoised recursion over (letters left, last 3 letters, first letter)."""
    alpha = _LETTERS[:k]
    memo = {}

    def rec(left, last3, first):
        if left == 0:
            return 0 if (extra and last3[-1] == first) else 1
        key = (left, last3, first)
        if key in memo:
            return memo[key]
        tot = 0
        for c in alpha:
            t = last3 + c
            if any(t.endswith(p) for p in pats):
                continue
            tot += rec(left - 1, t[-3:], first)
        memo[key] = tot
        return tot

    return sum(rec(n - 1, f, f) for f in alpha)


def _count_brute(k, n, pats, extra):
    tot = 0
    for tup in itertools.product(_LETTERS[:k], repeat=n):
        s = "".join(tup)
        if extra and s[0] == s[-1]:
            continue
        if any(p in s for p in pats):
            continue
        tot += 1
    return tot


def _patterns(r, k, count, level):
    alpha = _LETTERS[:k]
    for _ in range(500):
        pats = []
        while len(pats) < count:
            ln = r.between(2, 4) if level >= 3 else r.between(2, 3)
            p = "".join(r.choice(alpha) for _ in range(ln))
            if any(p in q or q in p for q in pats):
                continue
            pats.append(p)
        if level >= 3 and max(len(p) for p in pats) < 3:
            continue
        if level >= 4:
            if not any(_self_overlap(p) for p in pats):
                continue
            if not any(_overlap(a, b) for a in pats for b in pats if a != b):
                continue
        return pats
    raise RuntimeError("count: no pattern set")


def _build(level, seed):
    kn = knobs(level)
    k, n, extra = kn["letters"], kn["length"], kn["extra"]
    root = R("tier4", EPOCH, NAME, level, seed)
    for attempt in range(300):
        r = root.child("try", attempt)
        pats = _patterns(r, k, kn["patterns"], level)
        total = _count_dp(k, n, pats, extra)
        if total <= 0 or total ** 3 < k ** n:
            continue
        wrongs = []
        cand = [("ignored the first-letter rule", _count_dp(k, n, pats, False)) if extra
                else ("counted length n-1", _count_dp(k, n - 1, pats, False)),
                ("dropped the last forbidden block", _count_dp(k, n, pats[:-1], extra)),
                ("counted length n+1", _count_dp(k, n + 1, pats, extra))]
        for lab, v in cand:
            if v != total and all(v != w[1] for w in wrongs):
                wrongs.append((lab, v))
        if len(wrongs) >= 2:
            return pats, total, wrongs
    raise RuntimeError("count: no instance for level %s seed %s" % (level, seed))


def generate(level, seed):
    kn = knobs(level)
    pats, total, wrongs = _build(level, seed)
    k, n = kn["letters"], kn["length"]
    prompt = ("Consider strings of length %d written with the letters %s (each position holds one of them, and a "
              "letter may repeat).\nA string is allowed when none of these forbidden blocks occurs in it as "
              "consecutive letters, overlapping occurrences included: %s.\n"
              % (n, ", ".join(_LETTERS[:k]), ", ".join(pats)))
    if kn["extra"]:
        prompt += "In addition, an allowed string must not have the same letter at its first and its last position.\n"
    prompt += ("\nHow many allowed strings are there? Give the exact number.\n"
               "Finish with one line holding just that whole number, for example: `ANSWER: 12345`\n")
    key = {"count": total, "k": k, "n": n, "patterns": pats, "extra": kn["extra"],
           "wrong": [[lab, str(v)] for lab, v in wrongs]}
    return {"prompt": prompt, "key": key, "meta": dict(kn, chars=len(prompt))}


_NUM = re.compile(r"\d+|\d{1,3}(?:[,   ]\d{3})+")


def check(key, answer):
    try:
        text = str(answer).strip().strip("`'\"*$ ").strip()
        text = re.sub(r"^(?i:answer)\s*:\s*", "", text).strip("`'\"*$ ").strip()
        if not _NUM.fullmatch(text):
            return False, "the answer must be one whole number"
        val = int(re.sub(r"\D", "", text))
        return (val == key["count"]), ("ok" if val == key["count"] else "number differs")
    except Exception as e:  # never raise
        return False, "unreadable answer (%s)" % type(e).__name__


def reference(key):
    return str(key["count"])


def wrong(key):
    return [(lab, ans) for lab, ans in key["wrong"]]


def selfcheck(levels=(1, 2, 3, 4), seeds=(1, 2)):
    fails = []
    for level in levels:
        for seed in seeds:
            tag = "%s L%s s%s" % (NAME, level, seed)
            a, b = generate(level, seed), generate(level, seed)
            if a != b:
                fails.append(tag + ": not deterministic")
            key = a["key"]
            k, n, pats, extra = key["k"], key["n"], key["patterns"], key["extra"]
            if _count_rec(k, n, pats, extra) != key["count"]:
                fails.append(tag + ": memoised recursion disagrees with the automaton DP")
            if k ** n <= 300000 and _count_brute(k, n, pats, extra) != key["count"]:
                fails.append(tag + ": brute force disagrees")
            for p in pats:
                if len(p) < 2 or len(p) > 4:
                    fails.append(tag + ": bad pattern length")
                if any(p != q and p in q for q in pats):
                    fails.append(tag + ": a pattern contains another")
            if len(set(pats)) != len(pats):
                fails.append(tag + ": duplicate pattern")
            if level >= 3 and max(len(p) for p in pats) < 3:
                fails.append(tag + ": no pattern of length 3+")
            if level >= 4:
                if not any(_self_overlap(p) for p in pats):
                    fails.append(tag + ": no self-overlap")
                if not any(_overlap(x, y) for x in pats for y in pats if x != y):
                    fails.append(tag + ": no overlapping pair")
            if key["count"] <= 0 or key["count"] ** 3 < k ** n:
                fails.append(tag + ": count too small")
            if not check(key, reference(key))[0]:
                fails.append(tag + ": reference rejected")
            c = key["count"]
            for variant in ("{:,}".format(c), " " + str(c) + " ", "`%d`" % c, "ANSWER: %d" % c):
                if not check(key, variant)[0]:
                    fails.append(tag + ": tolerant form rejected: %r" % variant)
            ws = wrong(key)
            if len(ws) < 2:
                fails.append(tag + ": fewer than 2 wrong answers")
            for lab, ans in ws:
                if int(ans) == c or check(key, ans)[0]:
                    fails.append(tag + ": wrong answer accepted (%s)" % lab)
            for junk in ("", "abc", None, "12 34", "1,2"):
                try:
                    if check(key, junk)[0]:
                        fails.append(tag + ": junk accepted %r" % (junk,))
                except Exception:
                    fails.append(tag + ": check raised")
            if str(c) in a["prompt"]:
                fails.append(tag + ": the answer occurs in the prompt")
    return fails


if __name__ == "__main__":
    f = selfcheck()
    print("selfcheck %s: %s" % (NAME, "OK" if not f else "; ".join(f)))
    raise SystemExit(1 if f else 0)
