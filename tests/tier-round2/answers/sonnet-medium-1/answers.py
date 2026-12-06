def _tokenize(s):
    toks = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == " ":
            i += 1
        elif c in "0123456789" and c.isascii():
            j = i
            while j < n and s[j] in "0123456789":
                j += 1
            if j < n and s[j] == ".":
                k = j + 1
                while k < n and s[k] in "0123456789":
                    k += 1
                if k == j + 1:
                    raise ValueError("bad number")
                toks.append(("num", float(s[i:k])))
                i = k
            else:
                toks.append(("num", int(s[i:j])))
                i = j
        elif c == "*":
            if i + 1 < n and s[i + 1] == "*":
                toks.append(("op", "**"))
                i += 2
            else:
                toks.append(("op", "*"))
                i += 1
        elif c == "/":
            if i + 1 < n and s[i + 1] == "/":
                toks.append(("op", "//"))
                i += 2
            else:
                toks.append(("op", "/"))
                i += 1
        elif c in "+-%()":
            toks.append(("op", c))
            i += 1
        else:
            raise ValueError("bad character")
    return toks


def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("not a string")
    toks = _tokenize(s)
    pos = [0]

    def peek():
        if pos[0] < len(toks):
            return toks[pos[0]]
        return None

    def take():
        t = toks[pos[0]]
        pos[0] += 1
        return t

    def is_op(t, ops):
        return t is not None and t[0] == "op" and t[1] in ops

    def expr():
        v = term()
        while is_op(peek(), ("+", "-")):
            op = take()[1]
            r = term()
            v = v + r if op == "+" else v - r
        return v

    def term():
        v = unary()
        while is_op(peek(), ("*", "/", "//", "%")):
            op = take()[1]
            r = unary()
            if op == "*":
                v = v * r
            elif op == "/":
                v = v / r
            elif op == "//":
                v = v // r
            else:
                v = v % r
        return v

    def unary():
        t = peek()
        if is_op(t, ("+", "-")):
            take()
            v = unary()
            return v if t[1] == "+" else -v
        return power()

    def power():
        base = atom()
        if is_op(peek(), ("**",)):
            take()
            e = unary()
            return base ** e
        return base

    def atom():
        t = peek()
        if t is None:
            raise ValueError("unexpected end")
        if t[0] == "num":
            take()
            return t[1]
        if is_op(t, ("(",)):
            take()
            v = expr()
            if not is_op(peek(), (")",)):
                raise ValueError("expected )")
            take()
            return v
        raise ValueError("unexpected token")

    v = expr()
    if pos[0] != len(toks):
        raise ValueError("trailing tokens")
    return v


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
