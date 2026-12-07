# H1: 23
# H2: Gus, Dee, Ben, Ana, Fay, Cy, Eli
# H3: computed below
# H4: 187490

def eval_expr(s: str):
    pos = 0
    tokens = []

    # Tokenize
    i = 0
    while i < len(s):
        if s[i].isspace():
            i += 1
        elif s[i].isdigit():
            j = i
            while j < len(s) and s[j].isdigit():
                j += 1
            if j < len(s) and s[j] == '.':
                j += 1
                if j >= len(s) or not s[j].isdigit():
                    raise ValueError("Invalid number")
                while j < len(s) and s[j].isdigit():
                    j += 1
            tokens.append(('NUM', s[i:j]))
            i = j
        elif s[i:i+2] in ('//', '**'):
            tokens.append(('OP', s[i:i+2]))
            i += 2
        elif s[i] in '+-*/%()':
            tokens.append(('OP', s[i]))
            i += 1
        else:
            raise ValueError(f"Unexpected char: {s[i]!r}")

    pos = 0

    def peek():
        return tokens[pos] if pos < len(tokens) else None

    def consume(expected=None):
        nonlocal pos
        t = tokens[pos] if pos < len(tokens) else None
        if t is None:
            raise ValueError("Unexpected end of input")
        if expected and t[1] != expected:
            raise ValueError(f"Expected {expected!r}, got {t[1]!r}")
        pos += 1
        return t

    def parse_expr():
        left = parse_term()
        while True:
            t = peek()
            if t and t[0] == 'OP' and t[1] in ('+', '-'):
                consume()
                right = parse_term()
                if t[1] == '+':
                    left = left + right
                else:
                    left = left - right
            else:
                break
        return left

    def parse_term():
        left = parse_factor()
        while True:
            t = peek()
            if t and t[0] == 'OP' and t[1] in ('*', '/', '//', '%'):
                consume()
                right = parse_factor()
                if t[1] == '*':
                    left = left * right
                elif t[1] == '/':
                    if right == 0:
                        raise ZeroDivisionError("division by zero")
                    left = left / right
                elif t[1] == '//':
                    if right == 0:
                        raise ZeroDivisionError("integer division by zero")
                    left = left // right
                else:
                    if right == 0:
                        raise ZeroDivisionError("modulo by zero")
                    left = left % right
            else:
                break
        return left

    def parse_factor():
        t = peek()
        if t and t[0] == 'OP' and t[1] == '+':
            consume()
            return +parse_factor()
        elif t and t[0] == 'OP' and t[1] == '-':
            consume()
            return -parse_factor()
        return parse_power()

    def parse_power():
        base = parse_atom()
        t = peek()
        if t and t[0] == 'OP' and t[1] == '**':
            consume()
            exp = parse_factor()
            if exp < 0 and isinstance(base, int) and isinstance(exp, int):
                return base ** exp
            return base ** exp
        return base

    def parse_atom():
        t = peek()
        if t is None:
            raise ValueError("Unexpected end of input")
        if t[0] == 'NUM':
            consume()
            v = t[1]
            if '.' in v:
                return float(v)
            return int(v)
        elif t[1] == '(':
            consume('(')
            val = parse_expr()
            consume(')')
            return val
        else:
            raise ValueError(f"Unexpected token: {t[1]!r}")

    result = parse_expr()
    if pos != len(tokens):
        raise ValueError("Unexpected tokens at end")
    return result


ANSWERS = {
    "h1": 23,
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
