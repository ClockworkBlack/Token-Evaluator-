def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("expression must be a string")

    DIGITS = "0123456789"

    def tokenize(text):
        tokens = []
        i, n = 0, len(text)
        while i < n:
            c = text[i]
            if c in " \t\n\r\f\v":
                i += 1
            elif c in DIGITS:
                j = i
                while j < n and text[j] in DIGITS:
                    j += 1
                if j < n and text[j] == ".":
                    j += 1
                    if j >= n or text[j] not in DIGITS:
                        raise ValueError("malformed number")
                    while j < n and text[j] in DIGITS:
                        j += 1
                    tokens.append(("num", float(text[i:j])))
                else:
                    tokens.append(("num", int(text[i:j])))
                i = j
            elif c == "*":
                if i + 1 < n and text[i + 1] == "*":
                    tokens.append(("op", "**"))
                    i += 2
                else:
                    tokens.append(("op", "*"))
                    i += 1
            elif c == "/":
                if i + 1 < n and text[i + 1] == "/":
                    tokens.append(("op", "//"))
                    i += 2
                else:
                    tokens.append(("op", "/"))
                    i += 1
            elif c in "+-%()":
                tokens.append(("op", c))
                i += 1
            else:
                raise ValueError("unexpected character: %r" % c)
        return tokens

    tokens = tokenize(s)
    pos = 0

    def peek():
        return tokens[pos] if pos < len(tokens) else None

    def take():
        nonlocal pos
        tok = peek()
        pos += 1
        return tok

    def parse_expr():
        value = parse_term()
        while True:
            tok = peek()
            if tok is not None and tok[0] == "op" and tok[1] in ("+", "-"):
                take()
                rhs = parse_term()
                value = value + rhs if tok[1] == "+" else value - rhs
            else:
                return value

    def parse_term():
        value = parse_unary()
        while True:
            tok = peek()
            if tok is not None and tok[0] == "op" and tok[1] in ("*", "/", "//", "%"):
                take()
                rhs = parse_unary()
                if tok[1] == "*":
                    value = value * rhs
                elif tok[1] == "/":
                    value = value / rhs
                elif tok[1] == "//":
                    value = value // rhs
                else:
                    value = value % rhs
            else:
                return value

    def parse_unary():
        tok = peek()
        if tok is not None and tok[0] == "op" and tok[1] in ("+", "-"):
            take()
            value = parse_unary()
            return +value if tok[1] == "+" else -value
        return parse_power()

    def parse_power():
        base = parse_atom()
        tok = peek()
        if tok is not None and tok[0] == "op" and tok[1] == "**":
            take()
            exponent = parse_unary()
            return base ** exponent
        return base

    def parse_atom():
        tok = take()
        if tok is None:
            raise ValueError("unexpected end of expression")
        if tok[0] == "num":
            return tok[1]
        if tok[0] == "op" and tok[1] == "(":
            value = parse_expr()
            closing = take()
            if closing is None or closing[0] != "op" or closing[1] != ")":
                raise ValueError("expected ')'")
            return value
        raise ValueError("unexpected token: %r" % (tok[1],))

    result = parse_expr()
    if pos != len(tokens):
        raise ValueError("unexpected trailing input")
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
