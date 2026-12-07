"""Answers for H1-H5."""

# ---------------------------------------------------------------- H5
_DIGITS = "0123456789"
_WS = " \t\n\r\f\v"


def _tokenize(s):
    if not isinstance(s, str):
        raise ValueError("expression must be a string")
    tokens = []
    i, n = 0, len(s)
    while i < n:
        ch = s[i]
        if ch in _WS:
            i += 1
            continue
        if ch in _DIGITS:
            j = i
            while j < n and s[j] in _DIGITS:
                j += 1
            if j < n and s[j] == ".":
                k = j + 1
                if k >= n or s[k] not in _DIGITS:
                    raise ValueError("malformed number at %d" % i)
                while k < n and s[k] in _DIGITS:
                    k += 1
                if k < n and s[k] == ".":
                    raise ValueError("malformed number at %d" % i)
                tokens.append(("num", float(s[i:k])))
                i = k
            else:
                tokens.append(("num", int(s[i:j])))
                i = j
            continue
        if ch == ".":
            raise ValueError("unexpected '.' at %d" % i)
        two = s[i:i + 2]
        if two in ("**", "//"):
            tokens.append((two, None))
            i += 2
            continue
        if ch in "+-*/%()":
            tokens.append((ch, None))
            i += 1
            continue
        raise ValueError("unexpected character %r at %d" % (ch, i))
    return tokens


class _Parser(object):
    def __init__(self, tokens):
        self.toks = tokens
        self.pos = 0

    def peek(self):
        if self.pos < len(self.toks):
            return self.toks[self.pos][0]
        return None

    def take(self):
        if self.pos >= len(self.toks):
            raise ValueError("unexpected end of expression")
        tok = self.toks[self.pos]
        self.pos += 1
        return tok

    def parse(self):
        value = self.expr()
        if self.pos != len(self.toks):
            raise ValueError("unexpected token at %d" % self.pos)
        return value

    def expr(self):
        value = self.term()
        while self.peek() in ("+", "-"):
            op = self.take()[0]
            right = self.term()
            value = value + right if op == "+" else value - right
        return value

    def term(self):
        value = self.unary()
        while self.peek() in ("*", "/", "//", "%"):
            op = self.take()[0]
            right = self.unary()
            if op == "*":
                value = value * right
            elif op == "/":
                value = value / right
            elif op == "//":
                value = value // right
            else:
                value = value % right
        return value

    def unary(self):
        tok = self.peek()
        if tok == "+":
            self.take()
            return +self.unary()
        if tok == "-":
            self.take()
            return -self.unary()
        return self.power()

    def power(self):
        base = self.atom()
        if self.peek() == "**":
            self.take()
            return base ** self.unary()
        return base

    def atom(self):
        tok = self.peek()
        if tok == "num":
            return self.take()[1]
        if tok == "(":
            self.take()
            value = self.expr()
            if self.peek() != ")":
                raise ValueError("expected ')'")
            self.take()
            return value
        if tok is None:
            raise ValueError("unexpected end of expression")
        raise ValueError("unexpected token %r" % (tok,))


def eval_expr(s):
    """Evaluate an arithmetic expression string with Python semantics."""
    return _Parser(_tokenize(s)).parse()


# ---------------------------------------------------------------- H1-H4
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
