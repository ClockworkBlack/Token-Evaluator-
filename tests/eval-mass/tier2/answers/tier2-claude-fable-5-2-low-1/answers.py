import re

_TOKEN = re.compile(r'([0-9]+(?:\.[0-9]+)?)|(\*\*|//|[-+*/%()])')


def _tokenize(s):
    if not isinstance(s, str):
        raise ValueError("expression must be a string")
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == ' ':
            i += 1
            continue
        m = _TOKEN.match(s, i)
        if not m:
            raise ValueError("unexpected character at position %d" % i)
        if m.group(1) is not None:
            text = m.group(1)
            j = m.end()
            # a number must not run directly into another digit or a dot
            if j < n and (s[j] == '.' or s[j].isalnum() or s[j] == '_'):
                raise ValueError("malformed number at position %d" % i)
            tokens.append(('num', float(text) if '.' in text else int(text)))
        else:
            tokens.append(('op', m.group(2)))
        i = m.end()
    return tokens


def eval_expr(s):
    tokens = _tokenize(s)
    pos = [0]

    def peek():
        if pos[0] < len(tokens):
            return tokens[pos[0]]
        return (None, None)

    def is_op(*ops):
        kind, val = peek()
        return kind == 'op' and val in ops

    def expr():
        left = term()
        while is_op('+', '-'):
            op = tokens[pos[0]][1]
            pos[0] += 1
            right = term()
            left = left + right if op == '+' else left - right
        return left

    def term():
        left = factor()
        while is_op('*', '/', '//', '%'):
            op = tokens[pos[0]][1]
            pos[0] += 1
            right = factor()
            if op == '*':
                left = left * right
            elif op == '/':
                left = left / right
            elif op == '//':
                left = left // right
            else:
                left = left % right
        return left

    def factor():
        if is_op('+', '-'):
            op = tokens[pos[0]][1]
            pos[0] += 1
            val = factor()
            return -val if op == '-' else +val
        return power()

    def power():
        base = atom()
        if is_op('**'):
            pos[0] += 1
            exponent = factor()  # right-associative, allows unary on the exponent
            return base ** exponent
        return base

    def atom():
        kind, val = peek()
        if kind == 'num':
            pos[0] += 1
            return val
        if kind == 'op' and val == '(':
            pos[0] += 1
            inner = expr()
            if not is_op(')'):
                raise ValueError("expected ')'")
            pos[0] += 1
            return inner
        raise ValueError("unexpected token or end of input")

    if not tokens:
        raise ValueError("empty expression")
    try:
        result = expr()
    except RecursionError:
        raise ValueError("expression too deeply nested")
    if pos[0] != len(tokens):
        raise ValueError("unexpected trailing tokens")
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
