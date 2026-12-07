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
                    raise ValueError("bad number")
                while j < len(s) and s[j].isdigit():
                    j += 1
                tokens.append(('num', float(s[i:j])))
            else:
                tokens.append(('num', int(s[i:j])))
            i = j
        elif c in '+-*/%()':
            if c == '*' and i + 1 < len(s) and s[i + 1] == '*':
                tokens.append(('op', '**')); i += 2
            elif c == '/' and i + 1 < len(s) and s[i + 1] == '/':
                tokens.append(('op', '//')); i += 2
            else:
                tokens.append(('op', c)); i += 1
        else:
            raise ValueError("bad char")

    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else (None, None)

    def consume():
        t = tokens[pos[0]]; pos[0] += 1; return t

    def parse_expr():
        return parse_add()

    def parse_add():
        left = parse_mul()
        while peek() == ('op', '+') or peek() == ('op', '-'):
            op = consume()[1]
            right = parse_mul()
            left = left + right if op == '+' else left - right
        return left

    def parse_mul():
        left = parse_unary()
        while peek()[0] == 'op' and peek()[1] in ('*', '/', '//', '%'):
            op = consume()[1]
            right = parse_unary()
            if op == '*':
                left = left * right
            elif op == '/':
                if right == 0:
                    raise ZeroDivisionError("division by zero")
                left = left / right
            elif op == '//':
                if right == 0:
                    raise ZeroDivisionError("division by zero")
                left = left // right
            else:
                if right == 0:
                    raise ZeroDivisionError("modulo by zero")
                left = left % right
        return left

    def parse_unary():
        if peek() == ('op', '+'):
            consume(); return parse_unary()
        if peek() == ('op', '-'):
            consume(); return -parse_unary()
        return parse_power()

    def parse_power():
        base = parse_atom()
        if peek() == ('op', '**'):
            consume()
            exp = parse_unary()
            return base ** exp
        return base

    def parse_atom():
        t = peek()
        if t[0] == 'num':
            consume(); return t[1]
        if t == ('op', '('):
            consume()
            val = parse_expr()
            if peek() != ('op', ')'):
                raise ValueError("missing )")
            consume()
            return val
        raise ValueError("unexpected token")

    if not tokens:
        raise ValueError("empty expression")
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
