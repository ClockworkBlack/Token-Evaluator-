def eval_expr(s: str):
    tokens = []
    i, n = 0, len(s)
    while i < n:
        if s[i].isspace():
            i += 1
        elif s[i:i+2] == '**':
            tokens.append('**')
            i += 2
        elif s[i:i+2] == '//':
            tokens.append('//')
            i += 2
        elif s[i] in '+-*/%()':
            tokens.append(s[i])
            i += 1
        elif s[i].isdigit():
            j = i
            while j < n and s[j].isdigit():
                j += 1
            if j < n and s[j] == '.':
                j += 1
                if j >= n or not s[j].isdigit():
                    raise ValueError("Invalid number")
                while j < n and s[j].isdigit():
                    j += 1
            tokens.append(s[i:j])
            i = j
        else:
            raise ValueError("Invalid character")
    if not tokens:
        raise ValueError("Empty expression")
    pos = [0]
    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None
    def consume():
        t = tokens[pos[0]]
        pos[0] += 1
        return t
    def parse_expr():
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
        if peek() in ('+', '-'):
            op = consume()
            operand = parse_factor()
            return operand if op == '+' else -operand
        return parse_power()
    def parse_power():
        base = parse_atom()
        if peek() == '**':
            consume()
            exp = parse_factor()
            return base ** exp
        return base
    def parse_atom():
        t = peek()
        if t == '(':
            consume()
            result = parse_expr()
            if peek() != ')':
                raise ValueError("Missing )")
            consume()
            return result
        elif t is not None and t[0].isdigit():
            consume()
            return float(t) if '.' in t else int(t)
        else:
            raise ValueError("Unexpected token")
    result = parse_expr()
    if pos[0] < len(tokens):
        raise ValueError("Unexpected tokens")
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
        "ec [2, 1] -4 2"
    ],
    "h4": 187490
}
