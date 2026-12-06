def _tokenize(s):
    tokens = []
    i = 0
    n = len(s)
    digits = "0123456789"
    while i < n:
        c = s[i]
        if c == " ":
            i += 1
        elif c in digits:
            j = i
            while j < n and s[j] in digits:
                j += 1
            if j < n and s[j] == ".":
                k = j + 1
                if k >= n or s[k] not in digits:
                    raise ValueError("malformed number")
                while k < n and s[k] in digits:
                    k += 1
                tokens.append(("num", float(s[i:k])))
                i = k
            else:
                tokens.append(("num", int(s[i:j])))
                i = j
        elif s.startswith("**", i):
            tokens.append(("op", "**"))
            i += 2
        elif s.startswith("//", i):
            tokens.append(("op", "//"))
            i += 2
        elif c in "+-*/%":
            tokens.append(("op", c))
            i += 1
        elif c in "()":
            tokens.append((c, c))
            i += 1
        else:
            raise ValueError("unexpected character %r" % c)
    return tokens


def _apply(op, a, b):
    if op == "*":
        return a * b
    if op == "/":
        return a / b
    if op == "//":
        return a // b
    return a % b


class _Parser:
    # Grammar mirrors Python's precedence:
    #   expr   := term (('+' | '-') term)*
    #   term   := factor (('*' | '/' | '//' | '%') factor)*
    #   factor := ('+' | '-') factor | power
    #   power  := atom ['**' factor]
    #   atom   := NUMBER | '(' expr ')'

    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def peek(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def advance(self):
        tok = self.peek()
        if tok is None:
            raise ValueError("unexpected end of input")
        self.pos += 1
        return tok

    def parse(self):
        value = self.expr()
        if self.peek() is not None:
            raise ValueError("unexpected token")
        return value

    def expr(self):
        value = self.term()
        while True:
            tok = self.peek()
            if tok is not None and tok[0] == "op" and tok[1] in ("+", "-"):
                self.pos += 1
                rhs = self.term()
                value = value + rhs if tok[1] == "+" else value - rhs
            else:
                return value

    def term(self):
        value = self.factor()
        while True:
            tok = self.peek()
            if tok is not None and tok[0] == "op" and tok[1] in ("*", "/", "//", "%"):
                self.pos += 1
                rhs = self.factor()
                value = _apply(tok[1], value, rhs)
            else:
                return value

    def factor(self):
        tok = self.peek()
        if tok is not None and tok[0] == "op" and tok[1] in ("+", "-"):
            self.pos += 1
            operand = self.factor()
            return operand if tok[1] == "+" else -operand
        return self.power()

    def power(self):
        base = self.atom()
        tok = self.peek()
        if tok is not None and tok == ("op", "**"):
            self.pos += 1
            exponent = self.factor()
            return base ** exponent
        return base

    def atom(self):
        tok = self.advance()
        if tok[0] == "num":
            return tok[1]
        if tok[0] == "(":
            value = self.expr()
            if self.peek() != (")", ")"):
                raise ValueError("missing closing parenthesis")
            self.pos += 1
            return value
        raise ValueError("unexpected token")


def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("expression must be a string")
    tokens = _tokenize(s)
    return _Parser(tokens).parse()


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
