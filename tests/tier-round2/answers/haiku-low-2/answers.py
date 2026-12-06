def _tokenize(s):
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == " ":
            i += 1
        elif "0" <= c <= "9":
            j = i
            while j < n and "0" <= s[j] <= "9":
                j += 1
            if j < n and s[j] == ".":
                j += 1
                k = j
                while k < n and "0" <= s[k] <= "9":
                    k += 1
                if k == j:
                    raise ValueError("malformed number")
                j = k
                tokens.append(("num", float(s[i:j])))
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
            raise ValueError("unexpected character")
    return tokens


def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("input must be a string")
    tokens = _tokenize(s)
    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def take():
        tok = tokens[pos[0]]
        pos[0] += 1
        return tok

    def is_op(tok, ops):
        return tok is not None and tok[0] == "op" and tok[1] in ops

    def parse_expr():
        value = parse_term()
        while is_op(peek(), ("+", "-")):
            op = take()[1]
            rhs = parse_term()
            value = value + rhs if op == "+" else value - rhs
        return value

    def parse_term():
        value = parse_unary()
        while is_op(peek(), ("*", "/", "//", "%")):
            op = take()[1]
            rhs = parse_unary()
            if op == "*":
                value = value * rhs
            elif op == "/":
                value = value / rhs
            elif op == "//":
                value = value // rhs
            else:
                value = value % rhs
        return value

    def parse_unary():
        if is_op(peek(), ("+", "-")):
            op = take()[1]
            v = parse_unary()
            return v if op == "+" else -v
        return parse_power()

    def parse_power():
        base = parse_atom()
        if is_op(peek(), ("**",)):
            take()
            exp = parse_unary()
            return base ** exp
        return base

    def parse_atom():
        tok = peek()
        if tok is None:
            raise ValueError("unexpected end of input")
        if tok[0] == "num":
            take()
            return tok[1]
        if is_op(tok, ("(",)):
            take()
            v = parse_expr()
            if not is_op(peek(), (")",)):
                raise ValueError("missing closing parenthesis")
            take()
            return v
        raise ValueError("unexpected token")

    result = parse_expr()
    if peek() is not None:
        raise ValueError("trailing tokens")
    if isinstance(result, complex):
        raise ValueError("complex result")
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
