def _tokenize(s):
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == ' ':
            i += 1
            continue
        if c.isdigit():
            j = i
            while j < n and s[j].isdigit():
                j += 1
            if j < n and s[j] == '.':
                k = j + 1
                if k >= n or not s[k].isdigit():
                    raise ValueError("malformed number")
                while k < n and s[k].isdigit():
                    k += 1
                tokens.append(float(s[i:k]))
                i = k
            else:
                tokens.append(int(s[i:j]))
                i = j
            continue
        if c == '.':
            raise ValueError("malformed number")
        if s[i:i + 2] == '**':
            tokens.append('**')
            i += 2
            continue
        if s[i:i + 2] == '//':
            tokens.append('//')
            i += 2
            continue
        if c in '+-*/%()':
            tokens.append(c)
            i += 1
            continue
        raise ValueError(f"invalid character: {c!r}")
    return tokens


def eval_expr(s):
    tokens = _tokenize(s)
    if not tokens:
        raise ValueError("empty expression")
    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def advance():
        tok = tokens[pos[0]]
        pos[0] += 1
        return tok

    def parse_expr():
        value = parse_term()
        while peek() in ('+', '-'):
            op = advance()
            rhs = parse_term()
            value = value + rhs if op == '+' else value - rhs
        return value

    def parse_term():
        value = parse_factor()
        while peek() in ('*', '/', '//', '%'):
            op = advance()
            rhs = parse_factor()
            if op == '*':
                value = value * rhs
            elif op == '/':
                value = value / rhs
            elif op == '//':
                value = value // rhs
            else:
                value = value % rhs
        return value

    def parse_factor():
        if peek() in ('+', '-'):
            op = advance()
            value = parse_factor()
            return value if op == '+' else -value
        return parse_power()

    def parse_power():
        base = parse_atom()
        if peek() == '**':
            advance()
            exponent = parse_factor()
            return base ** exponent
        return base

    def parse_atom():
        tok = peek()
        if tok == '(':
            advance()
            value = parse_expr()
            if peek() != ')':
                raise ValueError("expected ')'")
            advance()
            return value
        if isinstance(tok, (int, float)):
            advance()
            return tok
        raise ValueError(f"unexpected token: {tok!r}")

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
