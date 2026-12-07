def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("input must be a string")
    # --- tokenize ---
    tokens = []
    i, n = 0, len(s)
    while i < n:
        ch = s[i]
        if ch == " ":
            i += 1
            continue
        if ch.isdigit() and ch in "0123456789":
            j = i
            while j < n and s[j] in "0123456789":
                j += 1
            if j < n and s[j] == ".":
                k = j + 1
                if k >= n or s[k] not in "0123456789":
                    raise ValueError("malformed number")
                while k < n and s[k] in "0123456789":
                    k += 1
                tokens.append(("num", float(s[i:k])))
                i = k
            else:
                tokens.append(("num", int(s[i:j])))
                i = j
            continue
        if s.startswith("**", i):
            tokens.append(("op", "**")); i += 2; continue
        if s.startswith("//", i):
            tokens.append(("op", "//")); i += 2; continue
        if ch in "+-*/%()":
            tokens.append(("op", ch)); i += 1; continue
        raise ValueError("unexpected character %r" % ch)
    if not tokens:
        raise ValueError("empty expression")

    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def take():
        t = tokens[pos[0]]
        pos[0] += 1
        return t

    def is_op(t, *ops):
        return t is not None and t[0] == "op" and t[1] in ops

    def parse_expr():
        v = parse_term()
        while is_op(peek(), "+", "-"):
            op = take()[1]
            r = parse_term()
            v = v + r if op == "+" else v - r
        return v

    def parse_term():
        v = parse_unary()
        while is_op(peek(), "*", "/", "//", "%"):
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
        if is_op(t, "+"):
            take()
            return +parse_unary()
        if is_op(t, "-"):
            take()
            return -parse_unary()
        return parse_power()

    def parse_power():
        base = parse_atom()
        if is_op(peek(), "**"):
            take()
            exp = parse_unary()
            return base ** exp
        return base

    def parse_atom():
        t = peek()
        if t is None:
            raise ValueError("unexpected end of expression")
        if t[0] == "num":
            take()
            return t[1]
        if is_op(t, "("):
            take()
            v = parse_expr()
            if not is_op(peek(), ")"):
                raise ValueError("missing closing parenthesis")
            take()
            return v
        raise ValueError("unexpected token %r" % (t[1],))

    result = parse_expr()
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
