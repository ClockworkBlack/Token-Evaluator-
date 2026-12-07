# answers.py

# ---------------------------------------------------------------- tokenizer

_OPS = ("**", "//", "+", "-", "*", "/", "%", "(", ")")


def _tokenize(s):
    if not isinstance(s, str):
        raise ValueError("expected a string")
    toks = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch in " \t":
            i += 1
            continue
        if ch.isdigit():
            j = i
            while j < n and s[j].isdigit():
                j += 1
            if j < n and s[j] == ".":
                k = j + 1
                if k >= n or not s[k].isdigit():
                    raise ValueError("malformed number")
                while k < n and s[k].isdigit():
                    k += 1
                if k < n and s[k] == ".":
                    raise ValueError("malformed number")
                text = s[i:k]
                toks.append(("num", float(text)))
                i = k
            else:
                toks.append(("num", int(s[i:j])))
                i = j
            continue
        if ch == ".":
            raise ValueError("malformed number")
        for op in _OPS:
            if s.startswith(op, i):
                toks.append(("op", op))
                i += len(op)
                break
        else:
            raise ValueError("unexpected character %r" % ch)
    return toks


# ---------------------------------------------------------------- parser

class _Parser:
    def __init__(self, toks):
        self.toks = toks
        self.i = 0

    def peek(self):
        if self.i < len(self.toks):
            return self.toks[self.i]
        return (None, None)

    def eat_op(self, *ops):
        kind, val = self.peek()
        if kind == "op" and val in ops:
            self.i += 1
            return val
        return None

    def parse(self):
        v = self.expr()
        if self.i != len(self.toks):
            raise ValueError("trailing input")
        return v

    def expr(self):
        v = self.term()
        while True:
            op = self.eat_op("+", "-")
            if op is None:
                return v
            r = self.term()
            v = v + r if op == "+" else v - r

    def term(self):
        v = self.unary()
        while True:
            op = self.eat_op("*", "/", "//", "%")
            if op is None:
                return v
            r = self.unary()
            if op == "*":
                v = v * r
            elif op == "/":
                v = v / r
            elif op == "//":
                v = v // r
            else:
                v = v % r

    def unary(self):
        op = self.eat_op("+", "-")
        if op is not None:
            v = self.unary()
            return +v if op == "+" else -v
        return self.power()

    def power(self):
        base = self.atom()
        if self.eat_op("**") is not None:
            exp = self.unary()
            return base ** exp
        return base

    def atom(self):
        kind, val = self.peek()
        if kind == "num":
            self.i += 1
            return val
        if kind == "op" and val == "(":
            self.i += 1
            v = self.expr()
            if self.eat_op(")") is None:
                raise ValueError("missing closing parenthesis")
            return v
        raise ValueError("unexpected token")


def eval_expr(s):
    toks = _tokenize(s)
    if not toks:
        raise ValueError("empty expression")
    result = _Parser(toks).parse()
    if isinstance(result, complex):
        raise ValueError("complex result")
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
