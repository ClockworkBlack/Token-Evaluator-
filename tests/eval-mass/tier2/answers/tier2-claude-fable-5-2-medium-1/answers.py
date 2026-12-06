def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("expression must be a string")

    DIGITS = "0123456789"
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == " ":
            i += 1
            continue
        if ch in DIGITS:
            j = i
            while j < n and s[j] in DIGITS:
                j += 1
            is_float = False
            if j < n and s[j] == ".":
                k = j + 1
                if k >= n or s[k] not in DIGITS:
                    raise ValueError("malformed number")
                while k < n and s[k] in DIGITS:
                    k += 1
                j = k
                is_float = True
            text = s[i:j]
            tokens.append(("num", float(text) if is_float else int(text)))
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
        raise ValueError("unexpected character %r" % ch)

    pos = [0]

    def peek():
        if pos[0] < len(tokens):
            return tokens[pos[0]]
        return (None, None)

    def advance():
        pos[0] += 1

    def parse_expr():
        value = parse_term()
        while True:
            kind, v = peek()
            if kind == "op" and v in ("+", "-"):
                advance()
                rhs = parse_term()
                value = value + rhs if v == "+" else value - rhs
            else:
                return value

    def parse_term():
        value = parse_factor()
        while True:
            kind, v = peek()
            if kind == "op" and v in ("*", "/", "//", "%"):
                advance()
                rhs = parse_factor()
                if v == "*":
                    value = value * rhs
                elif v == "/":
                    value = value / rhs
                elif v == "//":
                    value = value // rhs
                else:
                    value = value % rhs
            else:
                return value

    def parse_factor():
        kind, v = peek()
        if kind == "op" and v == "+":
            advance()
            return +parse_factor()
        if kind == "op" and v == "-":
            advance()
            return -parse_factor()
        return parse_power()

    def parse_power():
        base = parse_atom()
        kind, v = peek()
        if kind == "op" and v == "**":
            advance()
            exponent = parse_factor()
            return base ** exponent
        return base

    def parse_atom():
        kind, v = peek()
        if kind == "num":
            advance()
            return v
        if kind == "op" and v == "(":
            advance()
            value = parse_expr()
            kind2, v2 = peek()
            if kind2 == "op" and v2 == ")":
                advance()
                return value
            raise ValueError("expected ')'")
        raise ValueError("unexpected token or end of input")

    try:
        result = parse_expr()
    except RecursionError:
        raise ValueError("expression too deeply nested")
    if pos[0] != len(tokens):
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
