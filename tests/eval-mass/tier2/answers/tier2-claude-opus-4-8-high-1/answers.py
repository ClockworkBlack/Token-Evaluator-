def eval_expr(s):
    DIGITS = "0123456789"
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == ' ':
            i += 1
            continue
        if c in DIGITS:
            j = i
            while j < n and s[j] in DIGITS:
                j += 1
            if j < n and s[j] == '.':
                j += 1
                if j >= n or s[j] not in DIGITS:
                    raise ValueError("malformed number")
                while j < n and s[j] in DIGITS:
                    j += 1
                tokens.append(('num', float(s[i:j])))
            else:
                tokens.append(('num', int(s[i:j])))
            i = j
            continue
        two = s[i:i + 2]
        if two in ('//', '**'):
            tokens.append(('op', two))
            i += 2
            continue
        if c in '+-*/%()':
            tokens.append(('op', c))
            i += 1
            continue
        raise ValueError("invalid character")

    pos = 0

    def peek():
        return tokens[pos] if pos < len(tokens) else None

    def advance():
        nonlocal pos
        tok = tokens[pos]
        pos += 1
        return tok

    def expect_op(o):
        nonlocal pos
        t = peek()
        if t is None or t != ('op', o):
            raise ValueError("expected " + o)
        pos += 1

    def parse_expr():
        val = parse_term()
        while True:
            t = peek()
            if t is not None and t[0] == 'op' and t[1] in ('+', '-'):
                advance()
                rhs = parse_term()
                val = val + rhs if t[1] == '+' else val - rhs
            else:
                break
        return val

    def parse_term():
        val = parse_factor()
        while True:
            t = peek()
            if t is not None and t[0] == 'op' and t[1] in ('*', '/', '//', '%'):
                advance()
                rhs = parse_factor()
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
                break
        return val

    def parse_factor():
        t = peek()
        if t is not None and t[0] == 'op' and t[1] in ('+', '-'):
            advance()
            operand = parse_factor()
            return -operand if t[1] == '-' else +operand
        return parse_power()

    def parse_power():
        base = parse_atom()
        t = peek()
        if t is not None and t[0] == 'op' and t[1] == '**':
            advance()
            exp = parse_factor()
            return base ** exp
        return base

    def parse_atom():
        t = peek()
        if t is None:
            raise ValueError("unexpected end")
        if t[0] == 'num':
            advance()
            return t[1]
        if t == ('op', '('):
            advance()
            val = parse_expr()
            expect_op(')')
            return val
        raise ValueError("unexpected token")

    if not tokens:
        raise ValueError("empty")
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
