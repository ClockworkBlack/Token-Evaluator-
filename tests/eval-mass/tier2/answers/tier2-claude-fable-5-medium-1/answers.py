def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("input must be a string")
    digits = "0123456789"
    tokens = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == " ":
            i += 1
            continue
        if c in digits:
            j = i
            while j < n and s[j] in digits:
                j += 1
            if j < n and s[j] == ".":
                k = j + 1
                if k >= n or s[k] not in digits:
                    raise ValueError("malformed number")
                while k < n and s[k] in digits:
                    k += 1
                tokens.append(("num", float(s[i:k])))
                i = k
            else:
                tokens.append(("num", int(s[i:j])))
                i = j
            continue
        if s[i:i + 2] in ("**", "//"):
            tokens.append(("op", s[i:i + 2]))
            i += 2
            continue
        if c in "+-*/%()":
            tokens.append(("op", c))
            i += 1
            continue
        raise ValueError("bad character: %r" % c)

    pos = 0

    def peek():
        return tokens[pos] if pos < len(tokens) else None

    def next_op(*ops):
        nonlocal pos
        t = peek()
        if t is not None and t[0] == "op" and t[1] in ops:
            pos += 1
            return t[1]
        return None

    def expr():
        v = term()
        while True:
            op = next_op("+", "-")
            if op is None:
                return v
            r = term()
            v = v + r if op == "+" else v - r

    def term():
        v = unary()
        while True:
            op = next_op("*", "/", "//", "%")
            if op is None:
                return v
            r = unary()
            if op == "*":
                v = v * r
            elif op == "/":
                v = v / r
            elif op == "//":
                v = v // r
            else:
                v = v % r

    def unary():
        op = next_op("+", "-")
        if op is not None:
            v = unary()
            return v if op == "+" else -v
        return power()

    def power():
        v = atom()
        if next_op("**"):
            return v ** unary()
        return v

    def atom():
        nonlocal pos
        t = peek()
        if t is None:
            raise ValueError("unexpected end of expression")
        if t[0] == "num":
            pos += 1
            return t[1]
        if t == ("op", "("):
            pos += 1
            v = expr()
            if not next_op(")"):
                raise ValueError("missing closing parenthesis")
            return v
        raise ValueError("unexpected token: %r" % (t[1],))

    result = expr()
    if pos != len(tokens):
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
