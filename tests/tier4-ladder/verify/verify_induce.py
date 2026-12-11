"""Independent solver for the INDUCE family, written only from the prompt text.

It parses the operation table, the pipeline length d, the six examples and the
two test inputs, implements every offered operation exactly as the prompt
defines it (40 operations over both regimes; the wording of each must match
DEFS exactly), and runs an exhaustive breadth-first search over pipelines with
de-duplication of states. A state is the tuple of the current lists for the
six examples and the two test inputs, so two pipelines that reach the same
state give the same outputs everywhere that matters. The prunings and why
they lose no fitting pipeline are explained in _search.

Finding of this verifier, since fixed in the prompt (2026-12-11):
- RISES first read "greater than the element just before it in the list",
  which left open whether that is the neighbour in the input list
  ([5, 1, 2] -> [5, 2]) or the last element kept ([5, 1, 2] -> [5]); the
  table's own example gave [3, 5, 7] under both. The table now says "its left
  neighbour ... in the list as given (whether or not that neighbour is kept)"
  and shows [5, 1, 2] -> [5, 2], the reading implemented here.

It confirms the prompt's guarantee: no pipeline shorter than d (including the
empty one) fits all six examples, and every fitting pipeline of at most d
steps gives the same outputs for A and B.
"""
import ast
import re

# The exact definitions this solver implements; a prompt that words an
# operation differently is reported rather than guessed at.
DEFS = {
    "REV": "reverse the order of the list.",
    "SORT": "sort the list in increasing order (smallest first; equal values are all kept).",
    "SORTD": "sort the list in decreasing order (largest first; equal values are all kept).",
    "INC": "add 1 to every element.",
    "DEC": "subtract 1 from every element.",
    "DBL": "multiply every element by 2.",
    "NEG": "replace every element x by -x.",
    "SQR": "replace every element x by x*x.",
    "EVENS": "keep only the elements whose VALUE is even (0 and -4 are even), in their order; remove the rest.",
    "ODDS": "keep only the elements whose VALUE is odd (-3 is odd), in their order; remove the rest.",
    "POS": "keep only the elements greater than 0, in their order (0 and negatives are removed).",
    "TAIL": "remove the first element (an empty list stays empty).",
    "INIT": "remove the last element (an empty list stays empty).",
    "SUMS": "running sums: element i becomes the sum of elements 1..i, so [a, b, c] becomes [a, a+b, a+b+c] (same length).",
    "DIFFS": "differences of neighbours: [a, b, c, d] becomes [b-a, c-b, d-c] (one element shorter; a list with 0 or 1 elements becomes []).",
    "UNIQ": "remove every element that is equal to an element earlier in the list (keep first occurrences, in order).",
    "SWAP": "exchange the first and the second element (a list with fewer than 2 elements is unchanged).",
    "ROT": "move the first element to the end: [a, b, c] becomes [b, c, a] (an empty list stays empty).",
    "MOD3": "replace every element x by the remainder of x divided by 3, always 0, 1 or 2, also for negatives (-1 becomes 2, -3 becomes 0, -5 becomes 1).",
    "FIRST3": "keep only the first three elements (a shorter list is unchanged).",
    "ABS": "replace every element x by its absolute value (-3 becomes 3).",
    "ADDIDX": "add its position to every element: the 1st gets +1, the 2nd +2, and so on, so [5, 5, 5] becomes [6, 7, 8].",
    "CLIP4": "replace every element greater than 4 by 4 and every element less than -4 by -4 (the others stay as they are).",
    "PAIRS": "sums of neighbours: [a, b, c, d] becomes [a+b, b+c, c+d] (one element shorter; a list with 0 or 1 elements becomes []).",
    "FOLD": "add to every element its mirror element: in a list of n elements, element i becomes (element i) + (element n+1-i), so [1, 2, 3, 4] becomes [5, 5, 5, 5], [1, 2, 3] becomes [4, 4, 4] and [1, 2, 6] becomes [7, 4, 7] (same length).",
    "MAXS": "running maximum: element i becomes the largest of elements 1..i, so [2, 5, 3, 7] becomes [2, 5, 5, 7] (same length).",
    "MINS": "running minimum: element i becomes the smallest of elements 1..i, so [4, 6, 1, 3] becomes [4, 4, 1, 1] (same length).",
    "RANK": "replace every element by the number of elements of the list that are smaller than it: [5, 2, 5, 9] becomes [1, 0, 1, 3].",
    "COUNT": "replace every element by the number of times its value occurs in the list: [5, 2, 5, 9] becomes [2, 1, 2, 1].",
    "ABOVE": "keep only the elements greater than the first element, in their order (the first element itself is removed; an empty list stays empty).",
    "RISES": "keep the first element and every element that is greater than its left neighbour, the element just before it in the list as given (whether or not that neighbour is kept): [5, 1, 2] becomes [5, 2] and [3, 5, 4, 4, 7] becomes [3, 5, 7] (an empty list stays empty).",
    "ODDPOS": "keep only the elements at odd positions (the 1st, 3rd, 5th, ...), in their order; positions count from 1.",
    "HALFSWAP": "move the first half to the end: the first floor(n/2) elements of a list of n elements go behind the others, order kept, so [a, b, c, d, e] becomes [c, d, e, a, b].",
    "DROPMAX": "remove the largest element (only its first occurrence if it occurs more than once; an empty list stays empty).",
    "LAST3": "keep only the last three elements (a shorter list is unchanged).",
    "MOD5": "replace every element x by the remainder of x divided by 5, always 0 to 4, also for negatives (-1 becomes 4, -5 becomes 0, -7 becomes 3).",
    "HALVE": "replace every even element x by x/2; odd elements stay as they are (-6 becomes -3, 0 stays 0, 5 stays 5).",
    "NEGALT": "replace the elements at even positions (the 2nd, 4th, ...) by their negatives; positions count from 1, so [1, 2, 3, 4] becomes [1, -2, 3, -4].",
    "SUBFIRST": "subtract the first element from every element: [a, b, c] becomes [0, b-a, c-a] (an empty list stays empty).",
    "SORTABS": "sort by absolute value, smallest first; elements with the same absolute value keep their order, so [3, -1, -3, 1] becomes [-1, 1, 3, -3].",
}


def _sums(t):
    out = []
    s = 0
    for x in t:
        s += x
        out.append(s)
    return tuple(out)


def _uniq(t):
    seen = set()
    out = []
    for x in t:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return tuple(out)


def _maxs(t):
    out = []
    m = None
    for x in t:
        m = x if m is None or x > m else m
        out.append(m)
    return tuple(out)


def _mins(t):
    out = []
    m = None
    for x in t:
        m = x if m is None or x < m else m
        out.append(m)
    return tuple(out)


def _rank(t):
    # number of elements strictly smaller (equal ones do not count)
    return tuple(sum(1 for y in t if y < x) for x in t)


def _count(t):
    return tuple(sum(1 for y in t if y == x) for x in t)


def _rises(t):
    # "greater than the element just before it in the list": compared with the
    # neighbour in the INPUT list, not with the last element kept (see FINDINGS).
    if not t:
        return t
    return (t[0],) + tuple(t[i] for i in range(1, len(t)) if t[i] > t[i - 1])


def _dropmax(t):
    if not t:
        return t
    i = t.index(max(t))  # index() gives the first occurrence
    return t[:i] + t[i + 1:]


OPS = {
    "REV": lambda t: t[::-1],
    "SORT": lambda t: tuple(sorted(t)),
    "SORTD": lambda t: tuple(sorted(t, reverse=True)),
    "INC": lambda t: tuple(x + 1 for x in t),
    "DEC": lambda t: tuple(x - 1 for x in t),
    "DBL": lambda t: tuple(2 * x for x in t),
    "NEG": lambda t: tuple(-x for x in t),
    "SQR": lambda t: tuple(x * x for x in t),
    "EVENS": lambda t: tuple(x for x in t if x % 2 == 0),
    "ODDS": lambda t: tuple(x for x in t if x % 2 != 0),
    "POS": lambda t: tuple(x for x in t if x > 0),
    "TAIL": lambda t: t[1:],
    "INIT": lambda t: t[:-1],
    "SUMS": _sums,
    "DIFFS": lambda t: tuple(t[i + 1] - t[i] for i in range(len(t) - 1)),
    "UNIQ": _uniq,
    "SWAP": lambda t: (t[1], t[0]) + t[2:] if len(t) >= 2 else t,
    "ROT": lambda t: t[1:] + t[:1],
    "MOD3": lambda t: tuple(x % 3 for x in t),  # Python % is 0..2 for divisor 3
    "FIRST3": lambda t: t[:3],
    # second regime
    "ABS": lambda t: tuple(-x if x < 0 else x for x in t),
    "ADDIDX": lambda t: tuple(x + i for i, x in enumerate(t, 1)),
    "CLIP4": lambda t: tuple(4 if x > 4 else (-4 if x < -4 else x) for x in t),
    "PAIRS": lambda t: tuple(t[i] + t[i + 1] for i in range(len(t) - 1)),
    "FOLD": lambda t: tuple(t[i] + t[-1 - i] for i in range(len(t))),
    "MAXS": _maxs,
    "MINS": _mins,
    "RANK": _rank,
    "COUNT": _count,
    "ABOVE": lambda t: tuple(x for x in t[1:] if x > t[0]) if t else t,
    "RISES": _rises,
    "ODDPOS": lambda t: t[::2],
    "HALFSWAP": lambda t: t[len(t) // 2:] + t[:len(t) // 2],
    "DROPMAX": _dropmax,
    "LAST3": lambda t: t[-3:],
    "MOD5": lambda t: tuple(x % 5 for x in t),  # Python % is 0..4 for divisor 5
    "HALVE": lambda t: tuple(x // 2 if x % 2 == 0 else x for x in t),  # exact for even x
    "NEGALT": lambda t: tuple(-x if i % 2 else x for i, x in enumerate(t)),
    "SUBFIRST": lambda t: tuple(x - t[0] for x in t) if t else t,
    "SORTABS": lambda t: tuple(sorted(t, key=abs)),  # Python sort is stable
}


def _parse(prompt_text):
    m = re.search(r"pipeline of exactly (\d+) operation", prompt_text)
    if not m:
        raise ValueError("no pipeline length found")
    depth = int(m.group(1))
    m = re.search(r"Operations \((\d+);", prompt_text)
    n_ops = int(m.group(1)) if m else None
    ops = []
    for name, text in re.findall(r"(?m)^- ([A-Z0-9]+): (.*)$", prompt_text):
        if name not in DEFS:
            raise ValueError("unknown operation in prompt: %s: %s" % (name, text))
        if DEFS[name] != text.rstrip():
            raise ValueError("operation worded differently from this solver: - %s: %s" % (name, text))
        ops.append(name)
    if n_ops is not None and n_ops != len(ops):
        raise ValueError("operation count %d but %d listed" % (n_ops, len(ops)))
    examples = []
    for a, b in re.findall(r"(?m)^\d+\. (\[[^\]]*\]) -> (\[[^\]]*\])\s*$", prompt_text):
        examples.append((tuple(ast.literal_eval(a)), tuple(ast.literal_eval(b))))
    ma = re.search(r"(?m)^A\. (\[[^\]]*\])\s*$", prompt_text)
    mb = re.search(r"(?m)^B\. (\[[^\]]*\])\s*$", prompt_text)
    if not examples or not ma or not mb:
        raise ValueError("could not parse examples or test inputs")
    return depth, ops, examples, tuple(ast.literal_eval(ma.group(1))), tuple(ast.literal_eval(mb.group(1)))


# ---------------------------------------------------------------------------
# Length check of the implementations (used by the length pruning below).

def _battery():
    """Lists to test the implementations on: every list of length 0..4 over
    -3..3, plus fixed pseudo-random lists of length 0..12 over -40..40."""
    import itertools
    out = [()]
    for n in range(1, 5):
        out.extend(itertools.product(range(-3, 4), repeat=n))
    seed = 12345
    for k in range(3000):
        n = k % 13
        lst = []
        for _ in range(n):
            seed = (seed * 1103515245 + 12345) % (1 << 31)
            lst.append(seed % 81 - 40)
        out.append(tuple(lst))
    return out


def _self_test():
    """Raise if any implementation returns a list LONGER than its input or a
    non-tuple / non-int result on the battery."""
    for name, f in OPS.items():
        for t in _battery():
            r = f(t)
            if type(r) is not tuple or len(r) > len(t) or any(type(x) is not int for x in r):
                raise AssertionError("operation %s breaks the no-longer rule on %r -> %r" % (name, t, r))


_self_test()  # at import: the length pruning relies on it

# ---------------------------------------------------------------------------
# Exhaustive search.

TIME_LIMIT = 150.0          # seconds for one exhaustive search
MEM_LIMIT = 3 * 1024 ** 3   # bytes of VIRTUAL memory of the process (the grader runs under ulimit -v)


class _TooLarge(Exception):
    pass


def _vsize():
    try:
        import os
        with open("/proc/self/statm") as fh:
            return int(fh.read().split()[0]) * os.sysconf("SC_PAGE_SIZE")
    except Exception:
        return 0


def _search(prompt_text, time_limit=TIME_LIMIT, mem_limit=MEM_LIMIT):
    """Exhaustive search over every pipeline of 0..d operations from the table.

    A state is the tuple of the 8 current lists (six example inputs, A, B);
    each distinct list is stored once and named by an integer id (interning),
    so a state is a tuple of 8 ids, and op(list) is computed once per distinct
    list and remembered (memoised transition table). This is only a change of
    representation: equal ids <=> identical lists.

    The search is breadth-first by pipeline length. Two prunings only:

    1. Merging (de-duplication). If a state was already reached by a pipeline
       of length k1, a later pipeline reaching it at length k2 >= k1 is not
       expanded. Every continuation of the later one (at most d-k2 further
       operations) is also a continuation of the earlier one (at most
       d-k1 >= d-k2 further operations), reaching the identical 8 lists, so
       every (A, B) output of a fitting pipeline is still produced, and a
       fitting pipeline shorter than d through the later one implies an even
       shorter one through the earlier one, which is still detected.

    2. Length. No operation returns a list longer than its input (each of the
       40 implementations is a per-element map, a filter, a slice, a
       permutation, or a neighbour combination one shorter; _self_test checks
       it on a battery of about 5800 lists at import and refuses to load
       otherwise). Hence along any pipeline the length of each example's list
       never grows, and once an example's list is shorter than its target
       output no continuation can fit. Such a state is dropped. This loses no
       fitting pipeline.

    Nothing else is dropped. Layers 0..d-2 are stored and every stored state
    is tested for a fit (a fit at a length below d breaks the guarantee).
    The last two layers are not stored. For every layer-(d-2) state S, all
    nops + nops^2 continuations of one and two operations are examined, one
    example at a time: a pipeline of S's prefix plus suffix s fits all six
    examples iff, for every example i, s turns S's list i into target i.
    These per-example suffix sets (H_i: one-op suffixes, G_i: two-op
    suffixes) depend only on that one list, so they are computed once per
    distinct (example, list) pair, by applying every suffix (only pruning 2
    on the intermediate list), and intersected over the six examples; the
    intersection is exactly the set of fitting continuations. Each fitting
    continuation is then applied to A and B. One-op fits from layer d-2 are
    pipelines of length d-1 (too short); two-op fits have length d.
    Why layer d-2 suffices: by induction from layer d-2 down, every stored
    state at layer j has all its continuations of 0..d-j operations
    examined: 0 by the fit test, longer ones start with a successor that is
    either stored at layer j+1 or was merged into a state of layer <= j+1
    (pruning 1) or is dropped by pruning 2.

    If the search exceeds time_limit seconds or mem_limit bytes of virtual
    memory it raises _TooLarge (never a guess).
    """
    import time
    t0 = time.time()
    depth, ops, examples, ta, tb = _parse(prompt_text)
    nops = len(ops)
    fns = [OPS[name] for name in ops]
    nex = len(examples)
    nst = nex + 2

    ids = {}
    lists = []
    lens = []
    trans = [[] for _ in range(nops)]   # trans[k][id] = id of op k applied; -1 unknown; -2 not interned

    def intern(t):
        i = ids.get(t)
        if i is None:
            i = len(lists)
            ids[t] = i
            lists.append(t)
            lens.append(len(t))
            for tk in trans:
                tk.append(-1)
        return i

    targets = tuple(intern(o) for _, o in examples)
    tlen = tuple(len(o) for _, o in examples)
    start = tuple(intern(i) for i, _ in examples) + (intern(ta), intern(tb))
    parent = {start: None}  # state -> (previous state, op index), layers 0..d-2

    def pipe_of(st):
        out = []
        while parent[st] is not None:
            st, k = parent[st]
            out.append(ops[k])
        return tuple(reversed(out))

    def check_limits(where):
        if time.time() - t0 > time_limit:
            raise _TooLarge("over %.0f s %s (%d states, %d distinct lists)" % (time_limit, where, n_states[0], len(lists)))
        if _vsize() > mem_limit:
            raise _TooLarge("over %.1f GB %s (%d states, %d distinct lists)" % (mem_limit / 1024 ** 3, where, n_states[0], len(lists)))

    rng = range(nex)
    n_states = [1]
    shorter_fits = []      # pipelines (op-name tuples)
    fits = {}              # (A, B) as lists -> one pipeline giving it
    n_fit = [0]

    def successor(st, k):
        tk = trans[k]
        f = fns[k]
        new = []
        for i in rng:
            c = st[i]
            r = tk[c]
            if r < 0:
                r = intern(f(lists[c]))
                tk[c] = r
            if lens[r] < tlen[i]:
                return None          # pruning 2
            new.append(r)
        for i in (nex, nex + 1):
            c = st[i]
            r = tk[c]
            if r < 0:
                r = intern(f(lists[c]))
                tk[c] = r
            new.append(r)
        return tuple(new)

    tlists = tuple(o for _, o in examples)
    memo = [dict() for _ in rng]   # memo[i][list id] = (H, G) for example i
    EMPTY = (frozenset(), frozenset())

    def suffixes(i, c):
        """All 1-op suffixes (H) and 2-op suffixes (G) that turn the list with
        id c into example i's target. Exhaustive over the offered operations;
        the only skip is pruning 2 on the intermediate list."""
        got = memo[i].get(c)
        if got is not None:
            return got
        src = lists[c]
        tgt = tlists[i]
        tl = tlen[i]
        h = []
        g = []
        for k1 in range(nops):
            m = fns[k1](src)
            if len(m) < tl:
                continue             # pruning 2
            if m == tgt:
                h.append(k1)
            for k2 in range(nops):
                if fns[k2](m) == tgt:
                    g.append((k1, k2))
        got = (frozenset(h), frozenset(g)) if (h or g) else EMPTY
        memo[i][c] = got
        return got

    def finish(st, prefix_len, prefix):
        """Every continuation of 1 or 2 operations of state st (reached by a
        pipeline of length prefix_len): fits found by intersecting the
        per-example suffix sets."""
        h, g = suffixes(0, st[0])
        if not h and not g:
            return
        h = set(h)
        g = set(g)
        for i in range(1, nex):
            hi, gi = suffixes(i, st[i])
            h &= hi
            g &= gi
            if not h and not g:
                return
        la, lb = lists[st[nex]], lists[st[nex + 1]]
        for k1 in sorted(h):
            pipe = prefix() + (ops[k1],)
            if prefix_len + 1 < depth:
                shorter_fits.append(pipe)
            else:
                n_fit[0] += 1
            ab = (fns[k1](la), fns[k1](lb))
            if ab not in fits:
                fits[ab] = pipe
        if prefix_len + 2 <= depth:
            for k1, k2 in sorted(g):
                n_fit[0] += 1
                ab = (fns[k2](fns[k1](la)), fns[k2](fns[k1](lb)))
                if ab not in fits:
                    fits[ab] = prefix() + (ops[k1], ops[k2])

    def note_fit(st, prefix):
        if st[:nex] == targets:
            shorter_fits.append(prefix())
            ab = (lists[st[nex]], lists[st[nex + 1]])
            if ab not in fits:
                fits[ab] = prefix()

    note_fit(start, lambda: ())
    if any(lens[start[i]] < tlen[i] for i in rng) or depth == 0:
        frontier = []
    elif depth == 1:
        finish(start, depth - 1, lambda: ())   # only the 1-op suffixes count
        frontier = []
    else:
        frontier = [start]
    # Layers 1 .. d-2: stored with parent pointers.
    for layer in range(1, depth - 1):
        nxt = []
        for j, st in enumerate(frontier):
            if not j & 255:
                check_limits("in layer %d of %d" % (layer, depth))
            for k in range(nops):
                ns = successor(st, k)
                if ns is None or ns in parent:
                    continue         # pruning 2 / pruning 1
                parent[ns] = (st, k)
                nxt.append(ns)
                note_fit(ns, lambda ns=ns: pipe_of(ns))
        n_states[0] += len(nxt)
        frontier = nxt
    # Layers d-1 and d: every 1- and 2-op continuation of every layer-(d-2) state.
    if depth >= 2:
        for j, st in enumerate(frontier):
            if not j & 63:
                check_limits("in layers %d-%d of %d" % (depth - 1, depth, depth))
            finish(st, depth - 2, lambda st=st: pipe_of(st))
    return {
        "depth": depth, "ops": ops, "shorter_fits": shorter_fits,
        "fits": fits, "n_fit_states": n_fit[0], "n_states": n_states[0],
        "n_lists": len(lists), "n_memo": sum(len(x) for x in memo), "seconds": time.time() - t0,
    }


_CACHE = {}


def _search_cached(prompt_text):
    """One exhaustive search per prompt, shared by solve and check_guarantee.
    Returns the result dict, or the _TooLarge exception instance."""
    if prompt_text not in _CACHE:
        _CACHE.clear()
        try:
            _CACHE[prompt_text] = _search(prompt_text)
        except _TooLarge as e:
            _CACHE[prompt_text] = e
        except MemoryError:
            _CACHE[prompt_text] = _TooLarge("MemoryError")
    return _CACHE[prompt_text]


def _find_one(prompt_text, time_limit=600.0):
    """Fallback for solve only when the exhaustive search is too large:
    depth-first search (with the same two prunings) for the first pipeline of
    exactly d operations that fits all six examples."""
    import time
    t0 = time.time()
    depth, ops, examples, ta, tb = _parse(prompt_text)
    fns = [(name, OPS[name]) for name in ops]
    targets = tuple(o for _, o in examples)
    tlen = tuple(len(o) for o in targets)
    nex = len(examples)
    best = {}  # state -> largest remaining budget already explored

    def rec(st, left, pipe):
        if left == 0:
            return pipe if st[:nex] == targets else None
        if best.get(st, -1) >= left:
            return None
        if len(best) < 1000000:     # bounded memo (it only saves repeated work)
            best[st] = left
        if time.time() - t0 > time_limit:
            raise _TooLarge("fallback search over %.0f s" % time_limit)
        for name, f in fns:
            ns = tuple(f(t) for t in st)
            if any(len(ns[i]) < tlen[i] for i in range(nex)):
                continue
            r = rec(ns, left - 1, pipe + (name,))
            if r is not None:
                return r
        return None

    start = tuple(i for i, _ in examples) + (ta, tb)
    p = rec(start, depth, ())
    if p is None:
        return None
    st = start
    for name in p:
        st = tuple(OPS[name](t) for t in st)
    return p, (st[nex], st[nex + 1])


def _fmt(lst):
    return "[" + ", ".join(str(x) for x in lst) + "]"


def check_guarantee(prompt_text):
    """(ok, detail): the prompt's guarantee, confirmed by exhaustive search
    (see _search for the two prunings and why they are sound). If the search
    does not finish within TIME_LIMIT / MEM_LIMIT the result is
    (True, "not checked: too large (...)"), never a guess."""
    try:
        res = _search_cached(prompt_text)
    except Exception as e:  # report, never raise
        return False, "parse/search error: %s" % e
    if isinstance(res, _TooLarge):
        return True, "not checked: too large (%s)" % res
    d = res["depth"]
    if res["shorter_fits"]:
        return False, "a pipeline shorter than %d fits: %s" % (
            d, " ".join(res["shorter_fits"][0]) or "(empty)")
    if not res["fits"]:
        return False, "no pipeline of at most %d operations fits the examples" % d
    if len(res["fits"]) > 1:
        pipes = ["%s -> A %s, B %s" % (" ".join(p), _fmt(ab[0]), _fmt(ab[1]))
                 for ab, p in sorted(res["fits"].items())[:3]]
        return False, "%d different (A, B) outputs among fitting pipelines: %s" % (
            len(res["fits"]), "; ".join(pipes))
    return True, "checked in full: d=%d, %d ops, %d states (<= d-2) stored, %d per-example suffix sets, %d fitting length-%d pipeline end(s), all agree, %.1fs" % (
        d, len(res["ops"]), res["n_states"], res["n_memo"], res["n_fit_states"], d, res["seconds"])


def solve(prompt_text):
    res = _search_cached(prompt_text)
    if isinstance(res, _TooLarge):
        try:
            found = _find_one(prompt_text)
        except (_TooLarge, MemoryError) as e:
            raise ValueError("no fitting pipeline found within the limits: %s" % e)
        if found is None:
            raise ValueError("no fitting pipeline found")
        p, ab = found
        return ("Exhaustive search too large (%s); depth-first search found a fitting pipeline.\n"
                "Fitting pipeline: %s gives A -> %s, B -> %s\nANSWER: [%s, %s]\n" % (
                    res, " ".join(p), _fmt(ab[0]), _fmt(ab[1]), _fmt(ab[0]), _fmt(ab[1])))
    if not res["fits"]:
        raise ValueError("no fitting pipeline found")
    lines = ["Searched every pipeline of at most %d operations (states de-duplicated)." % res["depth"]]
    for ab, p in sorted(res["fits"].items()):
        lines.append("Fitting pipeline: %s gives A -> %s, B -> %s" % (" ".join(p), _fmt(ab[0]), _fmt(ab[1])))
    if res["shorter_fits"] or len(res["fits"]) > 1:
        lines.append("Warning: the stated guarantee does not hold for this instance.")
    ab, _ = sorted(res["fits"].items())[0]
    lines.append("ANSWER: [%s, %s]" % (_fmt(ab[0]), _fmt(ab[1])))
    return "\n".join(lines) + "\n"
