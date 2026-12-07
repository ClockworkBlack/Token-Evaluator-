def eval_expr(s):
    tokens = []
    i = 0
    while i < len(s):
        if s[i].isspace():
            i += 1
            continue
        if s[i].isdigit():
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
        elif s[i:i+2] == '**':
            tokens.append(('OP', '**'))
            i += 2
        elif s[i:i+2] == '//':
            tokens.append(('OP', '//'))
            i += 2
        elif s[i] in '+-*/%':
            tokens.append(('OP', s[i]))
            i += 1
        elif s[i] == '(':
            tokens.append(('LPAREN', '('))
            i += 1
        elif s[i] == ')':
            tokens.append(('RPAREN', ')'))
            i += 1
        else:
            raise ValueError(f"Unexpected character: {s[i]}")
    
    pos = [0]
    
    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None
    
    def consume():
        t = tokens[pos[0]]
        pos[0] += 1
        return t
    
    def parse_expr():
        return parse_additive()
    
    def parse_additive():
        left = parse_multiplicative()
        while peek() and peek()[0] == 'OP' and peek()[1] in ('+', '-'):
            op = consume()[1]
            right = parse_multiplicative()
            left = left + right if op == '+' else left - right
        return left
    
    def parse_multiplicative():
        left = parse_unary()
        while peek() and peek()[0] == 'OP' and peek()[1] in ('*', '/', '//', '%'):
            op = consume()[1]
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
        if peek() and peek()[0] == 'OP' and peek()[1] in ('+', '-'):
            op = consume()[1]
            val = parse_unary()
            return val if op == '+' else -val
        return parse_power()
    
    def parse_power():
        left = parse_atom()
        if peek() and peek()[0] == 'OP' and peek()[1] == '**':
            consume()
            right = parse_unary()
            return left ** right
        return left
    
    def parse_atom():
        t = peek()
        if t is None:
            raise ValueError("Unexpected end of expression")
        if t[0] == 'NUM':
            consume()
            return float(t[1]) if '.' in t[1] else int(t[1])
        elif t[0] == 'LPAREN':
            consume()
            val = parse_expr()
            if peek() is None or peek()[0] != 'RPAREN':
                raise ValueError("Missing closing parenthesis")
            consume()
            return val
        else:
            raise ValueError(f"Unexpected token: {t}")
    
    if not tokens:
        raise ValueError("Empty expression")
    
    result = parse_expr()
    if pos[0] != len(tokens):
        raise ValueError("Unexpected tokens at end")
    
    return result


ANSWERS = {
    "h1": 20,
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
