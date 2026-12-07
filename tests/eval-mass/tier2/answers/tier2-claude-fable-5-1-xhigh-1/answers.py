_DIGITS = "0123456789"


def _tokenize(s):
    tokens = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c in " \t\r\n":
            i += 1
        elif c in _DIGITS:
            j = i
            while j < n and s[j] in _DIGITS:
                j += 1
            is_float = False
            if j < n and s[j] == ".":
                k = j + 1
                if k < n and s[k] in _DIGITS:
                    while k < n and s[k] in _DIGITS:
                        k += 1
                    j = k
                    is_float = True
                else:
                    raise ValueError("malformed number")
            text = s[i:j]
            tokens.append(("num", float(text) if is_float else int(text)))
            i = j
        elif c == ".":
            raise ValueError("malformed number")
        elif c in "+-%()":
            tokens.append(("op", c))
            i += 1
        elif c == "*":
            if i + 1 < n and s[i + 1] == "*":
                tokens.append(("op", "**"))
                i += 2
            else:
                tokens.append(("op", "*"))
                i += 1
        elif c == "/":
            if i + 1 < n and s[i + 1] == "/":
                tokens.append(("op", "//"))
                i += 2
            else:
                tokens.append(("op", "/"))
                i += 1
        else:
            raise ValueError("unexpected character: %r" % c)
    return tokens


class _Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def peek(self):
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return None

    def next(self):
        tok = self.peek()
        if tok is None:
            raise ValueError("unexpected end of input")
        self.pos += 1
        return tok

    def is_op(self, *ops):
        tok = self.peek()
        return tok is not None and tok[0] == "op" and tok[1] in ops

    def parse_expr(self):
        value = self.parse_term()
        while self.is_op("+", "-"):
            op = self.next()[1]
            rhs = self.parse_term()
            value = value + rhs if op == "+" else value - rhs
        return value

    def parse_term(self):
        value = self.parse_factor()
        while self.is_op("*", "/", "//", "%"):
            op = self.next()[1]
            rhs = self.parse_factor()
            if op == "*":
                value = value * rhs
            elif op == "/":
                value = value / rhs
            elif op == "//":
                value = value // rhs
            else:
                value = value % rhs
        return value

    def parse_factor(self):
        if self.is_op("+", "-"):
            op = self.next()[1]
            operand = self.parse_factor()
            return +operand if op == "+" else -operand
        return self.parse_power()

    def parse_power(self):
        base = self.parse_atom()
        if self.is_op("**"):
            self.next()
            exponent = self.parse_factor()
            return base ** exponent
        return base

    def parse_atom(self):
        tok = self.next()
        if tok[0] == "num":
            return tok[1]
        if tok[0] == "op" and tok[1] == "(":
            value = self.parse_expr()
            if not self.is_op(")"):
                raise ValueError("expected ')'")
            self.next()
            return value
        raise ValueError("unexpected token: %r" % (tok[1],))


def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("expression must be a string")
    tokens = _tokenize(s)
    if not tokens:
        raise ValueError("empty expression")
    parser = _Parser(tokens)
    value = parser.parse_expr()
    if parser.pos != len(tokens):
        raise ValueError("unexpected trailing token")
    return value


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
