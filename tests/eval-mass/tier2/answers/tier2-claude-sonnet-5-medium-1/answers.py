def eval_expr(s):
    def tokenize(s):
        tokens = []
        i = 0
        n = len(s)
        while i < n:
            c = s[i]
            if c == ' ':
                i += 1
                continue
            if c.isdigit():
                j = i
                while j < n and s[j].isdigit():
                    j += 1
                if j < n and s[j] == '.':
                    j += 1
                    k = j
                    while j < n and s[j].isdigit():
                        j += 1
                    if j == k:
                        raise ValueError("bad number")
                    tokens.append(float(s[i:j]))
                else:
                    tokens.append(int(s[i:j]))
                i = j
                continue
            if c == '*' and i + 1 < n and s[i + 1] == '*':
                tokens.append('**')
                i += 2
                continue
            if c == '/' and i + 1 < n and s[i + 1] == '/':
                tokens.append('//')
                i += 2
                continue
            if c in '+-*/%()':
                tokens.append(c)
                i += 1
                continue
            raise ValueError("bad character: " + c)
        return tokens

    tokens = tokenize(s)
    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def advance():
        t = peek()
        pos[0] += 1
        return t

    def parse_expr():
        val = parse_term()
        while peek() in ('+', '-'):
            op = advance()
            rhs = parse_term()
            val = val + rhs if op == '+' else val - rhs
        return val

    def parse_term():
        val = parse_factor()
        while peek() in ('*', '/', '//', '%'):
            op = advance()
            rhs = parse_factor()
            if op == '*':
                val = val * rhs
            elif op == '/':
                if rhs == 0:
                    raise ZeroDivisionError("division by zero")
                val = val / rhs
            elif op == '//':
                if rhs == 0:
                    raise ZeroDivisionError("floor division by zero")
                val = val // rhs
            elif op == '%':
                if rhs == 0:
                    raise ZeroDivisionError("modulo by zero")
                val = val % rhs
        return val

    def parse_factor():
        if peek() in ('+', '-'):
            op = advance()
            v = parse_factor()
            return v if op == '+' else -v
        return parse_power()

    def parse_power():
        base = parse_atom()
        if peek() == '**':
            advance()
            exp = parse_factor()
            return base ** exp
        return base

    def parse_atom():
        t = peek()
        if t == '(':
            advance()
            v = parse_expr()
            if peek() != ')':
                raise ValueError("expected )")
            advance()
            return v
        if isinstance(t, (int, float)):
            advance()
            return t
        raise ValueError("unexpected token")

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
