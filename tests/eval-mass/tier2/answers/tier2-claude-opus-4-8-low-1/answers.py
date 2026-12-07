def eval_expr(s):
    # Tokenizer
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == ' ':
            i += 1
            continue
        if ch.isdigit():
            j = i
            while j < n and s[j].isdigit():
                j += 1
            if j < n and s[j] == '.':
                j += 1
                if not (j < n and s[j].isdigit()):
                    raise ValueError("bad number")
                while j < n and s[j].isdigit():
                    j += 1
                num = float(s[i:j])
            else:
                num = int(s[i:j])
            tokens.append(('num', num))
            i = j
            continue
        if ch == '*':
            if i + 1 < n and s[i+1] == '*':
                tokens.append(('op', '**'))
                i += 2
            else:
                tokens.append(('op', '*'))
                i += 1
            continue
        if ch == '/':
            if i + 1 < n and s[i+1] == '/':
                tokens.append(('op', '//'))
                i += 2
            else:
                tokens.append(('op', '/'))
                i += 1
            continue
        if ch in '+-%':
            tokens.append(('op', ch))
            i += 1
            continue
        if ch == '(':
            tokens.append(('lp', '('))
            i += 1
            continue
        if ch == ')':
            tokens.append(('rp', ')'))
            i += 1
            continue
        raise ValueError("bad char: " + ch)

    pos = [0]

    def peek():
        if pos[0] < len(tokens):
            return tokens[pos[0]]
        return (None, None)

    def advance():
        t = tokens[pos[0]]
        pos[0] += 1
        return t

    # Grammar:
    # expr := add
    # add := mul (('+'|'-') mul)*
    # mul := unary (('*'|'/'|'//'|'%') unary)*
    # unary := ('+'|'-') unary | power
    # power := atom ('**' unary)?
    # atom := num | '(' expr ')'

    def parse_expr():
        return parse_add()

    def parse_add():
        left = parse_mul()
        while True:
            typ, val = peek()
            if typ == 'op' and val in ('+', '-'):
                advance()
                right = parse_mul()
                if val == '+':
                    left = left + right
                else:
                    left = left - right
            else:
                break
        return left

    def parse_mul():
        left = parse_unary()
        while True:
            typ, val = peek()
            if typ == 'op' and val in ('*', '/', '//', '%'):
                advance()
                right = parse_unary()
                if val == '*':
                    left = left * right
                elif val == '/':
                    left = left / right
                elif val == '//':
                    left = left // right
                else:
                    left = left % right
            else:
                break
        return left

    def parse_unary():
        typ, val = peek()
        if typ == 'op' and val in ('+', '-'):
            advance()
            operand = parse_unary()
            return +operand if val == '+' else -operand
        return parse_power()

    def parse_power():
        base = parse_atom()
        typ, val = peek()
        if typ == 'op' and val == '**':
            advance()
            exp = parse_unary()
            return base ** exp
        return base

    def parse_atom():
        typ, val = peek()
        if typ == 'num':
            advance()
            return val
        if typ == 'lp':
            advance()
            v = parse_expr()
            t2, _ = peek()
            if t2 != 'rp':
                raise ValueError("missing )")
            advance()
            return v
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
