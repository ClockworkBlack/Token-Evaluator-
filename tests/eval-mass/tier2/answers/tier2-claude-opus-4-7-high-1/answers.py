def eval_expr(s):
    tokens = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == ' ':
            i += 1
            continue
        if c.isascii() and c.isdigit():
            j = i
            while j < n and s[j].isascii() and s[j].isdigit():
                j += 1
            if j < n and s[j] == '.':
                j += 1
                k = j
                while j < n and s[j].isascii() and s[j].isdigit():
                    j += 1
                if j == k:
                    raise ValueError("bad number")
                tokens.append(('N', float(s[i:j])))
            else:
                tokens.append(('N', int(s[i:j])))
            i = j
        elif c == '*' and i + 1 < n and s[i+1] == '*':
            tokens.append(('O', '**'))
            i += 2
        elif c == '/' and i + 1 < n and s[i+1] == '/':
            tokens.append(('O', '//'))
            i += 2
        elif c in '+-*/%()':
            tokens.append(('O', c))
            i += 1
        else:
            raise ValueError("bad char")

    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def advance():
        pos[0] += 1

    def parse_expr():
        left = parse_mul()
        while True:
            t = peek()
            if t and t[0] == 'O' and t[1] in ('+', '-'):
                op = t[1]; advance()
                right = parse_mul()
                left = left + right if op == '+' else left - right
            else:
                return left

    def parse_mul():
        left = parse_unary()
        while True:
            t = peek()
            if t and t[0] == 'O' and t[1] in ('*', '/', '//', '%'):
                op = t[1]; advance()
                right = parse_unary()
                if op == '*':
                    left = left * right
                elif op == '/':
                    left = left / right
                elif op == '//':
                    left = left // right
                else:
                    left = left % right
            else:
                return left

    def parse_unary():
        t = peek()
        if t and t[0] == 'O' and t[1] in ('+', '-'):
            op = t[1]; advance()
            val = parse_unary()
            return val if op == '+' else -val
        return parse_power()

    def parse_power():
        base = parse_atom()
        t = peek()
        if t and t == ('O', '**'):
            advance()
            exp = parse_unary()
            return base ** exp
        return base

    def parse_atom():
        t = peek()
        if t is None:
            raise ValueError("unexpected end")
        if t[0] == 'N':
            advance()
            return t[1]
        if t == ('O', '('):
            advance()
            val = parse_expr()
            t2 = peek()
            if t2 != ('O', ')'):
                raise ValueError("expected )")
            advance()
            return val
        raise ValueError("unexpected token")

    if not tokens:
        raise ValueError("empty")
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
