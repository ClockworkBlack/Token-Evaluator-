def eval_expr(s: str):
    def tokenize(s):
        tokens = []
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
                        raise ValueError("Invalid number format")
                    while j < len(s) and s[j].isdigit():
                        j += 1
                tokens.append(s[i:j])
                i = j
            elif s[i:i+2] in ('//', '**'):
                tokens.append(s[i:i+2])
                i += 2
            elif s[i] in '+-*/%()':
                tokens.append(s[i])
                i += 1
            else:
                raise ValueError(f"Invalid character: {s[i]!r}")
        return tokens

    tokens = tokenize(s)
    if not tokens:
        raise ValueError("Empty expression")
    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def consume():
        tok = tokens[pos[0]]
        pos[0] += 1
        return tok

    def parse_sum():
        left = parse_term()
        while peek() in ('+', '-'):
            op = consume()
            right = parse_term()
            left = left + right if op == '+' else left - right
        return left

    def parse_term():
        left = parse_factor()
        while peek() in ('*', '/', '//', '%'):
            op = consume()
            right = parse_factor()
            if op == '*':
                left = left * right
            elif op == '/':
                left = left / right
            elif op == '//':
                left = left // right
            else:
                left = left % right
        return left

    def parse_factor():
        if peek() == '+':
            consume()
            return +parse_factor()
        elif peek() == '-':
            consume()
            return -parse_factor()
        return parse_power()

    def parse_power():
        base = parse_atom()
        if peek() == '**':
            consume()
            exp = parse_factor()
            return base ** exp
        return base

    def parse_atom():
        tok = peek()
        if tok is None:
            raise ValueError("Unexpected end of expression")
        if tok == '(':
            consume()
            val = parse_sum()
            if peek() != ')':
                raise ValueError("Missing closing parenthesis")
            consume()
            return val
        if tok[0].isdigit():
            consume()
            return float(tok) if '.' in tok else int(tok)
        raise ValueError(f"Unexpected token: {tok!r}")

    result = parse_sum()
    if pos[0] != len(tokens):
        raise ValueError(f"Unexpected token: {tokens[pos[0]]!r}")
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
