import operator


_DIGITS = "0123456789"

_BINARY_OPS = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
    "/": operator.truediv,
    "//": operator.floordiv,
    "%": operator.mod,
}


def _tokenize(s):
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == " ":
            i += 1
        elif c in _DIGITS:
            j = i
            while j < n and s[j] in _DIGITS:
                j += 1
            if j < n and s[j] == ".":
                j += 1
                frac_start = j
                while j < n and s[j] in _DIGITS:
                    j += 1
                if j == frac_start:
                    raise ValueError("number has no digits after '.'")
                tokens.append(("num", float(s[i:j])))
            else:
                tokens.append(("num", int(s[i:j])))
            i = j
        elif s.startswith("**", i):
            tokens.append(("op", "**"))
            i += 2
        elif s.startswith("//", i):
            tokens.append(("op", "//"))
            i += 2
        elif c in "+-*/%()":
            tokens.append(("op", c))
            i += 1
        else:
            raise ValueError("unexpected character %r" % c)
    return tokens


def _checked_pow(base, exponent):
    result = base ** exponent
    if isinstance(result, complex):
        # e.g. (-8) ** (1/3): not an int or float result
        raise ValueError("result is not a real number")
    return result


class _Parser:
    # Grammar (Python precedence and associativity):
    #   expr   := term (('+' | '-') term)*
    #   term   := factor (('*' | '/' | '//' | '%') factor)*
    #   factor := ('+' | '-') factor | power
    #   power  := atom ['**' factor]
    #   atom   := NUMBER | '(' expr ')'

    def __init__(self, tokens):
        self._tokens = tokens
        self._pos = 0

    def _peek(self):
        if self._pos < len(self._tokens):
            return self._tokens[self._pos]
        return None

    def _advance(self):
        tok = self._tokens[self._pos]
        self._pos += 1
        return tok

    @staticmethod
    def _is_op(tok, ops):
        return tok is not None and tok[0] == "op" and tok[1] in ops

    def parse(self):
        value = self._expr()
        if self._pos != len(self._tokens):
            raise ValueError("unexpected trailing input")
        return value

    def _expr(self):
        value = self._term()
        while self._is_op(self._peek(), ("+", "-")):
            op = self._advance()[1]
            rhs = self._term()
            value = _BINARY_OPS[op](value, rhs)
        return value

    def _term(self):
        value = self._factor()
        while self._is_op(self._peek(), ("*", "/", "//", "%")):
            op = self._advance()[1]
            rhs = self._factor()
            value = _BINARY_OPS[op](value, rhs)
        return value

    def _factor(self):
        tok = self._peek()
        if self._is_op(tok, ("+", "-")):
            self._advance()
            operand = self._factor()
            return operand if tok[1] == "+" else -operand
        return self._power()

    def _power(self):
        base = self._atom()
        if self._is_op(self._peek(), ("**",)):
            self._advance()
            exponent = self._factor()
            return _checked_pow(base, exponent)
        return base

    def _atom(self):
        tok = self._peek()
        if tok is None:
            raise ValueError("unexpected end of expression")
        if tok[0] == "num":
            self._advance()
            return tok[1]
        if self._is_op(tok, ("(",)):
            self._advance()
            value = self._expr()
            if not self._is_op(self._peek(), (")",)):
                raise ValueError("missing ')'")
            self._advance()
            return value
        raise ValueError("unexpected token")


def eval_expr(s):
    """Evaluate an arithmetic expression string without eval/exec/compile/ast."""
    if not isinstance(s, str):
        raise TypeError("expression must be a str")
    tokens = _tokenize(s)
    if not tokens:
        raise ValueError("empty expression")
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
