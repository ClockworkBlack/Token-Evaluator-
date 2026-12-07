def eval_expr(s):
    # ---- Tokenize ----
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == ' ':
            i += 1
            continue
        if '0' <= ch <= '9':
            j = i
            while j < n and '0' <= s[j] <= '9':
                j += 1
            if j < n and s[j] == '.':
                j += 1
                if j >= n or not ('0' <= s[j] <= '9'):
                    raise ValueError("malformed number")
                while j < n and '0' <= s[j] <= '9':
                    j += 1
                tokens.append(('num', float(s[i:j])))
            else:
                tokens.append(('num', int(s[i:j])))
            i = j
            continue
        if ch == '.':
            raise ValueError("unexpected '.'")
        if ch == '*':
            if i + 1 < n and s[i + 1] == '*':
                tokens.append(('op', '**')); i += 2
            else:
                tokens.append(('op', '*')); i += 1
            continue
        if ch == '/':
            if i + 1 < n and s[i + 1] == '/':
                tokens.append(('op', '//')); i += 2
            else:
                tokens.append(('op', '/')); i += 1
            continue
        if ch in '+-%':
            tokens.append(('op', ch)); i += 1
            continue
        if ch == '(':
            tokens.append(('lpar', '(')); i += 1
            continue
        if ch == ')':
            tokens.append(('rpar', ')')); i += 1
            continue
        raise ValueError("invalid character: %r" % ch)

    if not tokens:
        raise ValueError("empty expression")

    # ---- Parse (recursive descent, Python precedence) ----
    pos = 0

    def peek():
        return tokens[pos] if pos < len(tokens) else None

    def advance():
        nonlocal pos
        tok = tokens[pos]
        pos += 1
        return tok

    def parse_expr():
        return parse_additive()

    def parse_additive():
        val = parse_multiplicative()
        while True:
            t = peek()
            if t is not None and t[0] == 'op' and t[1] in ('+', '-'):
                advance()
                rhs = parse_multiplicative()
                val = val + rhs if t[1] == '+' else val - rhs
            else:
                return val

    def parse_multiplicative():
        val = parse_unary()
        while True:
            t = peek()
            if t is not None and t[0] == 'op' and t[1] in ('*', '/', '//', '%'):
                advance()
                rhs = parse_unary()
                op = t[1]
                if op == '*':
                    val = val * rhs
                elif op == '/':
                    val = val / rhs
                elif op == '//':
                    val = val // rhs
                else:
                    val = val % rhs
            else:
                return val

    def parse_unary():
        t = peek()
        if t is not None and t[0] == 'op' and t[1] in ('+', '-'):
            advance()
            operand = parse_unary()
            return -operand if t[1] == '-' else +operand
        return parse_power()

    def parse_power():
        base = parse_primary()
        t = peek()
        if t is not None and t[0] == 'op' and t[1] == '**':
            advance()
            exp = parse_unary()
            return base ** exp
        return base

    def parse_primary():
        t = peek()
        if t is None:
            raise ValueError("unexpected end of input")
        if t[0] == 'num':
            advance()
            return t[1]
        if t[0] == 'lpar':
            advance()
            val = parse_expr()
            t2 = peek()
            if t2 is None or t2[0] != 'rpar':
                raise ValueError("expected ')'")
            advance()
            return val
        raise ValueError("unexpected token: %r" % (t,))

    result = parse_expr()
    if pos != len(tokens):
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
