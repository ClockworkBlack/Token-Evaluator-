def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("input must be a string")
    # tokenize
    toks = []
    i, n = 0, len(s)
    while i < n:
        ch = s[i]
        if ch == ' ':
            i += 1
            continue
        if ch.isdigit() and ch in "0123456789":
            j = i
            while j < n and s[j] in "0123456789":
                j += 1
            if j < n and s[j] == '.':
                k = j + 1
                if k >= n or s[k] not in "0123456789":
                    raise ValueError("bad number")
                while k < n and s[k] in "0123456789":
                    k += 1
                toks.append(("num", float(s[i:k])))
                i = k
            else:
                toks.append(("num", int(s[i:j])))
                i = j
            continue
        if ch == '.':
            raise ValueError("bad number")
        if s.startswith("**", i):
            toks.append(("op", "**")); i += 2; continue
        if s.startswith("//", i):
            toks.append(("op", "//")); i += 2; continue
        if ch in "+-*/%()":
            toks.append(("op", ch)); i += 1; continue
        raise ValueError("unexpected character %r" % ch)

    pos = [0]

    def peek():
        return toks[pos[0]] if pos[0] < len(toks) else (None, None)

    def take():
        t = peek()
        pos[0] += 1
        return t

    def parse_expr():
        v = parse_term()
        while peek() == ("op", "+") or peek() == ("op", "-"):
            op = take()[1]
            r = parse_term()
            v = v + r if op == "+" else v - r
        return v

    def parse_term():
        v = parse_unary()
        while peek()[0] == "op" and peek()[1] in ("*", "/", "//", "%"):
            op = take()[1]
            r = parse_unary()
            if op == "*":
                v = v * r
            elif op == "/":
                v = v / r
            elif op == "//":
                v = v // r
            else:
                v = v % r
        return v

    def parse_unary():
        t = peek()
        if t == ("op", "-"):
            take()
            return -parse_unary()
        if t == ("op", "+"):
            take()
            return +parse_unary()
        return parse_power()

    def parse_power():
        base = parse_atom()
        if peek() == ("op", "**"):
            take()
            exp = parse_unary()
            return base ** exp
        return base

    def parse_atom():
        t = take()
        if t[0] == "num":
            return t[1]
        if t == ("op", "("):
            v = parse_expr()
            if take() != ("op", ")"):
                raise ValueError("expected )")
            return v
        raise ValueError("unexpected token")

    if not toks:
        raise ValueError("empty expression")
    result = parse_expr()
    if pos[0] != len(toks):
        raise ValueError("trailing tokens")
    return result


ANSWERS = {
    "h1": 22,
    "h2": ["Gus", "Dee", "Ben", "Ana", "Fay", "Cy", "Eli"],
    "h3": [
        "[12, 12, 12]",
        "[1, 3] [2] [1, 3] True",
        "[0, 1, 4, 9] []",
        "['b', 'a', 'c'] 7",
        "['Fig', 'pear', 'kiwi', 'apple']",
        "0 2 2 0",
        "ec [2, 1] -4 2",
    ],
    "h4": 187490,
}
