def eval_expr(s):
    tokens = _tokenize(s)
    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def advance():
        tok = tokens[pos[0]]
        pos[0] += 1
        return tok

    def parse_expr():
        val = parse_term()
        while peek() in ('+', '-'):
            op = advance()
            rhs = parse_term()
            val = val + rhs if op == '+' else val - rhs
        return val

    def parse_term():
        val = parse_factor()
        while peek() in ('*', '/', '//', '%'):
            op = advance()
            rhs = parse_factor()
            if op == '*':
                val = val * rhs
            elif op == '/':
                val = val / rhs
            elif op == '//':
                val = val // rhs
            else:
                val = val % rhs
        return val

    def parse_factor():
        if peek() in ('+', '-'):
            op = advance()
            val = parse_factor()
            return val if op == '+' else -val
        return parse_power()

    def parse_power():
        base = parse_atom()
        if peek() == '**':
            advance()
            exp = parse_factor()
            return base ** exp
        return base

    def parse_atom():
        tok = peek()
        if tok is None:
            raise ValueError("unexpected end of input")
        if tok == '(':
            advance()
            val = parse_expr()
            if peek() != ')':
                raise ValueError("expected closing parenthesis")
            advance()
            return val
        if tok in ('+', '-', '*', '/', '//', '%', '**', ')'):
            raise ValueError(f"unexpected token {tok!r}")
        advance()
        return _parse_number(tok)

    result = parse_expr()
    if pos[0] != len(tokens):
        raise ValueError("unexpected trailing input")
    return result


def _parse_number(tok):
    if '.' in tok:
        return float(tok)
    return int(tok)


def _tokenize(s):
    tokens = []
    i, n = 0, len(s)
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
                j += 1
                k = j
                while j < n and s[j].isdigit():
                    j += 1
                if j == k:
                    raise ValueError("number has trailing dot with no digits")
            tokens.append(s[i:j])
            i = j
            continue
        if c == '.':
            raise ValueError("number cannot start with a dot")
        if c == '*':
            if i + 1 < n and s[i + 1] == '*':
                tokens.append('**')
                i += 2
            else:
                tokens.append('*')
                i += 1
            continue
        if c == '/':
            if i + 1 < n and s[i + 1] == '/':
                tokens.append('//')
                i += 2
            else:
                tokens.append('/')
                i += 1
            continue
        if c in '+-%()':
            tokens.append(c)
            i += 1
            continue
        raise ValueError(f"invalid character: {c!r}")
    return tokens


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
