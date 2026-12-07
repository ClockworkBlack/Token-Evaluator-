def _tokenize(s):
    tokens = []
    i = 0
    n = len(s)
    digits = "0123456789"
    while i < n:
        c = s[i]
        if c == ' ':
            i += 1
            continue
        if c in digits:
            j = i
            while j < n and s[j] in digits:
                j += 1
            if j < n and s[j] == '.':
                j += 1
                if j >= n or s[j] not in digits:
                    raise ValueError("bad number")
                while j < n and s[j] in digits:
                    j += 1
                tokens.append(float(s[i:j]))
            else:
                tokens.append(int(s[i:j]))
            i = j
            continue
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
        raise ValueError("bad char: %r" % c)
    return tokens


def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("expression must be a string")
    tokens = _tokenize(s)
    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def advance():
        t = tokens[pos[0]]
        pos[0] += 1
        return t

    def parse_expr():
        val = parse_term()
        while peek() in ('+', '-'):
            op = advance()
            r = parse_term()
            val = val + r if op == '+' else val - r
        return val

    def parse_term():
        val = parse_unary()
        while peek() in ('*', '/', '//', '%'):
            op = advance()
            r = parse_unary()
            if op == '*':
                val = val * r
            elif op == '/':
                val = val / r
            elif op == '//':
                val = val // r
            else:
                val = val % r
        return val

    def parse_unary():
        t = peek()
        if t == '+':
            advance()
            return parse_unary()
        if t == '-':
            advance()
            return -parse_unary()
        return parse_power()

    def parse_power():
        val = parse_atom()
        if peek() == '**':
            advance()
            r = parse_unary()
            val = val ** r
        return val

    def parse_atom():
        t = peek()
        if t == '(':
            advance()
            val = parse_expr()
            if peek() != ')':
                raise ValueError("expected )")
            advance()
            return val
        if isinstance(t, (int, float)) and not isinstance(t, bool):
            advance()
            return t
        raise ValueError("unexpected token: %r" % (t,))

    result = parse_expr()
    if pos[0] != len(tokens):
        raise ValueError("trailing tokens")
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
