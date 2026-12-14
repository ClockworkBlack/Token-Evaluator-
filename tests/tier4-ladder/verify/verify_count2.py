"""Independent solver for the COUNT2 family (LINE / RING / NECKLACE counts).

Written from the prompt text alone. The prompt gives an alphabet, a word length n, a list of
forbidden blocks and optional quotas ("the letter X occurs exactly q times in the word").

Method (exact integer arithmetic):

* Let m be the longest forbidden block and w = m - 1. A state is a w-letter window that contains
  no forbidden block. An edge u -> v adds one letter c (v = u[1:] + c) and is allowed when no
  forbidden block is a suffix of u + c. Every window of length <= m of a word ends at one such
  edge, so this graph sees every block occurrence.
* LINE: a word is a valid start window followed by n - w allowed edges. A DP over
  (quota counts, window) gives the count; the quota letters are counted as they are placed.
* RING and the rotation fixed-point counts: closed walks of length d in the window graph are in
  bijection with the cyclic words of length d whose periodic extension avoids every block (this
  holds for every d >= 1, also d < w). The quota-graded trace of T^d, kept as one numpy array of
  shape (qa+1, qb+1, S, S) with columns gathered through predecessor indices, gives
  F(d, a, b) = number of such cyclic words with a letters of the first quota letter and b of the
  second. One run of n steps gives every d at once.
  RING = F(n, qa, qb).
* NECKLACE by Burnside over the cyclic group of order n: a rotation by k fixes exactly the words
  u^(n/d), d = gcd(k, n), with |u| = d; such a word is ring-valid iff u's periodic extension is,
  and it meets the quotas iff u holds qa/(n/d), qb/(n/d) of them (0 if not divisible). So
  NECKLACE = (1/n) * sum_{d | n} phi(n/d) * F(d, qa*d/n, qb*d/n).

numpy int64 is used only when an a-priori bound on every entry (the number of words of the
length with the quota counts) stays below 2**62; otherwise the arrays use Python ints (object
dtype). Cross-checks (see check_count2 in __main__ with --check): plain enumeration of all
words for the small levels, and a second independent method for all levels (Aho-Corasick
automaton DP; RING by fixing the first w letters and feeding them again after the last letter;
Burnside fixed points by direct enumeration of short periods).

CLI: python3 verify_count2.py DIR  -> per prompt file: name, ANSWER line, seconds.
     python3 verify_count2.py DIR --check  -> also run the cross-checks where feasible.
"""
import itertools
import math
import os
import re
import sys
import time

import numpy as np


def parse(prompt_text):
    n = int(re.search(r"Consider words of length (\d+) written", prompt_text).group(1))
    lt = re.search(r"written with the letters ([A-Z, ]+?) \(", prompt_text).group(1)
    letters = [c.strip() for c in lt.split(",")]
    fb = re.search(r"These are the forbidden blocks: ([A-Z, ]+)\.", prompt_text).group(1)
    forb = [b.strip() for b in fb.split(",")]
    quotas = [(x, int(q)) for x, q in
              re.findall(r"Quota: the letter ([A-Z]) occurs exactly (\d+) times? in the word\.", prompt_text)]
    nq_lines = len(re.findall(r"^Quota:", prompt_text, re.M))
    if nq_lines != len(quotas):
        raise ValueError("unparsed quota line")
    return n, letters, forb, quotas


def _bad_suffix(s, forb):
    return any(s.endswith(b) for b in forb)


def _contains(s, forb):
    return any(b in s for b in forb)


def solve_counts(n, letters, forb, quotas):
    k = len(letters)
    m = max(len(b) for b in forb)
    w = m - 1
    qletters = [x for x, _ in quotas]
    qvals = [q for _, q in quotas]
    while len(qletters) < 2:            # pad to two quota dimensions (a dummy letter never seen)
        qletters.append(None)
        qvals.append(0)
    qa, qb = qvals
    La, Lb = qletters

    if w == 0:
        raise ValueError("blocks of length 1 not supported")
    states = ["".join(t) for t in itertools.product(letters, repeat=w) if not _contains("".join(t), forb)]
    S = len(states)
    idx = {s: i for i, s in enumerate(states)}
    # predecessor gather: for target v and first letter x of the predecessor u = x + v[:-1];
    # index S is an all-zero padding row used when that predecessor or edge is not allowed
    preds = []
    for x in letters:
        P = np.full(S, S, dtype=np.int64)
        for j, v in enumerate(states):
            u = x + v[:-1]
            if u in idx and not _bad_suffix(u + v[-1], forb):
                P[j] = idx[u]
        preds.append(P)
    lastA = np.array([v[-1] == La for v in states])
    lastB = np.array([v[-1] == Lb for v in states])
    plain = ~(lastA | lastB)

    # overflow guard: an entry after t <= n steps counts letter sequences of length t with the
    # given quota counts (the start window is fixed), so it is at most the bound below
    free = k - sum(1 for x in qletters if x is not None)
    bound = 0
    for a in range(qa + 1):
        for b in range(qb + 1):
            if a + b <= n:
                bound = max(bound, math.comb(n, a) * math.comb(n - a, b) * max(free, 1) ** (n - a - b))
    dtype = np.int64 if bound < 2 ** 62 else object

    def step(Mx):
        # Mx[j, a, b, ...]: axis 0 is the current window (row S stays zero); one more letter
        G = Mx[preds[0]]
        for P in preds[1:]:
            G += Mx[P]
        out = np.zeros_like(Mx)
        out[:S][plain] = G[plain]
        if La is not None:
            out[:S][lastA, 1:] = G[lastA, :-1]
        if Lb is not None:
            out[:S][lastB, :, 1:] = G[lastB, :, :-1]
        return out

    # LINE
    vec = np.zeros((S + 1, qa + 1, qb + 1), dtype=dtype)
    for i, s in enumerate(states):
        a = s.count(La) if La else 0
        b = s.count(Lb) if Lb else 0
        if a <= qa and b <= qb:
            vec[i, a, b] += 1
    for _ in range(n - w):
        vec = step(vec)
    line = int(sum(int(x) for x in vec[:S, qa, qb]))

    # traces F(d, a, b) for d = 1..n; last axis is the start window
    Mt = np.zeros((S + 1, qa + 1, qb + 1, S), dtype=dtype)
    for i in range(S):
        Mt[i, 0, 0, i] = 1
    F = {}
    divs = [d for d in range(1, n + 1) if n % d == 0]
    ar = np.arange(S)
    for d in range(1, n + 1):
        Mt = step(Mt)
        if d in divs:
            diag = Mt[ar, :, :, ar]          # shape (S, qa+1, qb+1)
            F[d] = np.array([[sum(int(x) for x in diag[:, a, b]) for b in range(qb + 1)]
                             for a in range(qa + 1)], dtype=object)
    ring = int(F[n][qa, qb])

    tot = 0
    for d in divs:
        r = n // d
        if qa % r or qb % r:
            continue
        tot += _phi(r) * int(F[d][qa // r, qb // r])
    assert tot % n == 0
    return line, ring, tot // n


def _phi(x):
    r = x
    p = 2
    y = x
    while p * p <= y:
        if y % p == 0:
            while y % p == 0:
                y //= p
            r -= r // p
        p += 1
    if y > 1:
        r -= r // y
    return r


def solve(prompt_text):
    line, ring, neck = solve_counts(*parse(prompt_text))
    return "ANSWER: %d | %d | %d" % (line, ring, neck)


# ---------------------------------------------------------------- cross-checks
def _quota_ok(word, quotas):
    return all(word.count(x) == q for x, q in quotas)


def _periodic_ok(u, forb, m):
    d = len(u)
    s = u * ((m + d) // d + 2)
    return not any(b in s[i:i + len(b)] for i in range(d) for b in forb)


def brute(n, letters, forb, quotas):
    """Enumerate every word meeting the quotas."""
    m = max(len(b) for b in forb)
    ql = [x for x, _ in quotas]
    others = [c for c in letters if c not in ql]
    nq = sum(q for _, q in quotas)
    line = ring = 0
    neck = set()

    def placements(pos, qs):
        if not qs:
            yield {}
            return
        (x, q), rest = qs[0], qs[1:]
        for c in itertools.combinations(pos, q):
            left = [p for p in pos if p not in c]
            for d in placements(left, rest):
                d = dict(d)
                for p in c:
                    d[p] = x
                yield d

    for pl in placements(list(range(n)), list(quotas)):
        free = [p for p in range(n) if p not in pl]
        for fill in itertools.product(others, repeat=n - nq):
            arr = [None] * n
            for p, x in pl.items():
                arr[p] = x
            for p, c in zip(free, fill):
                arr[p] = c
            word = "".join(arr)
            if _contains(word, forb):
                continue
            line += 1
            if _contains(word + word[:m - 1], forb):
                continue
            ring += 1
            neck.add(min(word[i:] + word[:i] for i in range(n)))
    return line, ring, len(neck)


class _AC:
    def __init__(self, letters, forb):
        self.goto = [{}]
        self.fail = [0]
        self.bad = [False]
        for b in forb:
            s = 0
            for c in b:
                if c not in self.goto[s]:
                    self.goto.append({})
                    self.fail.append(0)
                    self.bad.append(False)
                    self.goto[s][c] = len(self.goto) - 1
                s = self.goto[s][c]
            self.bad[s] = True
        order = []
        queue = list(self.goto[0].values())
        while queue:
            s = queue.pop(0)
            order.append(s)
            for c, t in self.goto[s].items():
                f = self.fail[s]
                while f and c not in self.goto[f]:
                    f = self.fail[f]
                self.fail[t] = self.goto[f].get(c, 0) if self.goto[f].get(c, 0) != t else 0
                self.bad[t] = self.bad[t] or self.bad[self.fail[t]]
                queue.append(t)
        self.delta = []
        for s in range(len(self.goto)):
            row = {}
            for c in letters:
                t = s
                while t and c not in self.goto[t]:
                    t = self.fail[t]
                row[c] = self.goto[t].get(c, 0)
            self.delta.append(row)


def method_b(n, letters, forb, quotas):
    """Aho-Corasick DP; RING by fixing the first m-1 letters and re-feeding them after w_n."""
    ac = _AC(letters, forb)
    m = max(len(b) for b in forb)
    qd = dict(quotas)

    def run(start_state, start_counts, length):
        cur = {(start_state, start_counts): 1}
        for _ in range(length):
            nxt = {}
            for (s, cnt), v in cur.items():
                for c in letters:
                    t = ac.delta[s][c]
                    if ac.bad[t]:
                        continue
                    nc = cnt
                    if c in qd:
                        nc = tuple(x + (1 if l == c else 0) for x, l in zip(cnt, sorted(qd)))
                        if nc[sorted(qd).index(c)] > qd[c]:
                            continue
                    nxt[(t, nc)] = nxt.get((t, nc), 0) + v
            cur = nxt
        return cur

    target = tuple(qd[x] for x in sorted(qd))
    zero = tuple(0 for _ in qd)
    line = sum(v for (s, c), v in run(0, zero, n).items() if c == target)

    def ring_count(d, tgt):
        w = m - 1
        if d < w:
            return None
        total = 0
        for p in itertools.product(letters, repeat=w):
            p = "".join(p)
            s = 0
            ok = True
            for c in p:
                s = ac.delta[s][c]
                if ac.bad[s]:
                    ok = False
                    break
            if not ok:
                continue
            cnt = tuple(p.count(x) for x in sorted(qd))
            if any(a > b for a, b in zip(cnt, tgt)):
                continue
            for (st, c), v in run(s, cnt, d - w).items():
                if c != tgt:
                    continue
                t = st
                good = True
                for ch in p:
                    t = ac.delta[t][ch]
                    if ac.bad[t]:
                        good = False
                        break
                if good:
                    total += v
        return total

    ring = ring_count(n, target)
    tot = 0
    for d in range(1, n + 1):
        if n % d:
            continue
        r = n // d
        if any(q % r for q in target):
            continue
        tg = tuple(q // r for q in target)
        f = ring_count(d, tg)
        if f is None:   # short period: enumerate u directly
            f = sum(1 for u in itertools.product(letters, repeat=d)
                    if tuple("".join(u).count(x) for x in sorted(qd)) == tg
                    and _periodic_ok("".join(u), forb, m))
        tot += _phi(r) * f
    return line, ring, tot // n


def _brute_size(n, letters, quotas):
    rest = n
    size = 1
    for _, q in quotas:
        size *= math.comb(rest, q)
        rest -= q
    return size * (len(letters) - len(quotas)) ** rest


def main(argv):
    d = argv[1]
    check = "--check" in argv
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".txt"):
            continue
        text = open(os.path.join(d, fn)).read()
        t0 = time.time()
        ans = solve(text)
        dt = time.time() - t0
        print("%s  %s  %.2fs" % (fn, ans, dt), flush=True)
        if check:
            args = parse(text)
            got = tuple(int(x) for x in ans.split(":")[1].split("|"))
            b = method_b(*args)
            print("    method_b %s %s" % (b, "OK" if b == got else "MISMATCH"), flush=True)
            if _brute_size(args[0], args[1], args[3]) <= 3_000_000:
                br = brute(*args)
                print("    brute    %s %s" % (br, "OK" if br == got else "MISMATCH"), flush=True)


if __name__ == "__main__":
    main(sys.argv)
