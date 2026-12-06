def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("input must be a string")

    tokens = []
    i = 0
    n = len(s)
    digits = "0123456789"
    while i < n:
        c = s[i]
        if c == " ":
            i += 1
        elif c in digits:
            j = i
            while j < n and s[j] in digits:
                j += 1
            if j < n and s[j] == ".":
                j += 1
                k = j
                while j < n and s[j] in digits:
                    j += 1
                if j == k:
                    raise ValueError("number may not end with a dot")
                tokens.append(("num", float(s[i:j])))
            else:
                tokens.append(("num", int(s[i:j])))
            i = j
        elif s.startswith("**", i) or s.startswith("//", i):
            tokens.append(("op", s[i:i + 2]))
            i += 2
        elif c in "+-*/%()":
            tokens.append(("op", c))
            i += 1
        else:
            raise ValueError("unexpected character: %r" % c)

    if not tokens:
        raise ValueError("empty expression")

    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def take():
        t = peek()
        pos[0] += 1
        return t

    def is_op(t, *ops):
        return t is not None and t[0] == "op" and t[1] in ops

    def parse_expr():
        val = parse_term()
        while is_op(peek(), "+", "-"):
            op = take()[1]
            rhs = parse_term()
            val = val + rhs if op == "+" else val - rhs
        return val

    def parse_term():
        val = parse_factor()
        while is_op(peek(), "*", "/", "//", "%"):
            op = take()[1]
            rhs = parse_factor()
            if op == "*":
                val = val * rhs
            elif op == "/":
                val = val / rhs
            elif op == "//":
                val = val // rhs
            else:
                val = val % rhs
        return val

    def parse_factor():
        if is_op(peek(), "+", "-"):
            op = take()[1]
            v = parse_factor()
            return v if op == "+" else -v
        return parse_power()

    def parse_power():
        base = parse_atom()
        if is_op(peek(), "**"):
            take()
            exp = parse_factor()
            return base ** exp
        return base

    def parse_atom():
        t = take()
        if t is None:
            raise ValueError("unexpected end of expression")
        if t[0] == "num":
            return t[1]
        if is_op(t, "("):
            v = parse_expr()
            if not is_op(take(), ")"):
                raise ValueError("missing closing parenthesis")
            return v
        raise ValueError("unexpected token")

    result = parse_expr()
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
