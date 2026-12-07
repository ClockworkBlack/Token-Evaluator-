def eval_expr(s):
    # Tokenize
    tokens = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == ' ':
            i += 1
        elif c.isdigit() and c.isascii():
            j = i
            while j < n and s[j].isdigit() and s[j].isascii():
                j += 1
            if j < n and s[j] == '.':
                j += 1
                if j >= n or not (s[j].isdigit() and s[j].isascii()):
                    raise ValueError("bad number")
                while j < n and s[j].isdigit() and s[j].isascii():
                    j += 1
                tokens.append(('num', float(s[i:j])))
            else:
                tokens.append(('num', int(s[i:j])))
            i = j
        elif s.startswith('**', i):
            tokens.append(('op', '**')); i += 2
        elif s.startswith('//', i):
            tokens.append(('op', '//')); i += 2
        elif c in '+-*/%()':
            tokens.append(('op', c)); i += 1
        else:
            raise ValueError("bad character: " + repr(c))

    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def take():
        t = peek()
        pos[0] += 1
        return t

    def expr():
        v = term()
        while peek() and peek()[0] == 'op' and peek()[1] in ('+', '-'):
            op = take()[1]
            r = term()
            v = v + r if op == '+' else v - r
        return v

    def term():
        v = factor()
        while peek() and peek()[0] == 'op' and peek()[1] in ('*', '/', '//', '%'):
            op = take()[1]
            r = factor()
            if op == '*':
                v = v * r
            elif op == '/':
                v = v / r
            elif op == '//':
                v = v // r
            else:
                v = v % r
        return v

    def factor():
        t = peek()
        if t and t[0] == 'op' and t[1] in ('+', '-'):
            op = take()[1]
            v = factor()
            return v if op == '+' else -v
        return power()

    def power():
        v = atom()
        t = peek()
        if t and t[0] == 'op' and t[1] == '**':
            take()
            v = v ** factor()
        return v

    def atom():
        t = take()
        if t is None:
            raise ValueError("unexpected end")
        if t[0] == 'num':
            return t[1]
        if t[0] == 'op' and t[1] == '(':
            v = expr()
            t2 = take()
            if t2 is None or t2 != ('op', ')'):
                raise ValueError("missing )")
            return v
        raise ValueError("unexpected token: " + repr(t))

    result = expr()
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
