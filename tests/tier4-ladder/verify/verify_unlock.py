"""Independent verifier for the UNLOCK family (find an input for which `check(...)` returns True).

Everything is derived from the prompt text alone: the ```python block (the specification) and the
sentence "The function takes N whole numbers a, b, ..., each from LO to HI inclusive."

Method (exhaustive, prefix pruning):
  * The function body is a list of top-level statements S0..Sm-1. For every k such that Sk contains a
    `return` (a gate, or the final `return True`) we compile a prefix function: S0..Sk followed by
    `return <SENTINEL>`. need(k) = the parameters named anywhere in S0..Sk.
  * Parameters are ordered by first use and assigned one at a time (depth-first, each over its whole
    range LO..HI). As soon as a partial assignment covers need(k) for a new k, the longest such prefix
    is run with the assigned values (unassigned parameters are passed as None; they are not named in
    that prefix, so they cannot be read).
  * Why nothing can be missed: Python is deterministic and the statements only read parameters and
    locals, so for every full input that extends the partial assignment, check() executes exactly the
    same steps as the prefix through Sk. Hence if the prefix returns a value v (not the sentinel),
    check() returns v for every extension; if it raises, check() raises for every extension. Only in
    those cases is the subtree cut (or, if v is True, every extension is listed). If the prefix reaches
    the sentinel, nothing is decided and the search descends. At full depth need(last) is covered, so
    every leaf that is not cut is decided by running the whole function. Every point of the input box
    therefore lies either in a cut subtree whose value is proven not True, or is evaluated or listed.
    No modulus or other constant from the code is assumed; the AST is checked against a whitelist so
    that a parameter cannot be read in a way the name analysis would not see.

`audit(prompt_text)` is an extra consistency check of the prose against the code (parameter names,
`//` and `range` notes, and a sign analysis of every `%` / `//` left operand).
"""
import ast
import copy
import itertools
import re

_SENTINEL = "__unlock_continue__"
_ALLOWED = (ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Assign, ast.AugAssign, ast.If,
            ast.For, ast.Return, ast.Expr, ast.Pass, ast.Name, ast.Load, ast.Store, ast.Constant,
            ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.Call, ast.IfExp,
            ast.Add, ast.Sub, ast.Mult, ast.Mod, ast.FloorDiv, ast.USub, ast.UAdd, ast.Not,
            ast.And, ast.Or, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE)
_BUILTINS = {"min": min, "max": max, "abs": abs, "range": range}


def _parse(prompt_text):
    m = re.search(r"```python\n(.*?)```", prompt_text, re.S)
    src = m.group(1)
    tree = ast.parse(src)
    fn = tree.body[0]
    assert len(tree.body) == 1 and isinstance(fn, ast.FunctionDef) and fn.name == "check"
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED):
            raise ValueError("unsupported construct: %s" % type(node).__name__)
        if isinstance(node, ast.Call):
            assert isinstance(node.func, ast.Name) and node.func.id in _BUILTINS and not node.keywords
    a = fn.args
    assert not (a.vararg or a.kwarg or a.kwonlyargs or a.defaults or getattr(a, "posonlyargs", []))
    params = [x.arg for x in a.args]
    r = re.search(r"The function takes (\d+) whole numbers ([a-z, ]+?), each from (\d+) to (\d+) inclusive\.",
                  prompt_text)
    assert int(r.group(1)) == len(params), "parameter count in prose differs from the signature"
    assert [x.strip() for x in r.group(2).split(",")] == params, "parameter names differ"
    lo, hi = int(r.group(3)), int(r.group(4))
    for node in ast.walk(fn):  # builtins must not be shadowed
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            assert node.id not in _BUILTINS and node.id != _SENTINEL
    return src, fn, params, lo, hi


def _names(stmt, params):
    return {n.id for n in ast.walk(stmt) if isinstance(n, ast.Name) and n.id in params}


def _build(prompt_text):
    src, fn, params, lo, hi = _parse(prompt_text)
    body = fn.body
    first = {}
    for k, st in enumerate(body):
        for p in _names(st, params):
            first.setdefault(p, k)
    order = sorted(params, key=lambda p: (first.get(p, len(body)), params.index(p)))
    need, gates = set(), []  # (k, need-set) for prefixes ending at a statement that can return
    for k, st in enumerate(body):
        need |= _names(st, params)
        if k == len(body) - 1 or any(isinstance(n, ast.Return) for n in ast.walk(st)):
            gates.append((k, frozenset(need)))
    # for each depth j (0..n), the longest prefix decidable with order[:j] assigned and not before
    plan = [None] * (len(order) + 1)
    for j in range(len(order) + 1):
        b = _best(gates, set(order[:j]))
        if b is not None and (j == 0 or b != _best(gates, set(order[:j - 1]))):
            plan[j] = b
    funcs = {}
    for k in set(x for x in plan if x is not None):
        pf = copy.copy(fn)
        pf.name = "prefix"
        pf.body = list(body[:k + 1]) + [ast.Return(value=ast.Constant(_SENTINEL))]
        mod = ast.Module(body=[pf], type_ignores=[])
        ast.fix_missing_locations(mod)
        env = {"__builtins__": {}, **_BUILTINS}
        exec(compile(mod, "<unlock-prefix-%d>" % k, "exec"), env)
        funcs[k] = env["prefix"]
    return params, order, lo, hi, plan, funcs, len(body) - 1


def _best(gates, have):
    ok = [k for k, nd in gates if nd <= have]
    return max(ok) if ok else None


def _search(prompt_text, limit):
    params, order, lo, hi, plan, funcs, last = _build(prompt_text)
    n = len(order)
    pos = [params.index(p) for p in order]
    identity = pos == list(range(n))
    vals = range(lo, hi + 1)
    found, stats = [], {"prefix_runs": 0, "raised": 0}
    cur = [None] * n  # in signature order

    def emit_all(j):
        rest = [pos[i] for i in range(j, n)]
        for combo in itertools.product(vals, repeat=len(rest)):
            x = list(cur)
            for i, v in zip(rest, combo):
                x[i] = v
            found.append(x)
            if identity and len(found) > limit:
                return True
        return False

    def rec(j):  # order[:j] assigned; returns True to stop early
        k = plan[j]
        if k is not None:
            stats["prefix_runs"] += 1
            try:
                r = funcs[k](*cur)
            except Exception:
                stats["raised"] += 1
                return False
            if r != _SENTINEL:
                return emit_all(j) if r is True else False
            if k == last:  # fell off the end of check(): returns None
                return False
        if j == n:
            raise AssertionError("full assignment left undecided")
        i = pos[j]
        for v in vals:
            cur[i] = v
            if rec(j + 1):
                return True
        cur[i] = None
        return False

    rec(0)
    found.sort()  # DFS in first-use order: early stop is used only when that is the signature order
    return found[:limit + 1], stats


def passing_inputs(prompt_text, limit=10):
    """All in-range inputs (lists in parameter order) for which check() returns True, sorted;
    stops once more than `limit` are found."""
    return _search(prompt_text, limit)[0]


def solve(prompt_text):
    params = _parse(prompt_text)[2]
    sol = _search(prompt_text, 0)[0]
    if not sol:
        return "Exhaustive prefix-pruned search found no passing input.\nANSWER: []"
    x = sol[0]
    return ("Exhaustive prefix-pruned search; check(%s) returns True.\nANSWER: [%s]"
            % (", ".join("%s=%d" % (p, v) for p, v in zip(params, x)), ", ".join(map(str, x))))


# ---------------------------------------------------------------- prose / code consistency audit
def audit(prompt_text):
    src, fn, params, lo, hi = _parse(prompt_text)
    issues = []
    has_fd = any(isinstance(n, ast.FloorDiv) for n in ast.walk(fn))
    has_for = any(isinstance(n, ast.For) for n in ast.walk(fn))
    says_fd = "`%` and `//` are only ever applied" in prompt_text
    says_range = "`range(n)` gives i = 0, 1, ..., n - 1." in prompt_text
    if has_fd != says_fd:
        issues.append("`//` in code: %s, mentioned in prose: %s" % (has_fd, says_fd))
    if has_for != says_range:
        issues.append("for-loop in code: %s, range note in prose: %s" % (has_for, says_range))
    if lo < 0:
        issues.append("negative parameter range")
    nonneg = set(params) if lo >= 0 else set()
    # fixed point over variables: a local is non-negative if every assignment to it is
    assigns = {}
    for n in ast.walk(fn):
        if isinstance(n, ast.Assign):
            for t in n.targets:
                assigns.setdefault(t.id, []).append(n.value)
        elif isinstance(n, ast.AugAssign):
            assigns.setdefault(n.target.id, []).append(ast.BinOp(n.target, n.op, n.value))
        elif isinstance(n, ast.For):
            it = n.iter
            if isinstance(it, ast.Call) and it.func.id == "range" and len(it.args) == 1:
                assigns.setdefault(n.target.id, []).append(ast.Constant(0))
            else:
                assigns.setdefault(n.target.id, []).append(ast.Constant(-1))
    cand = set(assigns) - set(params)

    def nn(e, known):
        if isinstance(e, ast.Constant):
            return isinstance(e.value, int) and e.value >= 0
        if isinstance(e, ast.Name):
            return e.id in known
        if isinstance(e, ast.BinOp):
            if isinstance(e.op, ast.Mod):
                return isinstance(e.right, ast.Constant) and e.right.value > 0
            if isinstance(e.op, (ast.Add, ast.Mult, ast.FloorDiv)):
                return nn(e.left, known) and nn(e.right, known)
            return False
        if isinstance(e, ast.Call):
            if e.func.id == "abs":
                return True
            return all(nn(a, known) for a in e.args)
        return False

    known = nonneg | cand
    while True:
        drop = {v for v in cand & known if not all(nn(e, known) for e in assigns[v])}
        if not drop:
            break
        known -= drop
    for n in ast.walk(fn):
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Mod, ast.FloorDiv)):
            if not nn(n.left, known):
                issues.append("left operand not provably >= 0: %s" % ast.unparse(n))
            if not (isinstance(n.right, ast.Constant) and n.right.value > 0):
                issues.append("divisor not a positive constant: %s" % ast.unparse(n))
    return issues


# ---------------------------------------------------------------- UNLOCK X: near-unlocks and passing count
# Definition (solver packet unlock_x, spec 10.2): a near-unlock is an in-range input whose run reaches the
# last `return False` line of the function and returns False there. "Last" is taken in source order (the
# greatest line number). The count is exact: every input of the box is run, nothing is pruned.
_NEAR = "__unlock_near__"
_BOX_CAP = 5_000_000  # whole-box enumeration only; refuse larger boxes rather than sample


def _last_return_false(fn):
    rets = [n for n in ast.walk(fn) if isinstance(n, ast.Return) and isinstance(n.value, ast.Constant)
            and n.value.value is False]
    if not rets:
        raise ValueError("no `return False` line in check()")
    last = max(n.lineno for n in rets)
    on_line = [n for n in ast.walk(fn) if isinstance(n, ast.Return) and n.lineno == last]
    assert len(on_line) == 1, "more than one return on the last `return False` line"
    return on_line[0]


def _instrumented(prompt_text):
    """check() with the last `return False` replaced by `return <_NEAR>`; nothing else changes."""
    src, fn, params, lo, hi = _parse(prompt_text)
    mod = ast.parse(src)
    f = mod.body[0]
    tgt = _last_return_false(f)
    tgt.value = ast.Constant(_NEAR)
    for n in ast.walk(f):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            assert n.id != _NEAR
    ast.fix_missing_locations(mod)
    env = {"__builtins__": {}, **_BUILTINS}
    exec(compile(mod, "<unlock-near>", "exec"), env)
    return env["check"], params, lo, hi, tgt.lineno


def x_counts(prompt_text):
    """Run check() on every in-range input. Returns a dict: passing (list of inputs returning True),
    near (number of near-unlocks), false_other (returned False elsewhere), other (any other return
    value, e.g. None), raised, total, last_false_line (1-based line inside the ```python block)."""
    chk, params, lo, hi, line = _instrumented(prompt_text)
    vals = range(lo, hi + 1)
    total = len(vals) ** len(params)
    if total > _BOX_CAP:
        raise ValueError("input box too large for exhaustive counting: %d" % total)
    out = {"passing": [], "near": 0, "false_other": 0, "other": 0, "raised": 0, "total": total,
           "last_false_line": line}
    for x in itertools.product(vals, repeat=len(params)):
        try:
            r = chk(*x)
        except Exception:
            out["raised"] += 1
            continue
        if r is True:
            out["passing"].append(list(x))
        elif r == _NEAR:
            out["near"] += 1
        elif r is False:
            out["false_other"] += 1
        else:
            out["other"] += 1
    return out


def near_unlocks(prompt_text):
    """Exact number of in-range inputs whose run reaches the last `return False` line and returns
    False there."""
    return x_counts(prompt_text)["near"]


def _x_cli(d):
    import glob
    import os
    import time
    files = sorted(glob.glob(os.path.join(d, "*.txt")))
    for f in files:
        p = open(f).read()
        t0 = time.time()
        ans = solve(p).splitlines()[-1]
        c = x_counts(p)
        pruned = passing_inputs(p, limit=10)
        dt = time.time() - t0
        flags = []
        if sorted(c["passing"]) != pruned:
            flags.append("MISMATCH pruned=%s" % pruned)
        if c["other"] or c["raised"]:
            flags.append("other=%d raised=%d" % (c["other"], c["raised"]))
        iss = audit(p)
        if iss:
            flags.append("audit: " + "; ".join(iss))
        print("%s  %s  passing=%d  near_unlocks=%d  %.2fs%s" % (
            os.path.basename(f), ans, len(c["passing"]), c["near"], dt,
            ("  " + " | ".join(flags)) if flags else ""))


if __name__ == "__main__":
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == "--x":
        _x_cli(sys.argv[2])
    else:
        sys.exit("usage: python3 verify_unlock.py --x DIR")
