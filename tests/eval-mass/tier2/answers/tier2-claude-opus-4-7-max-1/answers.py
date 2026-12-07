def eval_expr(s):
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == ' ':
            i += 1
        elif '0' <= c <= '9':
            j = i
            while j < n and '0' <= s[j] <= '9':
                j += 1
            if j < n and s[j] == '.':
                j += 1
                if j >= n or not ('0' <= s[j] <= '9'):
                    raise ValueError("invalid number")
                while j < n and '0' <= s[j] <= '9':
                    j += 1
                tokens.append(('NUM', float(s[i:j])))
            else:
                tokens.append(('NUM', int(s[i:j])))
            i = j
        elif c == '*':
            if i + 1 < n and s[i+1] == '*':
                tokens.append(('OP', '**'))
                i += 2
            else:
                tokens.append(('OP', '*'))
                i += 1
        elif c == '/':
            if i + 1 < n and s[i+1] == '/':
                tokens.append(('OP', '//'))
                i += 2
            else:
                tokens.append(('OP', '/'))
                i += 1
        elif c in '+-%()':
            tokens.append(('OP', c))
            i += 1
        else:
            raise ValueError("invalid character")

    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def consume():
        t = tokens[pos[0]]
        pos[0] += 1
        return t

    def parse_add():
        left = parse_mul()
        while True:
            t = peek()
            if t is None or t[0] != 'OP' or t[1] not in ('+', '-'):
                break
            op = consume()[1]
            right = parse_mul()
            left = left + right if op == '+' else left - right
        return left

    def parse_mul():
        left = parse_unary()
        while True:
            t = peek()
            if t is None or t[0] != 'OP' or t[1] not in ('*', '/', '//', '%'):
                break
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
        t = peek()
        if t is not None and t[0] == 'OP' and t[1] in ('+', '-'):
            op = consume()[1]
            val = parse_unary()
            return -val if op == '-' else +val
        return parse_power()

    def parse_power():
        base = parse_atom()
        t = peek()
        if t is not None and t[0] == 'OP' and t[1] == '**':
            consume()
            exp = parse_unary()
            return base ** exp
        return base

    def parse_atom():
        t = peek()
        if t is None:
            raise ValueError("unexpected end")
        if t[0] == 'NUM':
            consume()
            return t[1]
        if t[0] == 'OP' and t[1] == '(':
            consume()
            val = parse_add()
            t2 = peek()
            if t2 is None or t2[0] != 'OP' or t2[1] != ')':
                raise ValueError("expected )")
            consume()
            return val
        raise ValueError("unexpected token")

    result = parse_add()
    if pos[0] < len(tokens):
        raise ValueError("extra tokens")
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
