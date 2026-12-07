def eval_expr(s):
    tokens = []
    i = 0
    while i < len(s):
        c = s[i]
        if c == ' ':
            i += 1
        elif c.isdigit():
            j = i
            while j < len(s) and s[j].isdigit():
                j += 1
            if j < len(s) and s[j] == '.':
                j += 1
                if j >= len(s) or not s[j].isdigit():
                    raise ValueError("trailing dot")
                while j < len(s) and s[j].isdigit():
                    j += 1
                tokens.append(('num', float(s[i:j])))
            else:
                tokens.append(('num', int(s[i:j])))
            i = j
        elif c == '.':
            raise ValueError("leading dot")
        elif c in '+-*/%()':
            if c == '*' and i + 1 < len(s) and s[i+1] == '*':
                tokens.append(('op', '**')); i += 2
            elif c == '/' and i + 1 < len(s) and s[i+1] == '/':
                tokens.append(('op', '//')); i += 2
            elif c in '()':
                tokens.append((c, c)); i += 1
            else:
                tokens.append(('op', c)); i += 1
        else:
            raise ValueError("bad char")

    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else (None, None)

    def advance():
        t = tokens[pos[0]]; pos[0] += 1; return t

    def parse_expr():
        left = parse_term()
        while True:
            t, v = peek()
            if t == 'op' and v in ('+', '-'):
                advance()
                right = parse_term()
                left = left + right if v == '+' else left - right
            else:
                return left

    def parse_term():
        left = parse_unary()
        while True:
            t, v = peek()
            if t == 'op' and v in ('*', '/', '//', '%'):
                advance()
                right = parse_unary()
                if v == '*':
                    left = left * right
                elif v == '/':
                    if right == 0:
                        raise ZeroDivisionError("division by zero")
                    left = left / right
                elif v == '//':
                    if right == 0:
                        raise ZeroDivisionError("integer division by zero")
                    left = left // right
                else:
                    if right == 0:
                        raise ZeroDivisionError("modulo by zero")
                    left = left % right
            else:
                return left

    def parse_unary():
        t, v = peek()
        if t == 'op' and v in ('+', '-'):
            advance()
            x = parse_unary()
            return x if v == '+' else -x
        return parse_power()

    def parse_power():
        base = parse_atom()
        t, v = peek()
        if t == 'op' and v == '**':
            advance()
            exp = parse_unary()
            return base ** exp
        return base

    def parse_atom():
        t, v = peek()
        if t == 'num':
            advance(); return v
        if t == '(':
            advance()
            x = parse_expr()
            t2, _ = peek()
            if t2 != ')':
                raise ValueError("expected )")
            advance()
            return x
        raise ValueError("expected atom")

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
