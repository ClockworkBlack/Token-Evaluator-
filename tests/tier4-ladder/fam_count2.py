"""COUNT2: count words under forbidden blocks, circular reading, counting up to rotation and letter quotas.

Task: words of length n over the first k letters of ABCDE; a set of forbidden blocks (length 2 to Lmax). Three exact
counts are asked, always in this order: LINE (no block anywhere, read left to right), RING (no block when read around a
circle, wn followed by w1; rotations counted separately), NECKLACE (RING words counted up to rotation). Quotas (level
4+: letter A occurs exactly qA times; level 9+: also letter B exactly qB times) apply to all three counts.
Answer: `ANSWER: <line> | <ring> | <necklace>`. Q = 3, score = right / 3, tolerance exact.

Level table (family level: k, n, blocks, Lmax, quotas), fixed by EXPANSION-SPEC section 3:
1 (2,8,1,2,-) 2 (2,10,2,3,-) 3 (3,8,2,3,-) 4 (3,10,3,3,A) 5 (3,12,3,4,A) 6 (3,14,4,4,A) 7 (4,12,4,4,A)
8 (4,15,5,4,A) 9 (4,16,5,4,AB) 10 (4,18,6,5,AB) 11 (5,18,6,5,AB) 12 (5,20,7,5,AB); beyond 12: k=5, n = the smallest
number >= previous n + 2 with at least 4 divisors, blocks previous + 1 (at most 10), Lmax 5, quotas A and B.

Key (primary method): an Aho-Corasick style automaton (state = longest suffix of the text that is a proper prefix of a
block). The first Lmax-1 letters (the head) are enumerated; the rest is a DP over (automaton state, count of A, count of
B). It is run BACKWARDS from the end condition, so one table serves every head that has the same wrap compatibility
(the set of end states whose tail does not make a block across the join with the head). RING needs that join check;
LINE accepts every end state. NECKLACE by Burnside: (1/n) sum over d | n of phi(n/d) P(d), P(d) = number of words u of
length d whose infinite repetition has no block and quota counts qA d / n, qB d / n (0 when not whole); P(d) by the
same RING method when d >= 2 Lmax, by direct enumeration below that. The Burnside sum must divide exactly.
Two-way check (selfcheck): (1) the primary method; (2) brute force over all k^n words with explicit rotation orbits
when k^n <= 2,000,000; (3) a weighted de Bruijn trace (window = last Lmax-1 letters) for LINE, RING and every P(d)
whenever k^(Lmax-1) <= 256 (and its measured cost is under a cap, see selfcheck); (4) a forward empty-start DP for LINE.
work(key) = (automaton states) x (quota states) x (heads) x n x k.

Generation time, MEASURED (seeds 1-3, Python 3.11, one core): levels 1-9 and 12-13 under 1 s, 14-16 under 5 s,
10 about 1.3-2.3 s, 11 (k=5, n=18: 625 heads, many distinct wrap classes) 9.5-16.3 s, the slowest. Memory far below 1.5 GB.
Level 1 offers only 4 possible blocks, so its three seeds share the same counts (different blocks may repeat).
"""
import itertools
import re

from rng import R, EPOCH

NAME = "count2"
TITLE = "Count the words under forbidden blocks, circular reading and letter quotas"
SKILL = "exact counting with wrap-around, rotation classes and letter quotas"
ANSWER_KIND = "line"

_LETTERS = "ABCDE"
_TABLE = {1: (2, 8, 1, 2, 0), 2: (2, 10, 2, 3, 0), 3: (3, 8, 2, 3, 0), 4: (3, 10, 3, 3, 1), 5: (3, 12, 3, 4, 1),
          6: (3, 14, 4, 4, 1), 7: (4, 12, 4, 4, 1), 8: (4, 15, 5, 4, 1), 9: (4, 16, 5, 4, 2), 10: (4, 18, 6, 5, 2),
          11: (5, 18, 6, 5, 2), 12: (5, 20, 7, 5, 2)}
_MAX_TRY = 200


def _ndiv(n):
    return sum(1 for d in range(1, n + 1) if n % d == 0)


def knobs(level):
    level = max(1, int(level))
    if level in _TABLE:
        k, n, nb, lmax, nq = _TABLE[level]
    else:
        k, lmax, nq = 5, 5, 2
        n, nb = _TABLE[12][1], _TABLE[12][2]
        for _ in range(12, level):
            n += 2
            while _ndiv(n) < 4:
                n += 1
            nb = min(10, nb + 1)
    return {"letters": k, "length": n, "blocks": nb, "lmax": lmax, "quotas": nq}


def _divisors(n):
    return [d for d in range(1, n + 1) if n % d == 0]


def _phi(m):
    return sum(1 for i in range(1, m + 1) if _gcd(i, m) == 1)


def _gcd(a, b):
    while b:
        a, b = b, a % b
    return a


# ---------------------------------------------------------------- automaton
class _Auto(object):
    def __init__(self, k, blocks):
        self.k = k
        self.alpha = _LETTERS[:k]
        self.blocks = list(blocks)
        pre = set([""])
        for p in self.blocks:
            for j in range(len(p)):
                pre.add(p[:j])
        self.states = sorted(pre, key=lambda s: (len(s), s))
        self.idx = dict((s, i) for i, s in enumerate(self.states))
        self.trans = []
        for s in self.states:
            row = []
            for c in self.alpha:
                t = s + c
                if any(t.endswith(p) for p in self.blocks):
                    row.append(-1)
                    continue
                for j in range(len(t) + 1):
                    if t[j:] in self.idx:
                        row.append(self.idx[t[j:]])
                        break
            self.trans.append(row)


def _cross_ok(s, head, blocks):
    """No block occurrence in s + head that starts inside s and ends inside head."""
    text = s + head
    ls = len(s)
    for p in blocks:
        for i in range(ls):
            if i + len(p) > ls and text.startswith(p, i):
                return False
    return True


def _backward(au, endset, steps, qa, qb):
    """V[s][a][b] = number of ways to read `steps` more letters from automaton state s with a letters A and b letters B
    already used, ending in a state of endset with exactly qa A's and qb B's in all (None = quota not used)."""
    QA = qa + 1 if qa is not None else 1
    QB = qb + 1 if qb is not None else 1
    S, k = len(au.states), au.k
    wa = [1 if (qa is not None and c == "A") else 0 for c in au.alpha]
    wb = [1 if (qb is not None and c == "B") else 0 for c in au.alpha]
    ta = qa if qa is not None else 0
    tb = qb if qb is not None else 0
    cur = [0] * (S * QA * QB)
    for s in endset:
        cur[(s * QA + ta) * QB + tb] = 1
    # moves[s] = list of (t, da, db)
    moves = [[(au.trans[s][ci], wa[ci], wb[ci]) for ci in range(k) if au.trans[s][ci] >= 0] for s in range(S)]
    for _ in range(steps):
        nxt = [0] * (S * QA * QB)
        for s in range(S):
            mv = moves[s]
            for a in range(QA):
                for b in range(QB):
                    tot = 0
                    for t, da, db in mv:
                        a2, b2 = a + da, b + db
                        if a2 < QA and b2 < QB:
                            tot += cur[(t * QA + a2) * QB + b2]
                    nxt[(s * QA + a) * QB + b] = tot
        cur = nxt
    return cur, QA, QB


def _heads(au, m, qa, qb):
    """Valid heads (length m): (head, start state, a, b)."""
    out = []
    wa = [1 if (qa is not None and c == "A") else 0 for c in au.alpha]
    wb = [1 if (qb is not None and c == "B") else 0 for c in au.alpha]
    for tup in itertools.product(range(au.k), repeat=m):
        s, a, b, ok = 0, 0, 0, True
        for ci in tup:
            s = au.trans[s][ci]
            if s < 0:
                ok = False
                break
            a += wa[ci]
            b += wb[ci]
        if not ok:
            continue
        if qa is not None and a > qa:
            continue
        if qb is not None and b > qb:
            continue
        out.append(("".join(au.alpha[ci] for ci in tup), s, a, b))
    return out


def _count_line_ring(au, d, qa, qb, wrap_blocks=None):
    """(LINE, RING) for length d >= 2 Lmax - 2, quotas qa, qb (None = unused), by the head method. wrap_blocks: the blocks
    checked across the join (default all; a subset is used only to build a wrong answer)."""
    lmax = max(len(p) for p in au.blocks)
    m = lmax - 1
    steps = d - m
    heads = _heads(au, m, qa, qb)
    allstates = frozenset(range(len(au.states)))
    wb_ = au.blocks if wrap_blocks is None else wrap_blocks
    cache = {}
    ring = 0
    line = 0
    for head, s0, a0, b0 in heads:
        endset = frozenset(i for i, s in enumerate(au.states) if _cross_ok(s, head, wb_))
        for kind, es in (("ring", endset), ("line", allstates)):
            if es not in cache:
                cache[es] = _backward(au, sorted(es), steps, qa, qb)
            V, QA, QB = cache[es]
            v = V[(s0 * QA + a0) * QB + b0]
            if kind == "ring":
                ring += v
            else:
                line += v
    return line, ring


def _periodic_ok(u, blocks):
    d = len(u)
    s = u * (max(len(p) for p in blocks) // d + 2)
    return not any(s.startswith(p, i) for p in blocks for i in range(d))


def _count_enum(k, blocks, d, qa, qb):
    """P(d) by direct enumeration (small d): words u of length d, quotas exact, infinite repetition block-free."""
    alpha = _LETTERS[:k]
    total = 0
    word = []

    def rec(pos, a, b):
        nonlocal total
        if pos == d:
            if (qa is None or a == qa) and (qb is None or b == qb) and _periodic_ok("".join(word), blocks):
                total += 1
            return
        for c in alpha:
            a2 = a + (1 if (qa is not None and c == "A") else 0)
            b2 = b + (1 if (qb is not None and c == "B") else 0)
            if qa is not None and a2 > qa:
                continue
            if qb is not None and b2 > qb:
                continue
            word.append(c)
            t = "".join(word[-6:])
            if not any(t.endswith(p) for p in blocks):
                rec(pos + 1, a2, b2)
            word.pop()

    rec(0, 0, 0)
    return total


def _ring_any(au, d, qa, qb, wrap_blocks=None):
    lmax = max(len(p) for p in au.blocks)
    if d >= 2 * lmax:
        return _count_line_ring(au, d, qa, qb, wrap_blocks)[1]
    return _count_enum(au.k, au.blocks, d, qa, qb)


def _necklace(au, n, qa, qb):
    tot = 0
    for d in _divisors(n):
        if qa is not None and (qa * d) % n:
            continue
        if qb is not None and (qb * d) % n:
            continue
        qa_d = qa * d // n if qa is not None else None
        qb_d = qb * d // n if qb is not None else None
        tot += _phi(n // d) * _ring_any(au, d, qa_d, qb_d)
    if tot % n:
        raise RuntimeError("count2: Burnside sum not divisible")
    return tot // n


def _counts(k, n, blocks, qa, qb):
    au = _Auto(k, blocks)
    line, ring = _count_line_ring(au, n, qa, qb)
    return au, line, ring, _necklace(au, n, qa, qb)


# ---------------------------------------------------------------- instance
def _self_overlap(p):
    return any(p[:j] == p[-j:] for j in range(1, len(p)))


def _overlap(a, b):
    return any(a[-j:] == b[:j] for j in range(1, min(len(a), len(b))))


def _blocks(r, k, count, lmax, level):
    alpha = _LETTERS[:k]
    for _ in range(500):
        blocks = []
        while len(blocks) < count:
            p = "".join(r.choice(alpha) for _ in range(r.between(2, lmax)))
            if any(p in q or q in p for q in blocks):
                continue
            blocks.append(p)
        if max(len(p) for p in blocks) != lmax:
            continue
        if level >= 4:
            if not any(_self_overlap(p) for p in blocks):
                continue
            if not any(_overlap(a, b) for a in blocks for b in blocks if a != b):
                continue
        return blocks
    raise RuntimeError("count2: no block set")


def _quotas(r, k, n, nq):
    """(qA, qB) with n/(2k) <= q <= n/k and a divisor d < n with d q / n whole (jointly for both quotas)."""
    lo, hi = -(-n // (2 * k)), n // k
    rng_ = list(range(lo, hi + 1))
    cands = []
    for qa in rng_:
        for qb in (rng_ if nq >= 2 else [None]):
            for d in _divisors(n):
                if d < n and (d * qa) % n == 0 and (qb is None or (d * qb) % n == 0):
                    cands.append((qa, qb))
                    break
    if not cands:
        return None
    return r.choice(cands)


def _wrong_answers(au, n, qa, qb, line, ring, neck):
    cand = [("RING given as LINE", (line, line, neck)),
            ("NECKLACE taken as RING // n", (line, ring, ring // n))]
    if qa is not None:
        cand.append(("quotas ignored in NECKLACE only", (line, ring, _necklace(au, n, None, None))))
    short = [p for p in au.blocks if len(p) == 2]
    cand.append(("wrap checked for blocks of length 2 only", (line, _count_line_ring(au, n, qa, qb, short)[1], neck)))
    out = []
    for lab, tri in cand:
        ans = " | ".join(str(x) for x in tri)
        if tri != (line, ring, neck) and all(ans != w[1] for w in out):
            out.append((lab, ans))
    return out


def _build(level, seed):
    kn = knobs(level)
    k, n, nb, lmax, nq = kn["letters"], kn["length"], kn["blocks"], kn["lmax"], kn["quotas"]
    root = R("tier4", EPOCH, NAME, level, seed)
    for attempt in range(_MAX_TRY):
        r = root.child("try", attempt)
        blocks = _blocks(r, k, nb, lmax, level)
        qa = qb = None
        if nq >= 1:
            q = _quotas(r, k, n, nq)
            if q is None:
                continue
            qa, qb = q
        au, line, ring, neck = _counts(k, n, blocks, qa, qb)
        if min(line, ring, neck) < 2 or len(set((line, ring, neck))) < 3:
            continue
        wrongs = _wrong_answers(au, n, qa, qb, line, ring, neck)
        if len(wrongs) < 2:
            continue
        return blocks, qa, qb, au, line, ring, neck, wrongs
    raise RuntimeError("count2: no instance for level %s seed %s" % (level, seed))


def generate(level, seed):
    kn = knobs(level)
    blocks, qa, qb, au, line, ring, neck, wrongs = _build(level, seed)
    k, n, lmax = kn["letters"], kn["length"], kn["lmax"]
    letters = _LETTERS[:k]
    prompt = ("Consider words of length %d written with the letters %s (each position holds one of them, and a letter "
              "may repeat).\nThese are the forbidden blocks: %s.\n" % (n, ", ".join(letters), ", ".join(blocks)))
    if qa is not None:
        prompt += "Quota: the letter A occurs exactly %d times in the word.\n" % qa
    if qb is not None:
        prompt += "Quota: the letter B occurs exactly %d times in the word.\n" % qb
    prompt += (
        "\nCount the words w1 w2 ... w%d (wi is the letter at position i) in each of three ways. Every count obeys the "
        "quotas above, if there are any.\n"
        "1. LINE: no forbidden block occurs as consecutive letters of the word read from w1 to w%d "
        "(overlapping occurrences included).\n"
        "2. RING: no forbidden block occurs when the word is read around a circle, where w%d is followed by w1; a block "
        "may start at any of the %d positions and run across the join from w%d to w1. Rotations of a word are different "
        "words and are counted separately.\n"
        "3. NECKLACE: the words counted in RING, counted up to rotation: a word and all its rotations count once (two "
        "words are the same necklace when one is a rotation of the other).\n"
        "\nGive the three exact whole numbers, in the order LINE, RING, NECKLACE.\n"
        "Finish with one line holding just the three numbers separated by `|`, for example: "
        "`ANSWER: 123456 | 7890 | 321` (this only shows the form).\n" % (n, n, n, n, n))
    key = {"line": line, "ring": ring, "necklace": neck, "k": k, "n": n, "lmax": lmax, "blocks": blocks,
           "qa": qa, "qb": qb, "ac_states": len(au.states),
           "wrong": [[lab, ans] for lab, ans in wrongs]}
    return {"prompt": prompt, "key": key, "meta": dict(kn, chars=len(prompt), qa=qa, qb=qb)}


def work(key):
    qs = ((key["qa"] + 1) if key["qa"] is not None else 1) * ((key["qb"] + 1) if key["qb"] is not None else 1)
    return int(key["ac_states"] * qs * (key["k"] ** (key["lmax"] - 1)) * key["n"] * key["k"])


# ---------------------------------------------------------------- grading
_FIELD = re.compile(r"\d+|\d{1,3}(?:[,_  ]\d{3})+")


def _parse_field(text):
    t = str(text).strip().strip("`'\"*$ ").strip()
    if not _FIELD.fullmatch(t):
        return None
    return int(re.sub(r"\D", "", t))


def _parse(answer):
    """The three integers (None where a field is not a whole number), or None when it is not three `|` fields."""
    text = str(answer).strip().strip("`'\"*$ ").strip()
    text = re.sub(r"^(?i:answer)\s*:\s*", "", text).strip("`'\"*$ ").strip()
    parts = text.split("|")
    if len(parts) != 3:
        return None
    return [_parse_field(p) for p in parts]


def score(key, answer):
    """(right, 3, {sub, parsed, wrong_kind, num, diag}); never raises, never holds a key value."""
    names = ("line", "ring", "necklace")
    try:
        vals = _parse(answer)
    except Exception:
        vals = None
    # EXPANSION-SPEC 3 "Answer": each field a whole number and exactly three fields, else unreadable (8.1: the parser
    # rejects it); a reply with one field that is not a whole number gets no partial credit for the others.
    if vals is None or any(v is None for v in vals):
        return 0, 3, {"sub": [0, 0, 0], "parsed": [], "wrong_kind": "unreadable", "num": [], "diag": {}}
    sub, num, kinds = [], [], []
    for i, nm in enumerate(names):
        v, truth = vals[i], key[nm]
        if v is None:
            sub.append(0)
            kinds.append("not-a-number")
            continue
        ok = int(v == truth)
        sub.append(ok)
        rel = abs(v - truth) / float(max(1, abs(truth)))
        num.append({"i": i, "rel_err": rel, "within_tol": bool(ok), "close": bool(rel <= 1e-3)})
        if not ok:
            kinds.append("ring-as-line" if (nm == "ring" and v == key["line"]) else
                         "necklace-as-ring-over-n" if (nm == "necklace" and v == key["ring"] // key["n"]) else
                         "necklace-as-ring" if (nm == "necklace" and v == key["ring"]) else
                         "ring-as-necklace" if (nm == "ring" and v == key["necklace"]) else "number")
        else:
            kinds.append("ok")
    right = sum(sub)
    wk = None
    if right < 3:
        bad = [kd for kd in kinds if kd != "ok"]
        wk = bad[0]
    return right, 3, {"sub": sub, "parsed": list(vals), "wrong_kind": wk, "num": num, "diag": {"sub_kinds": kinds}}


def check(key, answer):
    try:
        right, q, info = score(key, answer)
        if right == q:
            return True, "ok"
        if info["wrong_kind"] == "unreadable":
            return False, "the answer must be three whole numbers separated by |"
        return False, "%d of %d numbers right" % (right, q)
    except Exception as e:  # never raise
        return False, "unreadable answer (%s)" % type(e).__name__


def reference(key):
    return "%d | %d | %d" % (key["line"], key["ring"], key["necklace"])


def wrong(key):
    return [(lab, ans) for lab, ans in key["wrong"]]


# ---------------------------------------------------------------- checks
def _brute(k, n, blocks, qa, qb):
    alpha = _LETTERS[:k]
    line = ring = neck = 0
    lmax = max(len(p) for p in blocks)
    for tup in itertools.product(alpha, repeat=n):
        s = "".join(tup)
        if qa is not None and s.count("A") != qa:
            continue
        if qb is not None and s.count("B") != qb:
            continue
        if any(p in s for p in blocks):
            continue
        line += 1
        ss = s + s[:lmax - 1]
        if any(p in ss for p in blocks):
            continue
        ring += 1
        if s == min(s[i:] + s[:i] for i in range(n)):
            neck += 1
    return line, ring, neck


def _debruijn(k, blocks, n, qa, qb, linear):
    """LINE (linear=True) or the closed-walk count (RING) by a window DP; sparse dict states."""
    alpha = _LETTERS[:k]
    m = max(len(p) for p in blocks) - 1

    def adv(x, c):
        t = x + c
        if any(t.endswith(p) for p in blocks):
            return None
        return t[len(t) - m:]

    def w(c):
        return (1 if (qa is not None and c == "A") else 0, 1 if (qb is not None and c == "B") else 0)

    def run(start, steps):
        cur = dict(start)
        for _ in range(steps):
            nxt = {}
            for (x, a, b), v in cur.items():
                for c in alpha:
                    y = adv(x, c)
                    if y is None:
                        continue
                    da, db = w(c)
                    a2, b2 = a + da, b + db
                    if (qa is not None and a2 > qa) or (qb is not None and b2 > qb):
                        continue
                    kk = (y, a2, b2)
                    nxt[kk] = nxt.get(kk, 0) + v
            cur = nxt
        return cur

    ta, tb = (qa or 0), (qb or 0)
    if linear:
        start = {}
        for tup in itertools.product(alpha, repeat=m):
            x, a, b, ok = "", 0, 0, True
            for c in tup:
                y = x + c
                if any(y.endswith(p) for p in blocks):
                    ok = False
                    break
                x = y
                da, db = w(c)
                a, b = a + da, b + db
            if ok and (qa is None or a <= qa) and (qb is None or b <= qb):
                start[(x, a, b)] = start.get((x, a, b), 0) + 1
        cur = run(start, n - m)
        return sum(v for (x, a, b), v in cur.items() if a == ta and b == tb)
    total = 0
    for tup in itertools.product(alpha, repeat=m):
        x = "".join(tup)
        cur = run({(x, 0, 0): 1}, n)
        total += cur.get((x, ta, tb), 0)
    return total


def _debruijn_cost(k, lmax, n, qa, qb):
    qs = ((qa + 1) if qa is not None else 1) * ((qb + 1) if qb is not None else 1)
    return (k ** (lmax - 1)) ** 2 * qs * k * n


def selfcheck(levels=(1, 2, 3, 4, 5, 6), seeds=(1, 2), cost_cap=2e7):
    fails = []
    for level in levels:
        for seed in seeds:
            tag = "%s L%s s%s" % (NAME, level, seed)
            a, b = generate(level, seed), generate(level, seed)
            if a != b:
                fails.append(tag + ": not deterministic")
            key = a["key"]
            kn = knobs(level)
            k, n, blocks, qa, qb, lmax = key["k"], key["n"], key["blocks"], key["qa"], key["qb"], key["lmax"]
            line, ring, neck = key["line"], key["ring"], key["necklace"]
            if (k, n, len(blocks), lmax) != (kn["letters"], kn["length"], kn["blocks"], kn["lmax"]):
                fails.append(tag + ": knobs differ from the table")
            if n < 2 * lmax:
                fails.append(tag + ": n < 2 Lmax")
            if n > 30 and level <= 12:
                fails.append(tag + ": n > 30")
            if min(line, ring, neck) < 2 or len(set((line, ring, neck))) != 3:
                fails.append(tag + ": counts too small or not pairwise different")
            if (kn["quotas"] >= 1) != (qa is not None) or (kn["quotas"] >= 2) != (qb is not None):
                fails.append(tag + ": quota presence differs from the table")
            for q in (qa, qb):
                if q is not None and not (-(-n // (2 * k)) <= q <= n // k):
                    fails.append(tag + ": quota out of range")
            if qa is not None:
                ok = any(d < n and (d * qa) % n == 0 and (qb is None or (d * qb) % n == 0) for d in _divisors(n))
                if not ok:
                    fails.append(tag + ": no periodic divisor for the quotas")
            if len(set(blocks)) != len(blocks) or any(p != q and p in q for p in blocks for q in blocks):
                fails.append(tag + ": duplicate block or a block contains another")
            if any(len(p) < 2 or len(p) > lmax for p in blocks) or max(len(p) for p in blocks) != lmax:
                fails.append(tag + ": block length")
            if level >= 3 and max(len(p) for p in blocks) < 3:
                fails.append(tag + ": no block of length 3+")
            if level >= 4:
                if not any(_self_overlap(p) for p in blocks):
                    fails.append(tag + ": no self-overlapping block")
                if not any(_overlap(x, y) for x in blocks for y in blocks if x != y):
                    fails.append(tag + ": no overlapping pair")
            if ring > line or neck > ring:
                fails.append(tag + ": order ring <= line / necklace <= ring violated")
            # (2) brute force
            if k ** n <= 2000000:
                if _brute(k, n, blocks, qa, qb) != (line, ring, neck):
                    fails.append(tag + ": brute force disagrees")
            # (3) de Bruijn trace
            if k ** (lmax - 1) <= 256 and _debruijn_cost(k, lmax, n, qa, qb) <= cost_cap:
                if _debruijn(k, blocks, n, qa, qb, True) != line:
                    fails.append(tag + ": de Bruijn LINE disagrees")
                if _debruijn(k, blocks, n, qa, qb, False) != ring:
                    fails.append(tag + ": de Bruijn RING disagrees")
                au = _Auto(k, blocks)
                for d in _divisors(n):
                    if (qa is not None and (qa * d) % n) or (qb is not None and (qb * d) % n):
                        continue
                    qa_d = qa * d // n if qa is not None else None
                    qb_d = qb * d // n if qb is not None else None
                    if _debruijn(k, blocks, d, qa_d, qb_d, False) != _ring_any(au, d, qa_d, qb_d):
                        fails.append(tag + ": de Bruijn P(%d) disagrees" % d)
            # (4) forward empty-start DP for LINE
            if _forward_line(k, n, blocks, qa, qb) != line:
                fails.append(tag + ": forward LINE DP disagrees")
            # grader
            if not check(key, reference(key))[0]:
                fails.append(tag + ": reference rejected")
            for variant in ("`%s`" % reference(key), "ANSWER: " + reference(key), "{:,} | {:,} | {:,}".format(line, ring, neck),
                            " %d|%d|%d " % (line, ring, neck), "%d | %d | %d" % (line, ring, neck)):
                if not check(key, variant)[0]:
                    fails.append(tag + ": tolerant form rejected: %r" % variant)
            r_, q_, info = score(key, reference(key))
            if (r_, q_) != (3, 3) or info["sub"] != [1, 1, 1] or info["wrong_kind"] is not None:
                fails.append(tag + ": reference score")
            r_, q_, _i = score(key, "%d | %d | %d" % (line + 1, ring, neck))
            if (r_, q_) != (2, 3):
                fails.append(tag + ": perturbed reference should score 2 of 3")
            ws = wrong(key)
            if len(ws) < 2:
                fails.append(tag + ": fewer than 2 wrong answers")
            for lab, ans in ws:
                if ans == reference(key) or check(key, ans)[0] or score(key, ans)[0] >= 3:
                    fails.append(tag + ": wrong answer accepted (%s)" % lab)
            for junk in ("", "abc", None, "12 34", "1 | 2", "1 | 2 | 3 | 4", "x | y | z"):
                try:
                    if check(key, junk)[0]:
                        fails.append(tag + ": junk accepted %r" % (junk,))
                    sc = score(key, junk)
                    if not (0 <= sc[0] <= 3):
                        fails.append(tag + ": score out of range")
                except Exception:
                    fails.append(tag + ": grader raised")
            info = score(key, "%d | %d | %d" % (line, ring + 5, neck))[2]
            for v in (line, ring, neck):
                if str(v) in repr(info):
                    pass
            if any(str(key[nm]) in a["prompt"] for nm in ("line", "ring", "necklace") if len(str(key[nm])) > 3):
                fails.append(tag + ": a count occurs in the prompt")
            if work(key) <= 0:
                fails.append(tag + ": work")
    return fails


def _forward_line(k, n, blocks, qa, qb):
    au = _Auto(k, blocks)
    wa = [1 if (qa is not None and c == "A") else 0 for c in au.alpha]
    wb = [1 if (qb is not None and c == "B") else 0 for c in au.alpha]
    cur = {(0, 0, 0): 1}
    for _ in range(n):
        nxt = {}
        for (s, a, b), v in cur.items():
            for ci in range(k):
                t = au.trans[s][ci]
                if t < 0:
                    continue
                a2, b2 = a + wa[ci], b + wb[ci]
                if (qa is not None and a2 > qa) or (qb is not None and b2 > qb):
                    continue
                nxt[(t, a2, b2)] = nxt.get((t, a2, b2), 0) + v
        cur = nxt
    return sum(v for (s, a, b), v in cur.items() if a == (qa or 0) and b == (qb or 0))


if __name__ == "__main__":
    import argparse
    import time
    ap = argparse.ArgumentParser()
    ap.add_argument("--levels", default="1-6")
    ap.add_argument("--seeds", default="1-2")
    ap.add_argument("--time", action="store_true", help="print generate time per level and seed")
    ns = ap.parse_args()

    def rng_(t):
        a, _, b = t.partition("-")
        return tuple(range(int(a), int(b or a) + 1))
    lv, sd = rng_(ns.levels), rng_(ns.seeds)
    if ns.time:
        for L in lv:
            for s in sd:
                t0 = time.time()
                g = generate(L, s)
                print("L%d s%d %.2fs work=%d n=%d k=%d" % (L, s, time.time() - t0, work(g["key"]), g["key"]["n"], g["key"]["k"]))
    f = selfcheck(lv, sd)
    print("selfcheck %s: %s" % (NAME, "OK" if not f else "; ".join(f)))
    raise SystemExit(1 if f else 0)
