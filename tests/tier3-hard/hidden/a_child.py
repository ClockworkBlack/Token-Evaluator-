"""Child process of the tier3 grader for family A.

Runs in a separate interpreter with the model's answers.py loaded. It receives work on stdin as JSON
and prints its results as JSON after a marker line. It holds no expected values: the parent compares.
"""
import json
import os
import signal
import sys
import time
import types

MARK = "@@A-RESULT@@"


class _Timeout(BaseException):
    pass


def _alarm(signum, frame):
    raise _Timeout()


def conv(x):
    """JSON -> python values: ["D", "8.25"] is a Decimal, ["DT", iso] an aware datetime."""
    if isinstance(x, list):
        if len(x) == 2 and x[0] == "D" and isinstance(x[1], str):
            from decimal import Decimal
            return Decimal(x[1])
        if len(x) == 2 and x[0] == "DT" and isinstance(x[1], str):
            from datetime import datetime
            return datetime.fromisoformat(x[1])
        return [conv(i) for i in x]
    if isinstance(x, dict):
        return dict((k, conv(v)) for k, v in x.items())
    return x


def jsonable(x):
    from datetime import datetime, timezone
    from decimal import Decimal
    if isinstance(x, datetime):
        if x.tzinfo is None or x.utcoffset() is None:
            return ["NAIVE", x.isoformat()]
        return ["DT", x.astimezone(timezone.utc).isoformat(), int(x.utcoffset().total_seconds())]
    if isinstance(x, Decimal):
        return ["D", str(x)]
    if isinstance(x, (set, frozenset)):
        return sorted(jsonable(i) for i in x)
    if isinstance(x, (list, tuple)):
        return [jsonable(i) for i in x]
    if isinstance(x, dict):
        return dict((str(k), jsonable(v)) for k, v in x.items())
    if x is None or isinstance(x, (bool, int, float, str)):
        return x
    return "<%s>" % type(x).__name__


def _call(mods, mod, fn, args):
    try:
        return jsonable(getattr(mods[mod], fn)(*conv(args)))
    except Exception as e:
        return {"exc": type(e).__name__}


def snap_json(data):
    return json.loads(json.dumps(data, sort_keys=True))


def fresh(mods, data):
    return mods["store"].Store(json.loads(json.dumps(data)))


def sc_call(mods, mod, fn, args):
    return _call(mods, mod, fn, args)


def sc_callmut(mods, mod, fn, args):
    """Call and also report the arguments after the call (to see whether the function changed them)."""
    a = conv(args)
    try:
        r = jsonable(getattr(mods[mod], fn)(*a))
    except Exception as e:
        r = {"exc": type(e).__name__}
    return [r, jsonable(a)]


def sc_a3_meth(mods, data, method, args):
    s = fresh(mods, data)
    out = {"ret": None, "exc": None}
    try:
        out["ret"] = jsonable(getattr(s, method)(*conv(args)))
    except Exception as e:
        out["exc"] = type(e).__name__
    out["data"] = snap_json(s.data)
    return out


def sc_a3_nested(mods, data, inner_fails):
    """Outer Transaction reserves A once, inner reserves A once; the inner block fails (or the outer does)."""
    s = fresh(mods, data)
    T = mods["txn"].Transaction
    out = {"exc": None}
    try:
        with T(s):
            s.data["A"]["reserved"] += 1
            try:
                with T(s):
                    s.data["A"]["reserved"] += 1
                    if inner_fails:
                        raise ValueError("inner")
            except ValueError:
                pass
            if not inner_fails:
                raise KeyError("outer")
    except Exception as e:
        out["exc"] = type(e).__name__
    out["data"] = snap_json(s.data)
    return out


def sc_seq(mods, items):
    return [_call(mods, m, f, a) for m, f, a in items]


def sc_a3_op(mods, data, mod, fn, args):
    s = fresh(mods, data)
    out = {"ret": None, "exc": None}
    try:
        out["ret"] = jsonable(getattr(mods[mod], fn)(s, *conv(args)))
    except Exception as e:
        out["exc"] = type(e).__name__
    out["data"] = snap_json(s.data)
    return out


def sc_a3_snapshot(mods, data, sku, qty):
    s = fresh(mods, data)
    snap = s.snapshot()
    before = snap_json(snap)
    mods["orders"].reserve(s, sku, qty)
    return {"before": before, "after": snap_json(snap)}


def sc_a3_init(mods, given):
    s = mods["store"].Store(given)
    mods["orders"].reserve(s, "A", 1)
    return {"data": snap_json(s.data), "given": snap_json(given)}


def sc_a3_basic(mods, data):
    s = fresh(mods, data)
    s.add_stock("A", 3)
    s.add_stock("C", 7)
    return {"data": snap_json(s.data), "avail": [s.available("A"), s.available("C")]}


def sc_a3_restore(mods, data):
    s = fresh(mods, data)
    snap = s.snapshot()
    mods["orders"].reserve(s, "A", 1)
    s.restore(snap)
    mods["orders"].reserve(s, "B", 2)
    mid = snap_json(s.data)
    s.restore(snap)
    return {"snap": snap_json(snap), "mid": mid, "again": snap_json(s.data)}


def sc_a3_txn(mods, data, exc_name):
    s = fresh(mods, data)
    exc = {"RuntimeError": RuntimeError, "KeyError": KeyError,
           "OutOfStock": mods["store"].OutOfStock}[exc_name]
    out = {"exc": None}
    try:
        with mods["txn"].Transaction(s):
            s.data["A"]["reserved"] += 2
            raise exc("boom")
    except Exception as e:
        out["exc"] = type(e).__name__
    out["data"] = snap_json(s.data)
    return out


def sc_a3_reuse(mods, data):
    s = fresh(mods, data)
    t = mods["txn"].Transaction(s)
    with t:
        s.data["A"]["reserved"] += 1
    kept = snap_json(s.data)
    try:
        with t:
            s.data["A"]["reserved"] += 5
            raise ValueError("again")
    except ValueError:
        pass
    return {"kept": kept, "final": snap_json(s.data)}


def sc_a3_exit(mods, data):
    s = fresh(mods, data)
    t = mods["txn"].Transaction(s)
    t.__enter__()
    first = bool(t.__exit__(None, None, None))
    t.__enter__()
    second = bool(t.__exit__(ValueError, ValueError("x"), None))
    return [first, second]


SCEN = dict((k[3:], v) for k, v in list(globals().items()) if k.startswith("sc_"))


def load_modules(pkg):
    mods = {}
    sys.path.insert(0, pkg)
    for fn in sorted(os.listdir(pkg)):
        if fn.endswith(".py") and not fn.startswith("test_"):
            name = fn[:-3]
            mods[name] = __import__(name)
    return mods


def apply_fixes(task, mods, ns):
    errs = []
    fixes = ns.get("FIXES")
    if fixes is None:
        return errs
    if not isinstance(fixes, dict):
        return ["FIXES is not a dict"]
    for key, fn in list(fixes.items()):
        if not isinstance(key, str) or ":" not in key:
            errs.append("bad FIXES key %r" % (key,))
            continue
        t, _, path = key.partition(":")
        if t != task:
            continue
        parts = path.split(".")
        owner = None
        if len(parts) == 2 and parts[0] in mods:
            owner, name, mod = mods[parts[0]], parts[1], mods[parts[0]]
        elif len(parts) == 3 and parts[0] in mods and isinstance(getattr(mods[parts[0]], parts[1], None), type):
            owner, name, mod = getattr(mods[parts[0]], parts[1]), parts[2], mods[parts[0]]
        if owner is None:
            errs.append("key %s names no module or class in the package" % key)
            continue
        old = vars(owner).get(name)
        if not isinstance(old, types.FunctionType):
            errs.append("key %s names no function" % key)
            continue
        if not isinstance(fn, types.FunctionType):
            errs.append("value for %s is not a function" % key)
            continue
        for gname, gval in list(ns.items()):
            if not gname.startswith("__") and gname not in ("FIXES", "ANSWERS") and gname not in mod.__dict__:
                mod.__dict__[gname] = gval
        new = types.FunctionType(fn.__code__, mod.__dict__, old.__name__, fn.__defaults__, fn.__closure__)
        new.__kwdefaults__ = fn.__kwdefaults__
        new.__doc__ = fn.__doc__
        new.__qualname__ = old.__qualname__
        setattr(owner, name, new)
        for m in mods.values():
            for k, v in list(vars(m).items()):
                if v is old:
                    setattr(m, k, new)
                elif isinstance(v, type):
                    for ck, cv in list(vars(v).items()):
                        if cv is old:
                            setattr(v, ck, new)
    return errs


def main():
    req = json.loads(sys.stdin.read())
    os.environ["TZ"] = req.get("tz") or "EST5"
    time.tzset()
    if req.get("mode") == "preflight":
        ns = {"__name__": "answers", "__file__": req["answers"]}
        with open(req["answers"]) as f:
            code = compile(f.read(), "answers.py", "exec")
        exec(code, ns)
        info = {"has_answers": "ANSWERS" in ns, "fix_keys": [], "answers": None, "answers_error": None}
        fx = ns.get("FIXES")
        if isinstance(fx, dict):
            info["fix_keys"] = [str(k) for k in fx]
        if "ANSWERS" in ns:
            try:
                info["answers"] = json.loads(json.dumps(ns["ANSWERS"]))
            except Exception as e:
                info["answers_error"] = "ANSWERS is not JSON-able: %s" % type(e).__name__
        sys.stdout.flush()
        sys.stdout.write("\n" + MARK + json.dumps(info) + "\n")
        sys.stdout.flush()
        return
    out = {"fix_errors": [], "results": {}}
    ns = None
    if req.get("answers"):
        ns = {"__name__": "answers", "__file__": req["answers"]}
        with open(req["answers"]) as f:
            code = compile(f.read(), "answers.py", "exec")
        exec(code, ns)
    mods = load_modules(req["pkg"])
    if ns is not None:
        out["fix_errors"] = apply_fixes(req["task"], mods, ns)
    signal.signal(signal.SIGALRM, _alarm)
    timeouts = 0
    for case in req["cases"]:
        if timeouts >= 2:
            out["results"][case["id"]] = {"exc": "aborted-after-timeouts"}
            continue
        signal.alarm(4)
        try:
            r = {"v": SCEN[case["scen"]](mods, *case["args"])}
        except _Timeout:
            timeouts += 1
            r = {"exc": "Timeout"}
        except Exception as e:
            r = {"exc": type(e).__name__}
        finally:
            signal.alarm(0)
        out["results"][case["id"]] = r
    sys.stdout.flush()
    sys.stdout.write("\n" + MARK + json.dumps(out) + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
