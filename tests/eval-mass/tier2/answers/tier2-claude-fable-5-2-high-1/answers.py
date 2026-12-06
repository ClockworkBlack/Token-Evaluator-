_DIGITS = "0123456789"


def _tokenize(s):
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == " ":
            i += 1
            continue
        if ch in _DIGITS:
            j = i
            while j < n and s[j] in _DIGITS:
                j += 1
            is_float = False
            if j < n and s[j] == ".":
                k = j + 1
                if k >= n or s[k] not in _DIGITS:
                    raise ValueError("malformed number at position %d" % i)
                while k < n and s[k] in _DIGITS:
                    k += 1
                j = k
                is_float = True
            text = s[i:j]
            tokens.append(("num", float(text) if is_float else int(text)))
            i = j
            continue
        two = s[i:i + 2]
        if two == "**" or two == "//":
            tokens.append(("op", two))
            i += 2
            continue
        if ch in "+-*/%()":
            tokens.append(("op", ch))
            i += 1
            continue
        raise ValueError("unexpected character %r at position %d" % (ch, i))
    return tokens


def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("expression must be a string")
    tokens = _tokenize(s)
    if not tokens:
        raise ValueError("empty expression")
    pos = [0]
    n = len(tokens)

    def peek_op():
        if pos[0] < n:
            kind, val = tokens[pos[0]]
            if kind == "op":
                return val
        return None

    def parse_expr():
        value = parse_term()
        while True:
            op = peek_op()
            if op == "+":
                pos[0] += 1
                value = value + parse_term()
            elif op == "-":
                pos[0] += 1
                value = value - parse_term()
            else:
                return value

    def parse_term():
        value = parse_factor()
        while True:
            op = peek_op()
            if op == "*":
                pos[0] += 1
                value = value * parse_factor()
            elif op == "/":
                pos[0] += 1
                value = value / parse_factor()
            elif op == "//":
                pos[0] += 1
                value = value // parse_factor()
            elif op == "%":
                pos[0] += 1
                value = value % parse_factor()
            else:
                return value

    def parse_factor():
        op = peek_op()
        if op == "+":
            pos[0] += 1
            return +parse_factor()
        if op == "-":
            pos[0] += 1
            return -parse_factor()
        return parse_power()

    def parse_power():
        base = parse_atom()
        if peek_op() == "**":
            pos[0] += 1
            exponent = parse_factor()
            return base ** exponent
        return base

    def parse_atom():
        if pos[0] >= n:
            raise ValueError("unexpected end of expression")
        kind, val = tokens[pos[0]]
        if kind == "num":
            pos[0] += 1
            return val
        if val == "(":
            pos[0] += 1
            value = parse_expr()
            if peek_op() != ")":
                raise ValueError("expected ')'")
            pos[0] += 1
            return value
        raise ValueError("unexpected token %r" % (val,))

    result = parse_expr()
    if pos[0] != n:
        raise ValueError("unexpected token %r" % (tokens[pos[0]][1],))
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
