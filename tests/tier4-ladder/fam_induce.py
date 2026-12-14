"""INDUCE: find a hidden list-transforming rule from examples (rule induction by hypothesis search).

A hidden rule is a pipeline of exactly d operations taken from a list of offered list operations (one pool of 20;
two pools of 20 from level 12; each with an exact meaning stated in the prompt). Six example pairs (input -> output)
are shown; the answer is the rule's output for two new inputs A and B, as `ANSWER: [[...], [...]]`.

FIRST REGIME, levels 1-11 (d = pipeline length, offered operations), all from the first pool of 20 operations:
(1,20) (2,20) (3,12) (3,20) (4,12) (4,20) (5,12) (5,20), then (6,12) (6,20) (7,12) for levels 9-11. MEASURED generate()
times (seeds 1-3, Python 3.13): levels 1-7 under 0.2 s, level 8 under 1 s, level 9 under 1 s, level 10 about 6 s, level 11
about 3 s. These operations compose into effects that are easy to peel apart (INC/DEC/DBL/NEG are one affine map; sorting,
running sums and filters leave obvious fingerprints), and the weakest model passed every level up to 11.
SECOND REGIME, levels 12 and up ("pool": 2 in knobs): a second pool of 20 operations (position-dependent, conditional,
neighbour-based and data-dependent selection: ABS ... MOD5, see _OPS2) is added. The offered table has b operations chosen
by the seed, a quarter from the first pool and three quarters from the second (12 = 3 + 9, 16 = 4 + 12, 20 = 5 + 15),
listed in first-pool order, then second-pool order. Fixed formula: 12 (2,12), 13 (2,20), then from level 14 d rises by
one after each (d,12) (d,16) (d,20) triple: 14 (3,12) 15 (3,16) 16 (3,20) 17 (4,12) ... 22 (5,20) 23 (6,12) 24 (6,16)
25 (6,20) 26 (7,12) 27 (7,16) 28 (7,20) 29 (8,12) 30 (8,16) ... Difficulty comes only from size (d and b); the task
form, the guarantees and the input sizes are the same as in the first regime. MEASURED generate() (seeds 1-3, Python
3.13, one process, 4-CPU machine): levels 12-24 under 0.6 s; 25 (6,20) under 4 s; 26 (7,12) under 2 s; 27 (7,16) up to
12 s and 274 MB; 28 (7,20) up to 17 s and 370 MB; 29 (8,12) up to 20 s and 750 MB. Level 30 (8,16) does NOT meet the
30 s / 1.5 GB target (48-76 s, up to 2.3 GB), so the usable table ends at level 29.
Inputs: lists of length 5 to 8 with values -9 to 12. Every value the hidden rule produces (on the examples, A and B) stays
within -999..999. With fewer than all operations offered, they are chosen by the seed (they always include those of the
hidden rule). No operation of either pool makes a list longer (selfcheck asserts it on a battery of lists).

Guarantees (asserted by an exhaustive search with de-duplication of states, and stated in the prompt):
- no pipeline of fewer than d offered operations (the empty pipeline included) fits all six examples;
- every pipeline of at most d offered operations that fits all six examples gives the same outputs for A and for B.
First regime search (_search): breadth-first over states = (current lists for the six examples and for K candidate test
inputs); two pipelines that reach the same state are merged. A and B are then chosen among the candidates on which every
fitting state agrees. Degenerate instances are rejected: a step of the hidden rule that changes nothing on every
example; two or more example outputs empty or constant; A or B output empty; A and B outputs equal.

In the head: hypothesise pipelines over up to 20 operations (20^5 = 3.2 million sequences at level 8), test each against six
examples exactly (sorting, filtering, running sums, mod 3 of negatives ...), and apply the surviving rule to A and B.
Second regime search (_search2, levels >= 12; same guarantees, still exhaustive over every pipeline of length 0..d):
the states hold the six example lists only. Layers 0..d-2 are stored with de-duplication (a state already seen at an
earlier depth is dropped: any pipeline through it has a shorter twin with the same effect on every example, so it can only
fit if a shorter pipeline fits, which rejects the instance anyway). The last two steps are not stored: for each stored
state and each operation the first example's list is computed first, and the rest only if some operation takes that list
to the first target (memoised per list). A state in which some example's list is already shorter than its target is
dropped, which is sound ONLY because no operation makes a list longer. Fitting pipelines are then traced backwards through
the stored layers (re-expanding each layer), and the K candidate test inputs are replayed forwards along exactly the
fitting pipelines (de-duplicated per state), which gives the set of (candidate outputs) over ALL fitting pipelines. K is
12 here (candidates whose hidden output leaves -999..999 are not used). `states` in meta counts the distinct stored
states (depth <= d-2); `last_children` counts the (state, operation) children examined at depth d-1.
In the second regime, single-edit near misses that fit 4 or 5 examples are often missing (the new operations disagree
on most inputs), so the near-miss wrong answer falls back to the single-edit pipeline that fits the most examples among
those that fit fewer than 4 (label "single-edit pipeline ... fits k of 6") when no 4-or-5 near miss gives a different
answer.

Wrong answers: the rule with its last step dropped; A and B outputs swapped; a near-miss pipeline that fits 4 or 5 of the
six examples (second regime: with the fallback above).
Two-way key: the de-duplicating search against plain itertools.product enumeration of every pipeline of length 0..d
(whenever that is at most about 300,000 pipelines), the latter run by a second, independently written operation table
(_alt_op, its own implementation of all 40 operations) on the lists parsed back out of the RENDERED prompt; for larger
levels of the second regime the first regime's full-state search (_search) is run on the parsed examples, A and B as an
independent search where it is affordable; for every d the hidden rule itself is re-run through _alt_op on the parsed
prompt. selfcheck also compares every operation with its _alt_op twin and asserts that none makes a list longer.
"""
import itertools
import re

from rng import R, EPOCH

NAME = "induce"
TITLE = "Find the hidden list rule"
SKILL = "rule induction by hypothesis search"
ANSWER_KIND = "line"

_TABLE = {1: (1, 20), 2: (2, 20), 3: (3, 12), 4: (3, 20), 5: (4, 12), 6: (4, 20), 7: (5, 12), 8: (5, 20)}
N_EXAMPLES = 6
N_CANDIDATES = 4          # candidate test inputs carried through the search; A and B are picked among them
LEN_MIN, LEN_MAX = 5, 8
VAL_MIN, VAL_MAX = -9, 12
CAP = 999                 # every value the hidden rule produces stays within -CAP..CAP
POOL2_FROM = 12           # family levels from here on use the second regime
N_CANDIDATES2 = 12        # second regime: candidate test inputs replayed along the fitting pipelines
MAX_ATTEMPTS2 = 3000


def knobs(level):
    level = max(1, int(level))
    if level >= POOL2_FROM:
        if level < 14:
            d, n_ops = 2, (12 if level == 12 else 20)
        else:
            d, n_ops = 3 + (level - 14) // 3, (12, 16, 20)[(level - 14) % 3]
        return {"depth": d, "offered": n_ops, "examples": N_EXAMPLES, "pool": 2}
    if level in _TABLE:
        d, n_ops = _TABLE[level]
    else:
        d, n_ops = 6 + (level - 9) // 2, (12 if (level - 9) % 2 == 0 else 20)
    return {"depth": d, "offered": n_ops, "examples": N_EXAMPLES}


# ---- the operations (lists are tuples of ints). The order of this list is the order in the prompt.
def _sums(t):
    out, s = [], 0
    for x in t:
        s += x
        out.append(s)
    return tuple(out)


def _swap(t):
    return (t[1], t[0]) + t[2:] if len(t) >= 2 else t


_OPS = [
    ("REV", lambda t: t[::-1], "reverse the order of the list."),
    ("SORT", lambda t: tuple(sorted(t)), "sort the list in increasing order (smallest first; equal values are all kept)."),
    ("SORTD", lambda t: tuple(sorted(t, reverse=True)), "sort the list in decreasing order (largest first; equal values are all kept)."),
    ("INC", lambda t: tuple([x + 1 for x in t]), "add 1 to every element."),
    ("DEC", lambda t: tuple([x - 1 for x in t]), "subtract 1 from every element."),
    ("DBL", lambda t: tuple([x * 2 for x in t]), "multiply every element by 2."),
    ("NEG", lambda t: tuple([-x for x in t]), "replace every element x by -x."),
    ("SQR", lambda t: tuple([x * x for x in t]), "replace every element x by x*x."),
    ("EVENS", lambda t: tuple([x for x in t if x % 2 == 0]),
     "keep only the elements whose VALUE is even (0 and -4 are even), in their order; remove the rest."),
    ("ODDS", lambda t: tuple([x for x in t if x % 2 != 0]),
     "keep only the elements whose VALUE is odd (-3 is odd), in their order; remove the rest."),
    ("POS", lambda t: tuple([x for x in t if x > 0]),
     "keep only the elements greater than 0, in their order (0 and negatives are removed)."),
    ("TAIL", lambda t: t[1:], "remove the first element (an empty list stays empty)."),
    ("INIT", lambda t: t[:-1], "remove the last element (an empty list stays empty)."),
    ("SUMS", _sums, "running sums: element i becomes the sum of elements 1..i, so [a, b, c] becomes [a, a+b, a+b+c] "
                    "(same length)."),
    ("DIFFS", lambda t: tuple([b - a for a, b in zip(t, t[1:])]),
     "differences of neighbours: [a, b, c, d] becomes [b-a, c-b, d-c] (one element shorter; a list with 0 or 1 "
     "elements becomes [])."),
    ("UNIQ", lambda t: tuple(dict.fromkeys(t)),
     "remove every element that is equal to an element earlier in the list (keep first occurrences, in order)."),
    ("SWAP", _swap, "exchange the first and the second element (a list with fewer than 2 elements is unchanged)."),
    ("ROT", lambda t: t[1:] + t[:1], "move the first element to the end: [a, b, c] becomes [b, c, a] (an empty list "
                                     "stays empty)."),
    ("MOD3", lambda t: tuple([x % 3 for x in t]),
     "replace every element x by the remainder of x divided by 3, always 0, 1 or 2, also for negatives "
     "(-1 becomes 2, -3 becomes 0, -5 becomes 1)."),
    ("FIRST3", lambda t: t[:3], "keep only the first three elements (a shorter list is unchanged)."),
]
ALL_OPS = [o[0] for o in _OPS]


# ---- the second pool (levels >= POOL2_FROM). The order of this list is the order in the prompt (after the first pool).
def _running(t, pick):
    out = []
    for x in t:
        out.append(x if not out else pick(out[-1], x))
    return tuple(out)


def _dropmax(t):
    if not t:
        return t
    i = t.index(max(t))
    return t[:i] + t[i + 1:]


_OPS2 = [
    ("ABS", lambda t: tuple([abs(x) for x in t]), "replace every element x by its absolute value (-3 becomes 3)."),
    ("HALVE", lambda t: tuple([x // 2 if x % 2 == 0 else x for x in t]),
     "replace every even element x by x/2; odd elements stay as they are (-6 becomes -3, 0 stays 0, 5 stays 5)."),
    ("NEGALT", lambda t: tuple([-x if i % 2 == 1 else x for i, x in enumerate(t)]),
     "replace the elements at even positions (the 2nd, 4th, ...) by their negatives; positions count from 1, so "
     "[1, 2, 3, 4] becomes [1, -2, 3, -4]."),
    ("ADDIDX", lambda t: tuple([x + i + 1 for i, x in enumerate(t)]),
     "add its position to every element: the 1st gets +1, the 2nd +2, and so on, so [5, 5, 5] becomes [6, 7, 8]."),
    ("CLIP4", lambda t: tuple([4 if x > 4 else (-4 if x < -4 else x) for x in t]),
     "replace every element greater than 4 by 4 and every element less than -4 by -4 (the others stay as they are)."),
    ("PAIRS", lambda t: tuple([a + b for a, b in zip(t, t[1:])]),
     "sums of neighbours: [a, b, c, d] becomes [a+b, b+c, c+d] (one element shorter; a list with 0 or 1 elements "
     "becomes [])."),
    ("FOLD", lambda t: tuple([a + b for a, b in zip(t, t[::-1])]),
     "add to every element its mirror element: in a list of n elements, element i becomes (element i) + "
     "(element n+1-i), so [1, 2, 3, 4] becomes [5, 5, 5, 5], [1, 2, 3] becomes [4, 4, 4] and [1, 2, 6] becomes "
     "[7, 4, 7] (same length)."),
    ("MAXS", lambda t: _running(t, max),
     "running maximum: element i becomes the largest of elements 1..i, so [2, 5, 3, 7] becomes [2, 5, 5, 7] (same "
     "length)."),
    ("MINS", lambda t: _running(t, min),
     "running minimum: element i becomes the smallest of elements 1..i, so [4, 6, 1, 3] becomes [4, 4, 1, 1] (same "
     "length)."),
    ("RANK", lambda t: tuple([sum(1 for y in t if y < x) for x in t]),
     "replace every element by the number of elements of the list that are smaller than it: [5, 2, 5, 9] becomes "
     "[1, 0, 1, 3]."),
    ("COUNT", lambda t: tuple([t.count(x) for x in t]),
     "replace every element by the number of times its value occurs in the list: [5, 2, 5, 9] becomes [2, 1, 2, 1]."),
    ("SUBFIRST", lambda t: tuple([x - t[0] for x in t]),
     "subtract the first element from every element: [a, b, c] becomes [0, b-a, c-a] (an empty list stays empty)."),
    ("ABOVE", lambda t: tuple([x for x in t[1:] if x > t[0]]),
     "keep only the elements greater than the first element, in their order (the first element itself is removed; "
     "an empty list stays empty)."),
    ("RISES", lambda t: t[:1] + tuple([b for a, b in zip(t, t[1:]) if b > a]),
     "keep the first element and every element that is greater than its left neighbour, the element just before it "
     "in the list as given (whether or not that neighbour is kept): [5, 1, 2] becomes [5, 2] and [3, 5, 4, 4, 7] "
     "becomes [3, 5, 7] (an empty list stays empty)."),
    ("ODDPOS", lambda t: t[::2],
     "keep only the elements at odd positions (the 1st, 3rd, 5th, ...), in their order; positions count from 1."),
    ("HALFSWAP", lambda t: t[len(t) // 2:] + t[:len(t) // 2],
     "move the first half to the end: the first floor(n/2) elements of a list of n elements go behind the others, "
     "order kept, so [a, b, c, d, e] becomes [c, d, e, a, b]."),
    ("SORTABS", lambda t: tuple(sorted(t, key=abs)),
     "sort by absolute value, smallest first; elements with the same absolute value keep their order, so "
     "[3, -1, -3, 1] becomes [-1, 1, 3, -3]."),
    ("DROPMAX", _dropmax,
     "remove the largest element (only its first occurrence if it occurs more than once; an empty list stays empty)."),
    ("LAST3", lambda t: t[-3:], "keep only the last three elements (a shorter list is unchanged)."),
    ("MOD5", lambda t: tuple([x % 5 for x in t]),
     "replace every element x by the remainder of x divided by 5, always 0 to 4, also for negatives "
     "(-1 becomes 4, -5 becomes 0, -7 becomes 3)."),
]
ALL_OPS2 = [o[0] for o in _OPS2]
_FN = dict((o[0], o[1]) for o in _OPS + _OPS2)
_DESC = dict((o[0], o[2]) for o in _OPS + _OPS2)


def _apply(pipe, t):
    for name in pipe:
        t = _FN[name](t)
    return t


def _fmt(t):
    return "[" + ", ".join(str(v) for v in t) + "]"


def _answer(a, b):
    return "[%s, %s]" % (_fmt(a), _fmt(b))


def _rand_list(r):
    return tuple(r.between(VAL_MIN, VAL_MAX) for _ in range(r.between(LEN_MIN, LEN_MAX)))


def _const(t):
    return len(t) == 0 or min(t) == max(t)


# ---- de-duplicating breadth-first search over states (one current list per input)
def _search(ops, inputs, target, d):
    """inputs: tuple of lists (the examples first); target: the example outputs.
    Returns (shorter, fits, stats): shorter = length of a fitting pipeline shorter than d, or None; fits = the distinct
    states of pipelines of length <= d that fit the examples (only when shorter is None)."""
    fns = [_FN[n] for n in ops]
    ne = len(target)
    t0 = target[0]
    start = tuple(inputs)
    if start[:ne] == target:
        return 0, [], {"states": 1}
    seen = {start}
    frontier = [start]
    for depth in range(1, d):
        nxt = []
        for st in frontier:
            for f in fns:
                s2 = tuple(map(f, st))
                if s2 in seen:
                    continue
                seen.add(s2)
                nxt.append(s2)
                if s2[0] == t0 and s2[:ne] == target:
                    return depth, [], {"states": len(seen)}
        frontier = nxt
    fits, got = [], set()
    for st in frontier:
        e0 = st[0]
        for f in fns:
            if f(e0) == t0:
                s2 = tuple(map(f, st))
                if s2[:ne] == target and s2 not in got:
                    got.add(s2)
                    fits.append(s2)
    return None, fits, {"states": len(seen)}


def _search2(ops, examples, target, cands, d):
    """Second regime (d >= 2). Exhaustive over every pipeline of length 0..d of `ops` (see the module docstring).
    Returns (shorter, outs, stats): shorter = length of a fitting pipeline shorter than d, or None; outs = the distinct
    tuples (outputs on every candidate) over all fitting pipelines of length d (only when shorter is None)."""
    if d < 2:
        raise ValueError("_search2 needs d >= 2")
    fns = [_FN[n] for n in ops]
    nf = len(fns)
    ne = len(target)
    tlen = [len(t) for t in target]
    t0, l0 = target[0], tlen[0]
    start = tuple(examples)
    if start == target:
        return 0, [], {"states": 1, "last_children": 0}
    # stored layers 0..d-2, de-duplicated over all depths; a state with a list shorter than its target is dropped
    # (sound only because no operation lengthens a list)
    seen = set([start])
    layers = [[start]]
    for depth in range(1, d - 1):
        nxt = []
        for s in layers[-1]:
            s0 = s[0]
            for f in fns:
                c0 = f(s0)
                if len(c0) < l0:
                    continue
                c = (c0,) + tuple([f(x) for x in s[1:]])
                if c in seen:
                    continue
                if any(len(c[i]) < tlen[i] for i in range(1, ne)):
                    continue
                seen.add(c)
                nxt.append(c)
                if c == target:
                    return depth, [], {"states": len(seen), "last_children": 0}
        layers.append(nxt)
    # the last two steps, not stored: s (depth d-2) -> c = f1(s) (depth d-1) -> f2(c) (depth d)
    memo = {}
    tails = {}            # index in the last stored layer -> [(j1, j2), ...] with f2(f1(s)) == target
    children = 0
    last = layers[-1]
    for si, s in enumerate(last):
        s0 = s[0]
        for j1 in range(nf):
            f1 = fns[j1]
            c0 = f1(s0)
            if len(c0) < l0:
                continue
            children += 1
            hit = memo.get(c0)
            if hit is None:
                hit = tuple([j for j in range(nf) if fns[j](c0) == t0])
                memo[c0] = hit
            eq = c0 == t0
            if not hit and not eq:
                continue
            c = (c0,) + tuple([f1(x) for x in s[1:]])
            if eq and c == target:  # a fitting pipeline of d-1 steps: the instance is rejected
                return d - 1, [], {"states": len(seen), "last_children": children}
            for j2 in hit:
                f2 = fns[j2]
                if all(f2(c[i]) == target[i] for i in range(1, ne)):
                    tails.setdefault(si, []).append((j1, j2))
    stats = {"states": len(seen), "last_children": children}
    # backwards: which stored states lie on a fitting pipeline, and by which edges
    useful = dict((si, None) for si in sorted(tails))
    edges = [None] * (len(layers) - 1)  # edges[k] = [(index in layer k, op index, index in layer k+1)]
    for k in range(len(layers) - 2, -1, -1):
        dest = dict((layers[k + 1][i], i) for i in useful)
        dest0 = set(st[0] for st in dest)
        ek, uk = [], {}
        for si, s in enumerate(layers[k]):
            s0 = s[0]
            for j in range(nf):
                f = fns[j]
                c0 = f(s0)
                if c0 not in dest0:
                    continue
                di = dest.get((c0,) + tuple([f(x) for x in s[1:]]))
                if di is not None:
                    ek.append((si, j, di))
                    uk[si] = None
        edges[k] = ek
        useful = uk
    # forwards: replay the candidates along exactly the fitting pipelines
    cur = {0: {tuple(cands): None}} if 0 in useful else {}
    npipes = {0: 1} if 0 in useful else {}
    for k in range(len(layers) - 1):
        nxt, nn = {}, {}
        for si, j, di in edges[k]:
            if si not in cur:
                continue
            f = fns[j]
            box = nxt.setdefault(di, {})
            for ct in cur[si]:
                box[tuple([f(x) for x in ct])] = None
            nn[di] = nn.get(di, 0) + npipes[si]
        cur, npipes = nxt, nn
    outs, count = {}, 0
    for si in sorted(tails):
        if si not in cur:
            continue
        for j1, j2 in tails[si]:
            count += npipes[si]
            f1, f2 = fns[j1], fns[j2]
            for ct in cur[si]:
                outs[tuple([f2(f1(x)) for x in ct])] = None
    stats["fitting_pipelines"] = count
    return None, list(outs), stats


def _local_shorter(ops, pipe, examples, target):
    """Cheap pre-filter: True if some window of 2 or 3 steps can be replaced by a shorter sequence and still fit."""
    d = len(pipe)
    for w in (2, 3):
        for i in range(0, d - w + 1):
            pre = [_apply(pipe[:i], x) for x in examples]
            post = pipe[i + w:]
            for k in range(0, w):
                for mid in itertools.product(ops, repeat=k):
                    if all(_apply(post, _apply(mid, x)) == y for x, y in zip(pre, target)):
                        return True
    return False


def _near_misses(ops, pipe, examples, target):
    """Pipelines one edit away from the hidden rule that fit 4 or 5 of the six examples: those of at most d steps first,
    then by the number of examples fitted."""
    d = len(pipe)
    cands = []
    for i in range(d):
        for o in ops:
            if o != pipe[i]:
                cands.append(pipe[:i] + (o,) + pipe[i + 1:])
        cands.append(pipe[:i] + pipe[i + 1:])
        if i + 1 < d and pipe[i] != pipe[i + 1]:
            cands.append(pipe[:i] + (pipe[i + 1], pipe[i]) + pipe[i + 2:])
    for i in range(d + 1):
        for o in ops:
            cands.append(pipe[:i] + (o,) + pipe[i:])
    scored, seen = [], set()
    for c in cands:
        if c in seen:
            continue
        seen.add(c)
        n = sum(1 for x, y in zip(examples, target) if _apply(c, x) == y)
        if 4 <= n < len(examples):
            scored.append((len(c) > d, -n, len(scored), c))
    scored.sort()
    return [c for _l, _n, _i, c in scored]


def _near_misses2(ops, pipe, examples, target):
    """Second regime: [(pipeline, examples fitted)] for every single edit of the hidden rule that does not fit all six
    examples: those fitting 4 or 5 first (as in _near_misses), then the rest by the number fitted (the fallback)."""
    d = len(pipe)
    cands = []
    for i in range(d):
        for o in ops:
            if o != pipe[i]:
                cands.append(pipe[:i] + (o,) + pipe[i + 1:])
        cands.append(pipe[:i] + pipe[i + 1:])
        if i + 1 < d and pipe[i] != pipe[i + 1]:
            cands.append(pipe[:i] + (pipe[i + 1], pipe[i]) + pipe[i + 2:])
    for i in range(d + 1):
        for o in ops:
            cands.append(pipe[:i] + (o,) + pipe[i:])
    scored, seen = [], set()
    for c in cands:
        if c in seen:
            continue
        seen.add(c)
        n = sum(1 for x, y in zip(examples, target) if _apply(c, x) == y)
        if 4 <= n < len(examples):
            scored.append((0, len(c) > d, -n, len(scored), c, n))
        elif n < 4:
            scored.append((1, -n, len(c) > d, len(scored), c, n))
    scored.sort()
    return [(c, n) for _f, _a, _b, _i, c, n in scored]


def _within_cap(pipe, lists):
    for t in lists:
        for name in pipe:
            t = _FN[name](t)
            if t and (max(t) > CAP or min(t) < -CAP):
                return False
    return True


def _instance(level, seed):
    kn = knobs(level)
    if kn.get("pool") == 2:
        return _instance2(level, seed)
    d, n_ops = kn["depth"], kn["offered"]
    root = R("tier4", EPOCH, NAME, level, seed)
    for attempt in range(3000):
        r = root.child("try", attempt)
        offered = ALL_OPS[:] if n_ops >= len(ALL_OPS) else sorted(r.sample(ALL_OPS, n_ops), key=ALL_OPS.index)
        pipe = tuple(r.choice(offered) for _ in range(d))
        examples = []
        while len(examples) < N_EXAMPLES:
            x = _rand_list(r)
            if x not in examples:
                examples.append(x)
        cands = []
        while len(cands) < N_CANDIDATES:
            x = _rand_list(r)
            if x not in examples and x not in cands:
                cands.append(x)
        target = tuple(_apply(pipe, x) for x in examples)
        if not _within_cap(pipe, examples + cands):
            continue
        # every step changes something on some example
        cur, idle = list(examples), False
        for name in pipe:
            nxt = [_FN[name](t) for t in cur]
            if nxt == cur:
                idle = True
                break
            cur = nxt
        if idle:
            continue
        if sum(1 for t in target if _const(t)) >= 2:
            continue
        if _local_shorter(offered, pipe, examples, target):
            continue
        near = _near_misses(offered, pipe, examples, target)
        if not near:
            continue
        shorter, fits, stats = _search(offered, tuple(examples + cands), target, d)
        if shorter is not None or not fits:
            continue
        hidden_state = tuple(_apply(pipe, x) for x in examples + cands)
        if hidden_state not in fits:
            raise RuntimeError("induce: the hidden rule is missing from the search result")
        ok = [j for j in range(N_CANDIDATES)
              if all(s[N_EXAMPLES + j] == hidden_state[N_EXAMPLES + j] for s in fits)
              and hidden_state[N_EXAMPLES + j]]
        for ja, jb in itertools.permutations(ok, 2):
            out_a, out_b = hidden_state[N_EXAMPLES + ja], hidden_state[N_EXAMPLES + jb]
            if out_a == out_b:
                continue
            a_in, b_in = cands[ja], cands[jb]
            truth = [list(out_a), list(out_b)]
            wrongs = []

            def add(label, alt):
                alt = [list(alt[0]), list(alt[1])]
                if alt != truth and all(alt != w[2] for w in wrongs):
                    wrongs.append([label, _answer(alt[0], alt[1]), alt])

            add("last step dropped", (_apply(pipe[:-1], a_in), _apply(pipe[:-1], b_in)))
            add("A and B swapped", (out_b, out_a))
            nm = None
            for c in near:
                alt = [list(_apply(c, a_in)), list(_apply(c, b_in))]
                if alt != truth:
                    nm = c
                    add("near-miss pipeline %s" % " ".join(c), alt)
                    break
            if nm is None or len(wrongs) < 2:
                continue
            return {"offered": offered, "pipe": list(pipe), "examples": [list(x) for x in examples],
                    "targets": [list(t) for t in target], "a": list(a_in), "b": list(b_in), "out": truth,
                    "wrong": [[w[0], w[1]] for w in wrongs], "near": list(nm),
                    "states": stats["states"], "fits": len(fits), "attempts": attempt + 1}
    raise RuntimeError("induce: no valid instance for level %s seed %s" % (level, seed))


def _instance2(level, seed):
    """The second regime: offered = a quarter from the first pool, three quarters from the second (see the docstring)."""
    kn = knobs(level)
    d, n_ops = kn["depth"], kn["offered"]
    n1 = n_ops // 4
    root = R("tier4", EPOCH, NAME, level, seed)
    for attempt in range(MAX_ATTEMPTS2):
        r = root.child("try", attempt)
        offered = (sorted(r.sample(ALL_OPS, n1), key=ALL_OPS.index) +
                   sorted(r.sample(ALL_OPS2, n_ops - n1), key=ALL_OPS2.index))
        pipe = tuple(r.choice(offered) for _ in range(d))
        examples = []
        while len(examples) < N_EXAMPLES:
            x = _rand_list(r)
            if x not in examples:
                examples.append(x)
        cands = []
        while len(cands) < N_CANDIDATES2:
            x = _rand_list(r)
            if x not in examples and x not in cands:
                cands.append(x)
        target = tuple(_apply(pipe, x) for x in examples)
        if not _within_cap(pipe, examples):
            continue
        # every step changes something on some example
        cur, idle = list(examples), False
        for name in pipe:
            nxt = [_FN[name](t) for t in cur]
            if nxt == cur:
                idle = True
                break
            cur = nxt
        if idle:
            continue
        if sum(1 for t in target if _const(t)) >= 2:
            continue
        if _local_shorter(offered, pipe, examples, target):
            continue
        shorter, outs, stats = _search2(offered, examples, target, cands, d)
        if shorter is not None:
            continue
        hidden = tuple(_apply(pipe, x) for x in cands)
        if hidden not in outs:
            raise RuntimeError("induce: the hidden rule is missing from the search result")
        ok = [j for j in range(N_CANDIDATES2)
              if all(o[j] == hidden[j] for o in outs) and hidden[j] and _within_cap(pipe, [cands[j]])]
        near = None
        for ja, jb in itertools.permutations(ok, 2):
            out_a, out_b = hidden[ja], hidden[jb]
            if out_a == out_b:
                continue
            a_in, b_in = cands[ja], cands[jb]
            truth = [list(out_a), list(out_b)]
            wrongs = []

            def add(label, alt):
                alt = [list(alt[0]), list(alt[1])]
                if alt != truth and all(alt != w[2] for w in wrongs):
                    wrongs.append([label, _answer(alt[0], alt[1]), alt])

            add("last step dropped", (_apply(pipe[:-1], a_in), _apply(pipe[:-1], b_in)))
            add("A and B swapped", (out_b, out_a))
            if near is None:
                near = _near_misses2(offered, pipe, examples, target)
            nm = None
            for c, n in near:
                alt = [list(_apply(c, a_in)), list(_apply(c, b_in))]
                if alt != truth:
                    nm = c
                    if n >= 4:
                        add("near-miss pipeline %s" % " ".join(c), alt)
                    else:
                        add("single-edit pipeline %s (fits %d of 6)" % (" ".join(c), n), alt)
                    break
            if nm is None or len(wrongs) < 2:
                continue
            return {"offered": offered, "pipe": list(pipe), "examples": [list(x) for x in examples],
                    "targets": [list(t) for t in target], "a": list(a_in), "b": list(b_in), "out": truth,
                    "wrong": [[w[0], w[1]] for w in wrongs], "near": list(nm),
                    "states": stats["states"], "fits": len(outs), "attempts": attempt + 1,
                    "last_children": stats["last_children"], "fitting_pipelines": stats["fitting_pipelines"]}
    raise RuntimeError("induce: no valid instance for level %s seed %s" % (level, seed))


def _prompt(inst, d):
    ops = inst["offered"]
    word = "operation" if d == 1 else "operations"
    lines = ["A hidden rule turns a list of integers into a list of integers. The rule is a pipeline of exactly %d %s "
             "taken from the table below: the first operation is applied to the input list, each further operation to "
             "the result of the one before, and the result of the last one is the output. The same operation may occur "
             "more than once in the pipeline. Lists are written like [3, -1, 0]; the empty list is written []." % (d, word),
             "",
             "Operations (%d; each takes a list and returns a list):" % len(ops)]
    for o in ops:
        lines.append("- %s: %s" % (o, _DESC[o]))
    lines += ["", "Examples (input -> output of the hidden rule):"]
    for i, (x, y) in enumerate(zip(inst["examples"], inst["targets"])):
        lines.append("%d. %s -> %s" % (i + 1, _fmt(x), _fmt(y)))
    lines += ["", "Test inputs:", "A. %s" % _fmt(inst["a"]), "B. %s" % _fmt(inst["b"]), "",
              "Guarantee: no pipeline of fewer than %d operations from the table (not even the empty pipeline, which "
              "leaves the list unchanged) fits all six examples, and every pipeline of at most %d operations from the "
              "table that fits all six examples gives the same output for A and the same output for B. So the answer "
              "is unique." % (d, d),
              "",
              "Find the hidden rule's output for A and for B. Give them as a list of two lists, the output for A first. "
              "Finish with one line in this form (the numbers here only show the format; no real output has nine "
              "elements), for example: `ANSWER: [[1, 2, 3, 4, 5, 6, 7, 8, 9], [10, 11]]`"]
    return "\n".join(lines) + "\n"


def generate(level, seed):
    kn = knobs(level)
    inst = _instance(level, seed)
    prompt = _prompt(inst, kn["depth"])
    key = {"out": inst["out"], "wrong": inst["wrong"], "pipe": inst["pipe"], "offered": inst["offered"]}
    meta = dict(kn, chars=len(prompt), states=inst["states"], fitting_states=inst["fits"], attempts=inst["attempts"])
    for k in ("last_children", "fitting_pipelines"):  # second regime only
        if k in inst:
            meta[k] = inst[k]
    return {"prompt": prompt, "key": key, "meta": meta}


# ---- grading
_TOK = re.compile(r"\s*(\[|\]|,|-?\d+)")


def _parse_lists(text):
    """'[[1, 2], [3]]' -> [[1, 2], [3]] (nested lists of ints only), or None."""
    pos, stack, top = 0, [], None
    expect_item = False
    while pos < len(text):
        m = _TOK.match(text, pos)
        if not m:
            if text[pos:].strip() == "":
                break
            return None
        tok = m.group(1)
        pos = m.end()
        if tok == "[":
            if top is not None or len(stack) > 3:
                return None
            new = []
            if stack:
                stack[-1].append(new)
            stack.append(new)
            expect_item = False
        elif tok == "]":
            if not stack or expect_item:
                return None
            done = stack.pop()
            if not stack:
                top = done
        elif tok == ",":
            if not stack or not stack[-1] or expect_item:
                return None
            expect_item = True
        else:
            if not stack:
                return None
            stack[-1].append(int(tok))
            expect_item = False
    if stack or top is None:
        return None
    return top


def _read_answer(answer):
    t = str(answer).strip()
    while len(t) >= 2 and t[0] == t[-1] and t[0] in "`'\"":
        t = t[1:-1].strip()
    t = t.rstrip(".").strip()
    m = re.match(r"(?is)^A\s*[:=]\s*(\[.*?\])\s*[,;]?\s*(?:and\s+)?B\s*[:=]\s*(\[.*\])$", t)
    if m:
        t = "[%s, %s]" % (m.group(1), m.group(2))
    if len(t) > 20000:
        return None
    got = _parse_lists(t)
    if got is not None and got and all(isinstance(x, list) for x in got):
        return got
    alt = _parse_lists("[" + t + "]")  # two lists given without the outer brackets
    return alt if alt is not None and len(alt) == 2 else got


def check(key, answer):
    try:
        got = _read_answer(answer)
        if got is None:
            return False, "the answer must be two lists of integers, like [[1, 2], [3]]"
        if len(got) != 2 or not all(isinstance(x, list) and all(isinstance(v, int) for v in x) for x in got):
            return False, "expected exactly two lists of integers (A's output, then B's)"
        ok_a, ok_b = got[0] == key["out"][0], got[1] == key["out"][1]
        if ok_a and ok_b:
            return True, "ok"
        if ok_a:
            return False, "the output for B is wrong"
        if ok_b:
            return False, "the output for A is wrong"
        return False, "both outputs are wrong"
    except Exception as e:  # never raise
        return False, "unreadable answer (%s)" % type(e).__name__


def reference(key):
    return _answer(key["out"][0], key["out"][1])


def wrong(key):
    return [(lab, ans) for lab, ans in key["wrong"]]


# ---- second way: an independently written operation table, run on the lists parsed back out of the prompt
def _alt_op(name, xs):
    xs = list(xs)
    if name == "REV":
        return list(reversed(xs))
    if name == "SORT":
        return sorted(xs)
    if name == "SORTD":
        return sorted(xs)[::-1]
    if name in ("INC", "DEC", "DBL", "NEG", "SQR", "MOD3"):
        f = {"INC": lambda v: v + 1, "DEC": lambda v: v - 1, "DBL": lambda v: v + v, "NEG": lambda v: 0 - v,
             "SQR": lambda v: v ** 2, "MOD3": lambda v: v - 3 * (v // 3)}[name]
        return [f(v) for v in xs]
    if name == "EVENS":
        return [v for v in xs if abs(v) % 2 == 0]
    if name == "ODDS":
        return [v for v in xs if abs(v) % 2 == 1]
    if name == "POS":
        return [v for v in xs if v >= 1]
    if name == "TAIL":
        return xs[1:] if xs else []
    if name == "INIT":
        return xs[:len(xs) - 1] if xs else []
    if name == "SUMS":
        return [sum(xs[:i + 1]) for i in range(len(xs))]
    if name == "DIFFS":
        return [xs[i + 1] - xs[i] for i in range(len(xs) - 1)]
    if name == "UNIQ":
        out = []
        for v in xs:
            if v not in out:
                out.append(v)
        return out
    if name == "SWAP":
        if len(xs) < 2:
            return xs
        xs[0], xs[1] = xs[1], xs[0]
        return xs
    if name == "ROT":
        return xs[1:] + xs[:1]
    if name == "FIRST3":
        return xs[:3]
    # the second pool
    n = len(xs)
    if name == "ABS":
        return [v if v >= 0 else -v for v in xs]
    if name == "HALVE":
        return [int(v / 2) if v - 2 * int(v / 2) == 0 else v for v in xs]
    if name == "NEGALT":
        return [xs[i] * (1 if (i + 1) % 2 == 1 else -1) for i in range(n)]
    if name == "ADDIDX":
        return [xs[i] + (i + 1) for i in range(n)]
    if name == "CLIP4":
        return [min(4, max(-4, v)) for v in xs]
    if name == "PAIRS":
        return [xs[i] + xs[i + 1] for i in range(n - 1)]
    if name == "FOLD":
        return [xs[i] + xs[n - 1 - i] for i in range(n)]
    if name in ("MAXS", "MINS"):
        pick = max if name == "MAXS" else min
        return [pick(xs[:i + 1]) for i in range(n)]
    if name == "RANK":
        return [len([w for w in xs if w < v]) for v in xs]
    if name == "COUNT":
        return [len([w for w in xs if w == v]) for v in xs]
    if name == "SUBFIRST":
        return [v - xs[0] for v in xs] if xs else []
    if name == "ABOVE":
        return [xs[i] for i in range(1, n) if xs[i] > xs[0]]
    if name == "RISES":
        return [xs[i] for i in range(n) if i == 0 or xs[i] > xs[i - 1]]
    if name == "ODDPOS":
        return [xs[i] for i in range(n) if (i + 1) % 2 == 1]
    if name == "HALFSWAP":
        h = n // 2
        return [xs[i] for i in range(h, n)] + [xs[i] for i in range(h)]
    if name == "SORTABS":
        keyed = sorted(range(n), key=lambda i: (_v_abs(xs[i]), i))
        return [xs[i] for i in keyed]
    if name == "DROPMAX":
        if not xs:
            return []
        top = xs[0]
        for v in xs:
            if v > top:
                top = v
        k = xs.index(top)
        return xs[:k] + xs[k + 1:]
    if name == "LAST3":
        return xs[max(0, n - 3):]
    if name == "MOD5":
        return [v - 5 * (v // 5) for v in xs]
    raise KeyError(name)


def _v_abs(v):
    return -v if v < 0 else v


def _parse_prompt(prompt):
    d = int(re.search(r"pipeline of exactly (\d+) operation", prompt).group(1))
    ops = re.findall(r"^- ([A-Z0-9]+): ", prompt, re.M)
    ex = [(_parse_lists(a), _parse_lists(b)) for a, b in re.findall(r"^\d+\. (\[.*?\]) -> (\[.*?\])$", prompt, re.M)]
    a = _parse_lists(re.search(r"^A\. (\[.*\])$", prompt, re.M).group(1))
    b = _parse_lists(re.search(r"^B\. (\[.*\])$", prompt, re.M).group(1))
    return d, ops, ex, a, b


def _alt_run(pipe, xs):
    for name in pipe:
        xs = _alt_op(name, xs)
    return xs


def _product_check(prompt):
    """Plain enumeration of every pipeline of length 0..d: (shortest fitting length, set of (A, B) outputs)."""
    d, ops, ex, a, b = _parse_prompt(prompt)
    shortest, outs = None, set()
    for k in range(0, d + 1):
        for pipe in itertools.product(ops, repeat=k):
            if all(_alt_run(pipe, x) == y for x, y in ex):
                if shortest is None:
                    shortest = k
                outs.add(_answer(_alt_run(pipe, a), _alt_run(pipe, b)))
    return shortest, outs


PRODUCT_LIMIT = 300000   # selfcheck: plain enumeration when the number of pipelines of length 0..d is at most this
SEARCH1_LIMIT = 260000   # selfcheck: else, for the second regime, _search as a cross-check when b^(d-1) is at most this


def _op_battery():
    """Lists for the operation checks: [], every one-element list from -12 to 12, and seeded lists of length 2 to 9."""
    out = [()] + [(v,) for v in range(-12, 13)]
    r = R("tier4", EPOCH, NAME, "op-battery")
    for _ in range(600):
        n = r.between(2, 9)
        lo = r.choice((-15, -4, 0))
        out.append(tuple(r.between(lo, lo + r.choice((3, 8, 30))) for _ in range(n)))
    return out


def _op_check():
    """Every operation of both pools: never makes a list longer (the second regime's search relies on it), and agrees
    with its independently written twin in _alt_op."""
    fails = []
    battery = _op_battery()
    for name in ALL_OPS + ALL_OPS2:
        for t in battery:
            got = _FN[name](t)
            if not isinstance(got, tuple) or len(got) > len(t):
                fails.append("%s op %s makes %s longer" % (NAME, name, _fmt(t)))
                break
            if list(got) != _alt_op(name, t):
                fails.append("%s op %s disagrees with its second implementation on %s" % (NAME, name, _fmt(t)))
                break
    if len(set(ALL_OPS + ALL_OPS2)) != 40 or any(re.search(r"[^\x20-\x7e]", _DESC[o]) for o in _DESC):
        fails.append("%s: operation names not distinct or a description is not ASCII" % NAME)
    return fails


def selfcheck(levels=(1, 2, 3, 4), seeds=(1, 2)):
    fails = _op_check()
    for level in levels:
        for seed in seeds:
            tag = "%s L%s s%s" % (NAME, level, seed)
            try:
                a = generate(level, seed)
            except Exception as e:
                fails.append(tag + ": generate failed (%s: %s)" % (type(e).__name__, e))
                continue
            if generate(level, seed) != a:
                fails.append(tag + ": not deterministic")
            key, prompt = a["key"], a["prompt"]
            d, ops, ex, xa, xb = _parse_prompt(prompt)
            kn = knobs(level)
            if d != kn["depth"] or len(ops) != kn["offered"] or len(ex) != N_EXAMPLES:
                fails.append(tag + ": prompt does not match the level table")
            if not set(key["pipe"]) <= set(ops) or len(key["pipe"]) != d:
                fails.append(tag + ": hidden rule uses an operation that is not offered")
            if any(_alt_run(key["pipe"], x) != y for x, y in ex):
                fails.append(tag + ": hidden rule does not fit the examples as printed")
            if [_alt_run(key["pipe"], xa), _alt_run(key["pipe"], xb)] != key["out"]:
                fails.append(tag + ": hidden rule on A and B disagrees with the key")
            if kn.get("pool") == 2:
                n1 = len(ops) // 4
                if (ops[:n1] != [o for o in ALL_OPS if o in ops[:n1]] or
                        ops[n1:] != [o for o in ALL_OPS2 if o in ops[n1:]]):
                    fails.append(tag + ": offered table is not a quarter first pool, three quarters second, in order")
            elif not set(ops) <= set(ALL_OPS):
                fails.append(tag + ": a first-regime level offers a second-pool operation")
            if sum(len(ops) ** k for k in range(d + 1)) <= PRODUCT_LIMIT:
                # second way: itertools.product enumeration against the de-duplicating search
                shortest, outs = _product_check(prompt)
                if shortest != d:
                    fails.append(tag + ": enumeration finds a fitting pipeline of length %s, not %d" % (shortest, d))
                if outs != {reference(key)}:
                    fails.append(tag + ": enumeration finds %d different answers among fitting pipelines" % len(outs))
            elif kn.get("pool") == 2 and len(ops) ** (d - 1) <= SEARCH1_LIMIT:
                # second way for larger levels: the first regime's full-state search on the parsed prompt
                tgt = tuple(tuple(y) for _x, y in ex)
                shorter, fits, _st = _search(ops, tuple(tuple(x) for x, _y in ex) + (tuple(xa), tuple(xb)), tgt, d)
                outs = set(_answer(s[N_EXAMPLES], s[N_EXAMPLES + 1]) for s in fits)
                if shorter is not None:
                    fails.append(tag + ": full-state search finds a fitting pipeline of length %s, not %d" % (shorter, d))
                elif outs != {reference(key)}:
                    fails.append(tag + ": full-state search finds %d different answers among fitting pipelines"
                                 % len(outs))
            if not check(key, reference(key))[0]:
                fails.append(tag + ": reference rejected")
            for form in ("`%s`" % reference(key), reference(key).replace(" ", ""),
                         "A: %s, B: %s" % (_fmt(key["out"][0]), _fmt(key["out"][1])),
                         "%s, %s" % (_fmt(key["out"][0]), _fmt(key["out"][1]))):
                if not check(key, form)[0]:
                    fails.append(tag + ": harmless form rejected: %s" % form[:20])
            ws = wrong(key)
            if len(ws) < 2:
                fails.append(tag + ": fewer than 2 wrong answers")
            for lab, ans in ws:
                if check(key, ans)[0]:
                    fails.append(tag + ": wrong answer accepted (%s)" % lab)
            for junk in ("", "[[1,2]]", "[[1],[2],[3]]", "[[1,", "[[a]]", "[" * 5000, None, "[[1, 2], [3]] extra"):
                ok, detail = check(key, junk)
                if ok or reference(key) in detail:
                    fails.append(tag + ": junk answer handled badly")
            if reference(key) in prompt or reference(key).replace(" ", "") in prompt.replace(" ", ""):
                fails.append(tag + ": the answer occurs in the prompt")
            if any(line != line.rstrip() for line in prompt.split("\n")) or re.search(r"[^\x0a\x20-\x7e]", prompt):
                fails.append(tag + ": trailing space or non-ASCII in the prompt")
    return fails


if __name__ == "__main__":
    f = selfcheck()
    print("selfcheck %s: %s" % (NAME, "OK" if not f else "; ".join(f)))
    raise SystemExit(1 if f else 0)
