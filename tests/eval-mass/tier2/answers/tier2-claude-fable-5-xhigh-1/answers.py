def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("input must be a string")

    DIGITS = "0123456789"
    tokens = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c in " \t\r\n":
            i += 1
        elif c in DIGITS:
            j = i
            while j < n and s[j] in DIGITS:
                j += 1
            if j < n and s[j] == ".":
                k = j + 1
                if k >= n or s[k] not in DIGITS:
                    raise ValueError("malformed number")
                while k < n and s[k] in DIGITS:
                    k += 1
                tokens.append(("num", float(s[i:k])))
                i = k
            else:
                tokens.append(("num", int(s[i:j])))
                i = j
        elif s.startswith("**", i):
            tokens.append(("op", "**"))
            i += 2
        elif s.startswith("//", i):
            tokens.append(("op", "//"))
            i += 2
        elif c in "+-*/%()":
            tokens.append(("op", c))
            i += 1
        else:
            raise ValueError("unexpected character: %r" % c)

    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def advance():
        t = peek()
        if t is None:
            raise ValueError("unexpected end of input")
        pos[0] += 1
        return t

    def parse_expr():
        v = parse_term()
        while True:
            t = peek()
            if t is not None and t[0] == "op" and t[1] in ("+", "-"):
                pos[0] += 1
                r = parse_term()
                v = v + r if t[1] == "+" else v - r
            else:
                return v

    def parse_term():
        v = parse_factor()
        while True:
            t = peek()
            if t is not None and t[0] == "op" and t[1] in ("*", "/", "//", "%"):
                pos[0] += 1
                r = parse_factor()
                if t[1] == "*":
                    v = v * r
                elif t[1] == "/":
                    v = v / r
                elif t[1] == "//":
                    v = v // r
                else:
                    v = v % r
            else:
                return v

    def parse_factor():
        t = peek()
        if t is not None and t[0] == "op" and t[1] in ("+", "-"):
            pos[0] += 1
            v = parse_factor()
            return v if t[1] == "+" else -v
        return parse_power()

    def parse_power():
        v = parse_atom()
        t = peek()
        if t is not None and t[0] == "op" and t[1] == "**":
            pos[0] += 1
            # right-associative; exponent may include unary signs (2**-1)
            r = parse_factor()
            return v ** r
        return v

    def parse_atom():
        t = advance()
        if t[0] == "num":
            return t[1]
        if t[0] == "op" and t[1] == "(":
            v = parse_expr()
            t2 = advance()
            if t2 != ("op", ")"):
                raise ValueError("expected ')'")
            return v
        raise ValueError("unexpected token: %r" % (t[1],))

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
