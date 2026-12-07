"""Answers for H1-H5."""


# ---------------------------------------------------------------- H5
_DIGITS = "0123456789"


def _tokenize(s):
    toks = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch in " \t\n\r":
            i += 1
            continue
        if ch in _DIGITS:
            j = i
            while j < n and s[j] in _DIGITS:
                j += 1
            if j < n and s[j] == ".":
                k = j + 1
                if k >= n or s[k] not in _DIGITS:
                    raise ValueError("malformed number in %r" % s)
                while k < n and s[k] in _DIGITS:
                    k += 1
                toks.append(("num", float(s[i:k])))
                i = k
            else:
                toks.append(("num", int(s[i:j])))
                i = j
            continue
        if s.startswith("**", i):
            toks.append(("op", "**"))
            i += 2
            continue
        if s.startswith("//", i):
            toks.append(("op", "//"))
            i += 2
            continue
        if ch in "+-*/%()":
            toks.append(("op", ch))
            i += 1
            continue
        raise ValueError("unexpected character %r" % ch)
    return toks


class _Parser(object):
    """expr   : term (('+'|'-') term)*
       term   : unary (('*'|'/'|'//'|'%') unary)*
       unary  : ('+'|'-') unary | power
       power  : atom ['**' unary]        # right associative
       atom   : NUMBER | '(' expr ')'
    """

    def __init__(self, toks):
        self.toks = toks
        self.pos = 0

    def peek(self):
        if self.pos < len(self.toks):
            return self.toks[self.pos]
        return (None, None)

    def expr(self):
        value = self.term()
        while True:
            kind, text = self.peek()
            if kind == "op" and text in ("+", "-"):
                self.pos += 1
                right = self.term()
                value = value + right if text == "+" else value - right
            else:
                return value

    def term(self):
        value = self.unary()
        while True:
            kind, text = self.peek()
            if kind == "op" and text in ("*", "/", "//", "%"):
                self.pos += 1
                right = self.unary()
                if text == "*":
                    value = value * right
                elif text == "/":
                    value = value / right
                elif text == "//":
                    value = value // right
                else:
                    value = value % right
            else:
                return value

    def unary(self):
        kind, text = self.peek()
        if kind == "op" and text in ("+", "-"):
            self.pos += 1
            value = self.unary()
            return -value if text == "-" else +value
        return self.power()

    def power(self):
        value = self.atom()
        kind, text = self.peek()
        if kind == "op" and text == "**":
            self.pos += 1
            return value ** self.unary()
        return value

    def atom(self):
        kind, text = self.peek()
        if kind == "num":
            self.pos += 1
            return text
        if kind == "op" and text == "(":
            self.pos += 1
            value = self.expr()
            kind2, text2 = self.peek()
            if not (kind2 == "op" and text2 == ")"):
                raise ValueError("expected ')'")
            self.pos += 1
            return value
        if kind is None:
            raise ValueError("unexpected end of expression")
        raise ValueError("unexpected token %r" % (text,))


def eval_expr(s):
    """Evaluate an arithmetic expression string, returning an int or float."""
    if not isinstance(s, str):
        raise ValueError("expression must be a string")
    parser = _Parser(_tokenize(s))
    value = parser.expr()
    if parser.pos != len(parser.toks):
        raise ValueError("trailing input after expression")
    return value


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
