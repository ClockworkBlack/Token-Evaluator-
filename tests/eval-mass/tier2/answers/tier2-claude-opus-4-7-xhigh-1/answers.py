def eval_expr(s):
    tokens = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == ' ':
            i += 1
        elif c.isdigit():
            j = i
            while j < n and s[j].isdigit():
                j += 1
            if j < n and s[j] == '.':
                j += 1
                k = j
                while j < n and s[j].isdigit():
                    j += 1
                if j == k:
                    raise ValueError("trailing dot")
                tokens.append(('N', float(s[i:j])))
            else:
                tokens.append(('N', int(s[i:j])))
            i = j
        elif c == '.':
            raise ValueError("leading dot")
        elif c == '*' and i + 1 < n and s[i+1] == '*':
            tokens.append(('O', '**'))
            i += 2
        elif c == '/' and i + 1 < n and s[i+1] == '/':
            tokens.append(('O', '//'))
            i += 2
        elif c in '+-*/%':
            tokens.append(('O', c))
            i += 1
        elif c == '(':
            tokens.append(('L', None))
            i += 1
        elif c == ')':
            tokens.append(('R', None))
            i += 1
        else:
            raise ValueError("bad char")

    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else (None, None)

    def eat():
        pos[0] += 1

    def p_expr():
        v = p_term()
        while True:
            t, x = peek()
            if t == 'O' and x in ('+', '-'):
                eat()
                r = p_term()
                v = v + r if x == '+' else v - r
            else:
                return v

    def p_term():
        v = p_factor()
        while True:
            t, x = peek()
            if t == 'O' and x in ('*', '/', '//', '%'):
                eat()
                r = p_factor()
                if x == '*':
                    v = v * r
                elif x == '/':
                    v = v / r
                elif x == '//':
                    v = v // r
                else:
                    v = v % r
            else:
                return v

    def p_factor():
        t, x = peek()
        if t == 'O' and x in ('+', '-'):
            eat()
            v = p_factor()
            return -v if x == '-' else +v
        return p_power()

    def p_power():
        v = p_atom()
        t, x = peek()
        if t == 'O' and x == '**':
            eat()
            e = p_factor()
            v = v ** e
        return v

    def p_atom():
        t, x = peek()
        if t == 'N':
            eat()
            return x
        if t == 'L':
            eat()
            v = p_expr()
            t2, _ = peek()
            if t2 != 'R':
                raise ValueError("missing )")
            eat()
            return v
        raise ValueError("unexpected token")

    if not tokens:
        raise ValueError("empty")
    result = p_expr()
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
