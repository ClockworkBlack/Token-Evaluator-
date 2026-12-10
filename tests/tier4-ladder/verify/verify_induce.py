"""Independent solver for the INDUCE family, written only from the prompt text.

It parses the operation table, the pipeline length d, the six examples and the
two test inputs, implements every offered operation exactly as the prompt
defines it, and runs a breadth-first search over pipelines with
de-duplication of states. A state is the tuple of the current lists for the
six examples and the two test inputs, so two pipelines that reach the same
state give the same outputs everywhere that matters. Every state reachable in
at most d steps is visited (the depth-d layer is only tested, not stored).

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


def _search(prompt_text):
    """Return a dict with the search result (see keys below)."""
    depth, ops, examples, ta, tb = _parse(prompt_text)
    fns = [(name, OPS[name]) for name in ops]
    targets = tuple(o for _, o in examples)
    nex = len(examples)
    start = tuple(i for i, _ in examples) + (ta, tb)
    visited = {start: ()}
    frontier = [start]
    shorter_fits = []      # (pipeline) fitting with fewer than depth steps
    if start[:nex] == targets:
        shorter_fits.append(())
    # Levels 1 .. depth-1: store states; also test each for fit.
    for k in range(1, depth):
        nxt = []
        for st in frontier:
            pipe = visited[st]
            for name, f in fns:
                ns = tuple(f(t) for t in st)
                if ns in visited:
                    continue
                visited[ns] = pipe + (name,)
                nxt.append(ns)
                if ns[:nex] == targets:
                    shorter_fits.append(visited[ns])
        frontier = nxt
    # Level depth: only test (fail fast example by example).
    fits = {}  # (A, B) -> example pipeline
    n_fit = 0
    for st in frontier:
        pipe = visited[st]
        for name, f in fns:
            ok = True
            for i in range(nex):
                if f(st[i]) != targets[i]:
                    ok = False
                    break
            if not ok:
                continue
            n_fit += 1
            ab = (f(st[nex]), f(st[nex + 1]))
            if ab not in fits:
                fits[ab] = pipe + (name,)
    # Fitting states found at shorter depth also count as pipelines of at most depth.
    for p in shorter_fits:
        st = start
        for name in p:
            st = tuple(OPS[name](t) for t in st)
        ab = (st[nex], st[nex + 1])
        if ab not in fits:
            fits[ab] = p
    return {
        "depth": depth, "ops": ops, "shorter_fits": shorter_fits, "fits": fits,
        "n_fit_states": n_fit, "n_states": len(visited),
    }


def _fmt(lst):
    return "[" + ", ".join(str(x) for x in lst) + "]"


def check_guarantee(prompt_text):
    """(ok, detail): the prompt's guarantee, confirmed by exhaustive search."""
    try:
        res = _search(prompt_text)
    except Exception as e:  # report, never raise
        return False, "parse/search error: %s" % e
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
    return True, "d=%d, %d ops, %d states (<= d-1) searched, %d fitting depth-%d successor(s), all agree" % (
        d, len(res["ops"]), res["n_states"], res["n_fit_states"], d)


def solve(prompt_text):
    res = _search(prompt_text)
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
