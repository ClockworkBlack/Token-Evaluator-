def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("not a string")
    toks = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == ' ':
            i += 1
        elif c.isdigit() and c.isascii():
            j = i
            while j < n and s[j].isascii() and s[j].isdigit():
                j += 1
            if j < n and s[j] == '.':
                k = j + 1
                while k < n and s[k].isascii() and s[k].isdigit():
                    k += 1
                if k == j + 1:
                    raise ValueError("bad number")
                toks.append(('num', float(s[i:k])))
                j = k
            else:
                toks.append(('num', int(s[i:j])))
            if j < n and (s[j] == '.' or (s[j].isascii() and s[j].isdigit())):
                raise ValueError("bad number")
            i = j
        elif s.startswith('**', i):
            toks.append(('op', '**')); i += 2
        elif s.startswith('//', i):
            toks.append(('op', '//')); i += 2
        elif c in '+-*/%()':
            toks.append(('op', c)); i += 1
        else:
            raise ValueError("bad char")
    pos = [0]

    def peek():
        return toks[pos[0]] if pos[0] < len(toks) else (None, None)

    def take():
        t = peek()
        pos[0] += 1
        return t

    def expr():
        v = term()
        while peek() in (('op', '+'), ('op', '-')):
            op = take()[1]
            r = term()
            v = v + r if op == '+' else v - r
        return v

    def term():
        v = unary()
        while peek()[0] == 'op' and peek()[1] in ('*', '/', '//', '%'):
            op = take()[1]
            r = unary()
            if op == '*':
                v = v * r
            elif op == '/':
                v = v / r
            elif op == '//':
                v = v // r
            else:
                v = v % r
        return v

    def unary():
        t = peek()
        if t == ('op', '-'):
            take(); return -unary()
        if t == ('op', '+'):
            take(); return +unary()
        return power()

    def power():
        b = atom()
        if peek() == ('op', '**'):
            take()
            e = unary()
            return b ** e
        return b

    def atom():
        t = take()
        if t[0] == 'num':
            return t[1]
        if t == ('op', '('):
            v = expr()
            if take() != ('op', ')'):
                raise ValueError("missing )")
            return v
        raise ValueError("unexpected token")

    if not toks:
        raise ValueError("empty")
    v = expr()
    if pos[0] != len(toks):
        raise ValueError("trailing tokens")
    return v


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
