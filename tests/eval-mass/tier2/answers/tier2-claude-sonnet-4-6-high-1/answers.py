def eval_expr(s: str):
    def tokenize(src):
        tokens = []
        i = 0
        while i < len(src):
            c = src[i]
            if c == ' ':
                i += 1
            elif c.isdigit():
                j = i + 1
                while j < len(src) and src[j].isdigit():
                    j += 1
                if j < len(src) and src[j] == '.':
                    j += 1
                    k = j
                    while j < len(src) and src[j].isdigit():
                        j += 1
                    if j == k:
                        raise ValueError("Trailing dot")
                tokens.append(src[i:j])
                i = j
            elif c == '.':
                raise ValueError("Leading dot")
            elif c in '+-*/%()':
                if src[i:i+2] == '**':
                    tokens.append('**')
                    i += 2
                elif src[i:i+2] == '//':
                    tokens.append('//')
                    i += 2
                else:
                    tokens.append(c)
                    i += 1
            else:
                raise ValueError(f"Invalid char: {c!r}")
        return tokens

    tokens = tokenize(s)
    if not tokens:
        raise ValueError("Empty expression")
    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def consume():
        t = tokens[pos[0]]
        pos[0] += 1
        return t

    def parse_add():
        left = parse_mul()
        while peek() in ('+', '-'):
            op = consume()
            right = parse_mul()
            left = left + right if op == '+' else left - right
        return left

    def parse_mul():
        left = parse_unary()
        while peek() in ('*', '/', '//', '%'):
            op = consume()
            right = parse_unary()
            if op == '*':
                left = left * right
            elif op == '/':
                left = left / right
            elif op == '//':
                left = left // right
            else:
                left = left % right
        return left

    def parse_unary():
        if peek() == '-':
            consume()
            return -parse_unary()
        if peek() == '+':
            consume()
            return +parse_unary()
        return parse_power()

    def parse_power():
        base = parse_primary()
        if peek() == '**':
            consume()
            return base ** parse_unary()
        return base

    def parse_primary():
        t = peek()
        if t is None:
            raise ValueError("Unexpected end")
        if t == '(':
            consume()
            val = parse_add()
            if peek() != ')':
                raise ValueError("Expected ')'")
            consume()
            return val
        if t[0].isdigit():
            consume()
            return float(t) if '.' in t else int(t)
        raise ValueError(f"Unexpected token: {t!r}")

    result = parse_add()
    if pos[0] != len(tokens):
        raise ValueError("Unexpected tokens at end")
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
