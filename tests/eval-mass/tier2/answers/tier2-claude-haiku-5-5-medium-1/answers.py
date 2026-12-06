def _tokenize(s):
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == ' ' or c == '\t':
            i += 1
        elif s.startswith('**', i):
            tokens.append('**')
            i += 2
        elif s.startswith('//', i):
            tokens.append('//')
            i += 2
        elif c in '+-*/%()':
            tokens.append(c)
            i += 1
        elif '0' <= c <= '9':
            j = i
            while j < n and '0' <= s[j] <= '9':
                j += 1
            if j < n and s[j] == '.':
                k = j + 1
                while k < n and '0' <= s[k] <= '9':
                    k += 1
                if k == j + 1:
                    raise ValueError("number must have digits after '.'")
                tokens.append(('num', float(s[i:k])))
                i = k
            else:
                tokens.append(('num', int(s[i:j])))
                i = j
        else:
            raise ValueError("unexpected character: %r" % c)
    return tokens


def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("expression must be a string")
    tokens = _tokenize(s)
    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def take():
        tok = peek()
        pos[0] += 1
        return tok

    def parse_expr():
        value = parse_term()
        while peek() in ('+', '-'):
            op = take()
            right = parse_term()
            value = value + right if op == '+' else value - right
        return value

    def parse_term():
        value = parse_factor()
        while peek() in ('*', '/', '//', '%'):
            op = take()
            right = parse_factor()
            if op == '*':
                value = value * right
            elif op == '/':
                value = value / right
            elif op == '//':
                value = value // right
            else:
                value = value % right
        return value

    def parse_factor():
        tok = peek()
        if tok in ('+', '-'):
            take()
            v = parse_factor()
            return -v if tok == '-' else +v
        return parse_power()

    def parse_power():
        base = parse_atom()
        if peek() == '**':
            take()
            exp = parse_factor()
            result = base ** exp
            if isinstance(result, complex):
                raise ValueError("result is not a real number")
            return result
        return base

    def parse_atom():
        tok = take()
        if tok is None:
            raise ValueError("unexpected end of expression")
        if isinstance(tok, tuple):
            return tok[1]
        if tok == '(':
            v = parse_expr()
            if take() != ')':
                raise ValueError("missing ')'")
            return v
        raise ValueError("unexpected token: %r" % (tok,))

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
