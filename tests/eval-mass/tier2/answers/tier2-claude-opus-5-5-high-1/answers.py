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
                k = j + 1
                while k < n and "0" <= s[k] <= "9":
                    k += 1
                if k == j + 1:
                    raise ValueError("malformed number at position %d" % i)
                tokens.append(("num", float(s[i:k])))
                i = k
            else:
                value = 0
                for ch in s[i:j]:
                    value = value * 10 + (ord(ch) - 48)
                tokens.append(("num", value))
                i = j
            continue
        if c == "*":
            if i + 1 < n and s[i + 1] == "*":
                tokens.append(("op", "**"))
                i += 2
            else:
                tokens.append(("op", "*"))
                i += 1
            continue
        if c == "/":
            if i + 1 < n and s[i + 1] == "/":
                tokens.append(("op", "//"))
                i += 2
            else:
                tokens.append(("op", "/"))
                i += 1
            continue
        if c in "+-%()":
            tokens.append(("op", c))
            i += 1
            continue
        raise ValueError("unexpected character %r at position %d" % (c, i))
    return tokens


class _Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def peek(self):
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return None

    def peek_op(self):
        t = self.peek()
        if t is not None and t[0] == "op":
            return t[1]
        return None

    def advance(self):
        t = self.peek()
        if t is None:
            raise ValueError("unexpected end of expression")
        self.pos += 1
        return t

    # expr: term (('+'|'-') term)*
    def expr(self):
        value = self.term()
        while True:
            op = self.peek_op()
            if op == "+":
                self.advance()
                value = value + self.term()
            elif op == "-":
                self.advance()
                value = value - self.term()
            else:
                return value

    # term: factor (('*'|'/'|'//'|'%') factor)*
    def term(self):
        value = self.factor()
        while True:
            op = self.peek_op()
            if op == "*":
                self.advance()
                value = value * self.factor()
            elif op == "/":
                self.advance()
                value = value / self.factor()
            elif op == "//":
                self.advance()
                value = value // self.factor()
            elif op == "%":
                self.advance()
                value = value % self.factor()
            else:
                return value

    # factor: ('+'|'-') factor | power
    def factor(self):
        op = self.peek_op()
        if op == "+":
            self.advance()
            return +self.factor()
        if op == "-":
            self.advance()
            return -self.factor()
        return self.power()

    # power: atom ['**' factor]
    def power(self):
        base = self.atom()
        if self.peek_op() == "**":
            self.advance()
            exponent = self.factor()
            return base ** exponent
        return base

    # atom: number | '(' expr ')'
    def atom(self):
        t = self.advance()
        if t[0] == "num":
            return t[1]
        if t[1] == "(":
            value = self.expr()
            closing = self.peek()
            if closing is None or closing != ("op", ")"):
                raise ValueError("expected ')'")
            self.advance()
            return value
        raise ValueError("unexpected token %r" % (t[1],))


def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("expression must be a string")
    tokens = _tokenize(s)
    if not tokens:
        raise ValueError("empty expression")
    parser = _Parser(tokens)
    try:
        value = parser.expr()
    except RecursionError:
        raise ValueError("expression nested too deeply")
    if parser.pos != len(tokens):
        raise ValueError("unexpected token %r" % (tokens[parser.pos][1],))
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
