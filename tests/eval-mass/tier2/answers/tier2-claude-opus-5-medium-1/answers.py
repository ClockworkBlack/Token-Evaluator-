# answers.py

# ---------------------------------------------------------------- H5
_DIGITS = "0123456789"


def _tokenize(s):
    if not isinstance(s, str):
        raise ValueError("expression must be a string")
    toks = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c in " \t\n\r":
            i += 1
            continue
        if c in _DIGITS:
            j = i
            while j < n and s[j] in _DIGITS:
                j += 1
            if j < n and s[j] == ".":
                k = j + 1
                if k >= n or s[k] not in _DIGITS:
                    raise ValueError("malformed number")
                while k < n and s[k] in _DIGITS:
                    k += 1
                toks.append(("num", float(s[i:k])))
                i = k
            else:
                toks.append(("num", int(s[i:j])))
                i = j
            continue
        if s[i:i + 2] == "**":
            toks.append(("op", "**"))
            i += 2
            continue
        if s[i:i + 2] == "//":
            toks.append(("op", "//"))
            i += 2
            continue
        if c in "+-*/%()":
            toks.append(("op", c))
            i += 1
            continue
        raise ValueError("unexpected character %r" % c)
    return toks


class _Parser(object):
    def __init__(self, toks):
        self.toks = toks
        self.pos = 0

    def peek(self):
        if self.pos < len(self.toks):
            return self.toks[self.pos]
        return (None, None)

    def accept_op(self, *ops):
        kind, val = self.peek()
        if kind == "op" and val in ops:
            self.pos += 1
            return val
        return None

    def expect_op(self, op):
        if self.accept_op(op) is None:
            raise ValueError("expected %r" % op)

    # expr : term (('+'|'-') term)*
    def expr(self):
        left = self.term()
        while True:
            op = self.accept_op("+", "-")
            if op is None:
                return left
            right = self.term()
            if op == "+":
                left = left + right
            else:
                left = left - right

    # term : unary (('*'|'/'|'//'|'%') unary)*
    def term(self):
        left = self.unary()
        while True:
            op = self.accept_op("*", "/", "//", "%")
            if op is None:
                return left
            right = self.unary()
            if op == "*":
                left = left * right
            elif op == "/":
                left = left / right
            elif op == "//":
                left = left // right
            else:
                left = left % right

    # unary : ('+'|'-') unary | power
    def unary(self):
        op = self.accept_op("+", "-")
        if op is not None:
            val = self.unary()
            return +val if op == "+" else -val
        return self.power()

    # power : atom ('**' unary)?      right associative
    def power(self):
        base = self.atom()
        if self.accept_op("**") is not None:
            exp = self.unary()
            return base ** exp
        return base

    # atom : number | '(' expr ')'
    def atom(self):
        kind, val = self.peek()
        if kind == "num":
            self.pos += 1
            return val
        if kind == "op" and val == "(":
            self.pos += 1
            inner = self.expr()
            self.expect_op(")")
            return inner
        raise ValueError("unexpected token %r" % (val,))


def eval_expr(s):
    """Evaluate an arithmetic expression string, returning an int or float."""
    toks = _tokenize(s)
    if not toks:
        raise ValueError("empty expression")
    p = _Parser(toks)
    result = p.expr()
    if p.pos != len(toks):
        raise ValueError("trailing input")
    return result


# ---------------------------------------------------------------- answers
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
