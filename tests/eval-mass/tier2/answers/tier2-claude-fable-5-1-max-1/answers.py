def _tokenize(s):
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c in " \t\n\r\f\v":
            i += 1
            continue
        if "0" <= c <= "9":
            j = i
            while j < n and "0" <= s[j] <= "9":
                j += 1
            if j < n and s[j] == ".":
                j += 1
                k = j
                while j < n and "0" <= s[j] <= "9":
                    j += 1
                if j == k:
                    raise ValueError("number with trailing dot")
                tokens.append(("num", float(s[i:j])))
            else:
                tokens.append(("num", int(s[i:j])))
            i = j
            continue
        if c == "*" and i + 1 < n and s[i + 1] == "*":
            tokens.append(("op", "**"))
            i += 2
            continue
        if c == "/" and i + 1 < n and s[i + 1] == "/":
            tokens.append(("op", "//"))
            i += 2
            continue
        if c in "+-*/%()":
            tokens.append(("op", c))
            i += 1
            continue
        raise ValueError("unexpected character %r" % c)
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

    def _is_op(self, tok, ops):
        return tok is not None and tok[0] == "op" and tok[1] in ops

    def parse_expr(self):
        value = self.parse_term()
        while True:
            tok = self.peek()
            if self._is_op(tok, ("+", "-")):
                self.pos += 1
                rhs = self.parse_term()
                if tok[1] == "+":
                    value = value + rhs
                else:
                    value = value - rhs
            else:
                return value

    def parse_term(self):
        value = self.parse_factor()
        while True:
            tok = self.peek()
            if self._is_op(tok, ("*", "/", "//", "%")):
                self.pos += 1
                rhs = self.parse_factor()
                op = tok[1]
                if op == "*":
                    value = value * rhs
                elif op == "/":
                    value = value / rhs
                elif op == "//":
                    value = value // rhs
                else:
                    value = value % rhs
            else:
                return value

    def parse_factor(self):
        tok = self.peek()
        if self._is_op(tok, ("+", "-")):
            self.pos += 1
            operand = self.parse_factor()
            if tok[1] == "+":
                return +operand
            return -operand
        return self.parse_power()

    def parse_power(self):
        base = self.parse_primary()
        tok = self.peek()
        if self._is_op(tok, ("**",)):
            self.pos += 1
            exponent = self.parse_factor()
            return base ** exponent
        return base

    def parse_primary(self):
        tok = self.next()
        if tok[0] == "num":
            return tok[1]
        if tok[0] == "op" and tok[1] == "(":
            value = self.parse_expr()
            closing = self.peek()
            if not self._is_op(closing, (")",)):
                raise ValueError("expected ')'")
            self.pos += 1
            return value
        raise ValueError("unexpected token %r" % (tok[1],))


def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("expression must be a string")
    tokens = _tokenize(s)
    parser = _Parser(tokens)
    value = parser.parse_expr()
    if parser.pos != len(tokens):
        raise ValueError("unexpected token after end of expression")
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
