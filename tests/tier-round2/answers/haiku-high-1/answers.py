def _tokenize(s):
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == " ":
            i += 1
            continue
        if "0" <= c <= "9":
            j = i
            while j < n and "0" <= s[j] <= "9":
                j += 1
            if j < n and s[j] == ".":
                k = j + 1
                if not (k < n and "0" <= s[k] <= "9"):
                    raise ValueError("malformed number")
                while k < n and "0" <= s[k] <= "9":
                    k += 1
                tokens.append(("num", float(s[i:k])))
                i = k
            else:
                tokens.append(("num", int(s[i:j])))
                i = j
            continue
        if s.startswith("**", i):
            tokens.append(("op", "**"))
            i += 2
            continue
        if s.startswith("//", i):
            tokens.append(("op", "//"))
            i += 2
            continue
        if c in "+-*/%":
            tokens.append(("op", c))
            i += 1
            continue
        if c in "()":
            tokens.append((c, c))
            i += 1
            continue
        raise ValueError("unexpected character %r" % c)
    return tokens


def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("expression must be a string")
    tokens = _tokenize(s)
    if not tokens:
        raise ValueError("empty expression")
    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def take():
        tok = peek()
        if tok is None:
            raise ValueError("unexpected end of expression")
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
        value = parse_factor()
        while is_op(peek(), ("*", "/", "//", "%")):
            op = take()[1]
            rhs = parse_factor()
            if op == "*":
                value = value * rhs
            elif op == "/":
                value = value / rhs
            elif op == "//":
                value = value // rhs
            else:
                value = value % rhs
        return value

    def parse_factor():
        if is_op(peek(), ("+", "-")):
            op = take()[1]
            operand = parse_factor()
            return operand if op == "+" else -operand
        return parse_power()

    def parse_power():
        base = parse_atom()
        if is_op(peek(), ("**",)):
            take()
            exponent = parse_factor()
            return base ** exponent
        return base

    def parse_atom():
        tok = take()
        if tok[0] == "num":
            return tok[1]
        if tok[0] == "(":
            value = parse_expr()
            closing = take()
            if closing[0] != ")":
                raise ValueError("expected )")
            return value
        raise ValueError("unexpected token")

    result = parse_expr()
    if peek() is not None:
        raise ValueError("unexpected trailing token")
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
