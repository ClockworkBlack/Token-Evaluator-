"""INDUCE: find a hidden list-transforming rule from examples (rule induction by hypothesis search).

A hidden rule is a pipeline of exactly d operations taken from a list of offered list operations (20 in all, each with an
exact meaning stated in the prompt). Six example pairs (input -> output) are shown; the answer is the rule's output for two
new inputs A and B, as `ANSWER: [[...], [...]]`.

Levels (d = pipeline length, offered operations): (1,20) (2,20) (3,12) (3,20) (4,12) (4,20) (5,12) (5,20).
Beyond level 8 the formula continues with (6,12) (6,20) (7,12) (7,20) (8,12) ... MEASURED generate() times (seeds 1-3,
Python 3.13): levels 1-7 under 0.2 s, level 8 under 1 s, level 9 under 1 s, level 10 about 6 s, level 11 about 3 s.
Level 12 (7,20) does NOT meet the 60 s limit (stopped after 150 s at 2 GB of states), so the usable table ends at level 11.
Inputs: lists of length 5 to 8 with values -9 to 12. Every value the hidden rule produces (on the examples, A and B) stays
within -999..999. With 12 offered operations the 12 are chosen by the seed (they always include those of the hidden rule).

Guarantees (asserted by an exhaustive search with de-duplication of states, and stated in the prompt):
- no pipeline of fewer than d offered operations (the empty pipeline included) fits all six examples;
- every pipeline of at most d offered operations that fits all six examples gives the same outputs for A and for B.
The search runs breadth-first over states = (current lists for the six examples and for K candidate test inputs); two
pipelines that reach the same state are merged. A and B are then chosen among the candidates on which every fitting state
agrees. Degenerate instances are rejected: a step of the hidden rule that changes nothing on every example; two or more
example outputs empty or constant; A or B output empty; A and B outputs equal.

In the head: hypothesise pipelines over up to 20 operations (20^5 = 3.2 million sequences at level 8), test each against six
examples exactly (sorting, filtering, running sums, mod 3 of negatives ...), and apply the surviving rule to A and B.
Wrong answers: the rule with its last step dropped; A and B outputs swapped; a near-miss pipeline that fits 4 or 5 of the
six examples.
Two-way key: the de-duplicating breadth-first search against plain itertools.product enumeration of every pipeline of
length 0..d (for d <= 3), the latter run by a second, independently written operation table on the lists parsed back out
of the RENDERED prompt; for every d the hidden rule itself is re-run on the parsed prompt.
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


def knobs(level):
    level = max(1, int(level))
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
_FN = dict((o[0], o[1]) for o in _OPS)
_DESC = dict((o[0], o[2]) for o in _OPS)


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


def _within_cap(pipe, lists):
    for t in lists:
        for name in pipe:
            t = _FN[name](t)
            if t and (max(t) > CAP or min(t) < -CAP):
                return False
    return True


def _instance(level, seed):
    kn = knobs(level)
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
    raise KeyError(name)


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


def selfcheck(levels=(1, 2, 3, 4), seeds=(1, 2)):
    fails = []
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
            if d <= 3:  # second way: itertools.product enumeration against the de-duplicating search
                shortest, outs = _product_check(prompt)
                if shortest != d:
                    fails.append(tag + ": enumeration finds a fitting pipeline of length %s, not %d" % (shortest, d))
                if outs != {reference(key)}:
                    fails.append(tag + ": enumeration finds %d different answers among fitting pipelines" % len(outs))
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
