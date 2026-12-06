def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("expression must be a string")
    digits = "0123456789"
    tokens = []
    i, n = 0, len(s)
    while i < n:
        ch = s[i]
        if ch == " ":
            i += 1
            continue
        if ch in digits:
            j = i
            while j < n and s[j] in digits:
                j += 1
            if j < n and s[j] == ".":
                k = j + 1
                while k < n and s[k] in digits:
                    k += 1
                if k == j + 1:
                    raise ValueError("bad number")
                tokens.append(("num", float(s[i:k])))
                i = k
            else:
                tokens.append(("num", int(s[i:j])))
                i = j
            continue
        if ch == "*":
            if i + 1 < n and s[i + 1] == "*":
                tokens.append(("op", "**"))
                i += 2
            else:
                tokens.append(("op", "*"))
                i += 1
            continue
        if ch == "/":
            if i + 1 < n and s[i + 1] == "/":
                tokens.append(("op", "//"))
                i += 2
            else:
                tokens.append(("op", "/"))
                i += 1
            continue
        if ch in "+-%()":
            tokens.append(("op", ch))
            i += 1
            continue
        raise ValueError("invalid character %r" % ch)

    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def take():
        t = peek()
        if t is None:
            raise ValueError("unexpected end")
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
        v = factor()
        while is_op(peek(), ("*", "/", "//", "%")):
            op = take()[1]
            r = factor()
            if op == "*":
                v = v * r
            elif op == "/":
                v = v / r
            elif op == "//":
                v = v // r
            else:
                v = v % r
        return v

    def factor():
        t = peek()
        if is_op(t, ("+", "-")):
            take()
            v = factor()
            return +v if t[1] == "+" else -v
        return power()

    def power():
        base = atom()
        if is_op(peek(), ("**",)):
            take()
            exp = factor()
            return base ** exp
        return base

    def atom():
        t = take()
        if t[0] == "num":
            return t[1]
        if t[1] == "(":
            v = expr()
            if not is_op(peek(), (")",)):
                raise ValueError("missing )")
            take()
            return v
        raise ValueError("unexpected token %r" % (t[1],))

    if not tokens:
        raise ValueError("empty expression")
    try:
        result = expr()
    except RecursionError:
        raise ValueError("expression too deeply nested")
    if pos[0] != len(tokens):
        raise ValueError("unexpected trailing tokens")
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
