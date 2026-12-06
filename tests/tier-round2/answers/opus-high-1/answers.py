_DIGITS = "0123456789"
_SPACES = " \t"


def _tokenize(s):
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch in _SPACES:
            i += 1
            continue
        if ch in _DIGITS:
            j = i
            while j < n and s[j] in _DIGITS:
                j += 1
            if j < n and s[j] == ".":
                k = j + 1
                while k < n and s[k] in _DIGITS:
                    k += 1
                if k == j + 1:
                    raise ValueError("malformed number at position %d" % i)
                tokens.append(("num", float(s[i:k])))
                i = k
            else:
                tokens.append(("num", int(s[i:j])))
                i = j
            continue
        if ch == "*":
            if i + 1 < n and s[i + 1] == "*":
                tokens.append(("op", "**"))
                i += 2
            else:
                tokens.append(("op", "*"))
                i += 1
            continue
        if ch == "/":
            if i + 1 < n and s[i + 1] == "/":
                tokens.append(("op", "//"))
                i += 2
            else:
                tokens.append(("op", "/"))
                i += 1
            continue
        if ch in "+-%()":
            tokens.append(("op", ch))
            i += 1
            continue
        raise ValueError("unexpected character %r at position %d" % (ch, i))
    return tokens


class _Parser:
    # Grammar (mirrors Python):
    #   expr   := term (('+'|'-') term)*
    #   term   := factor (('*'|'/'|'//'|'%') factor)*
    #   factor := ('+'|'-') factor | power
    #   power  := atom ['**' factor]
    #   atom   := NUMBER | '(' expr ')'

    def __init__(self, tokens, compute):
        self.t = tokens
        self.i = 0
        self.compute = compute

    def peek(self):
        if self.i < len(self.t):
            return self.t[self.i]
        return (None, None)

    def take_op(self, *ops):
        kind, val = self.peek()
        if kind == "op" and val in ops:
            self.i += 1
            return val
        return None

    def binop(self, op, a, b):
        if not self.compute:
            return None
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "/":
            return a / b
        if op == "//":
            return a // b
        if op == "%":
            return a % b
        if op == "**":
            return a ** b
        raise ValueError("unknown operator %r" % op)

    def parse(self):
        v = self.expr()
        if self.i != len(self.t):
            raise ValueError("unexpected token %r" % (self.t[self.i][1],))
        return v

    def expr(self):
        v = self.term()
        while True:
            op = self.take_op("+", "-")
            if op is None:
                return v
            r = self.term()
            v = self.binop(op, v, r)

    def term(self):
        v = self.factor()
        while True:
            op = self.take_op("*", "/", "//", "%")
            if op is None:
                return v
            r = self.factor()
            v = self.binop(op, v, r)

    def factor(self):
        op = self.take_op("+", "-")
        if op is not None:
            v = self.factor()
            if not self.compute:
                return None
            return +v if op == "+" else -v
        return self.power()

    def power(self):
        base = self.atom()
        if self.take_op("**") is not None:
            exp = self.factor()
            return self.binop("**", base, exp)
        return base

    def atom(self):
        kind, val = self.peek()
        if kind == "num":
            self.i += 1
            return val
        if kind == "op" and val == "(":
            self.i += 1
            v = self.expr()
            if self.take_op(")") is None:
                raise ValueError("missing closing parenthesis")
            return v
        if kind is None:
            raise ValueError("unexpected end of expression")
        raise ValueError("unexpected token %r" % (val,))


def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("expression must be a string")
    tokens = _tokenize(s)
    if not tokens:
        raise ValueError("empty expression")
    # First pass: validate syntax only, so malformed input always raises
    # ValueError (like a SyntaxError in Python) before any arithmetic runs.
    try:
        _Parser(tokens, compute=False).parse()
    except RecursionError:
        raise ValueError("expression nested too deeply")
    # Second pass: compute.
    return _Parser(tokens, compute=True).parse()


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
