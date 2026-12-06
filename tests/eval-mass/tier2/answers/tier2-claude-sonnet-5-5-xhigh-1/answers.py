def _tokenize(s):
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == ' ':
            i += 1
        elif '0' <= c <= '9':
            j = i
            while j < n and '0' <= s[j] <= '9':
                j += 1
            if j < n and s[j] == '.':
                k = j + 1
                if not (k < n and '0' <= s[k] <= '9'):
                    raise ValueError("malformed number")
                while k < n and '0' <= s[k] <= '9':
                    k += 1
                tokens.append(('num', float(s[i:k])))
                i = k
            else:
                tokens.append(('num', int(s[i:j])))
                i = j
        elif c == '*':
            if i + 1 < n and s[i + 1] == '*':
                tokens.append(('op', '**'))
                i += 2
            else:
                tokens.append(('op', '*'))
                i += 1
        elif c == '/':
            if i + 1 < n and s[i + 1] == '/':
                tokens.append(('op', '//'))
                i += 2
            else:
                tokens.append(('op', '/'))
                i += 1
        elif c in '+-%':
            tokens.append(('op', c))
            i += 1
        elif c == '(':
            tokens.append(('lp', c))
            i += 1
        elif c == ')':
            tokens.append(('rp', c))
            i += 1
        else:
            raise ValueError("unexpected character %r" % c)
    return tokens


_PREC = {'+': 1, '-': 1, '*': 2, '/': 2, '//': 2, '%': 2,
         'u+': 3, 'u-': 3, '**': 4}


def _apply(vals, op):
    if op == 'u+':
        return
    if op == 'u-':
        vals.append(-vals.pop())
        return
    b = vals.pop()
    a = vals.pop()
    if op == '+':
        r = a + b
    elif op == '-':
        r = a - b
    elif op == '*':
        r = a * b
    elif op == '/':
        r = a / b
    elif op == '//':
        r = a // b
    elif op == '%':
        r = a % b
    else:
        r = a ** b
    if isinstance(r, complex):
        raise ValueError("result is not a real number")
    vals.append(r)


def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("expression must be a string")
    tokens = _tokenize(s)
    vals = []
    ops = []
    expect = True  # expecting an operand (number, unary op, or '(')
    for kind, v in tokens:
        if kind == 'num':
            if not expect:
                raise ValueError("unexpected number")
            vals.append(v)
            expect = False
        elif kind == 'lp':
            if not expect:
                raise ValueError("unexpected '('")
            ops.append('(')
        elif kind == 'rp':
            if expect:
                raise ValueError("unexpected ')'")
            while ops and ops[-1] != '(':
                _apply(vals, ops.pop())
            if not ops:
                raise ValueError("unbalanced parentheses")
            ops.pop()
            expect = False
        else:
            if expect:
                if v in ('+', '-'):
                    ops.append('u' + v)
                else:
                    raise ValueError("unexpected operator")
            else:
                p = _PREC[v]
                right_assoc = (v == '**')
                while ops and ops[-1] != '(':
                    tp = _PREC[ops[-1]]
                    if (tp > p) if right_assoc else (tp >= p):
                        _apply(vals, ops.pop())
                    else:
                        break
                ops.append(v)
                expect = True
    if expect:
        raise ValueError("incomplete expression")
    while ops:
        op = ops.pop()
        if op == '(':
            raise ValueError("unbalanced parentheses")
        _apply(vals, op)
    if len(vals) != 1:
        raise ValueError("malformed expression")
    return vals[0]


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
