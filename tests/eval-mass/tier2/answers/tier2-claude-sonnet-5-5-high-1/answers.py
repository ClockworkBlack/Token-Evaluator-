import re


def _tokenize(s):
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == " ":
            i += 1
        elif "0" <= ch <= "9":
            j = i
            while j < n and "0" <= s[j] <= "9":
                j += 1
            if j < n and s[j] == ".":
                k = j + 1
                if k >= n or not ("0" <= s[k] <= "9"):
                    raise ValueError("malformed number")
                while k < n and "0" <= s[k] <= "9":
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
        elif ch in "+-*/%()":
            tokens.append(("op", ch))
            i += 1
        else:
            raise ValueError("invalid character %r" % ch)
    return tokens


class _Parser:
    def __init__(self, tokens):
        self.t = tokens
        self.p = 0

    def peek(self):
        if self.p < len(self.t):
            return self.t[self.p]
        return None

    def peek_op(self):
        tok = self.peek()
        if tok is not None and tok[0] == "op":
            return tok[1]
        return None

    def parse(self):
        if not self.t:
            raise ValueError("empty expression")
        v = self.expr()
        if self.p != len(self.t):
            raise ValueError("unexpected token")
        return v

    def expr(self):
        v = self.term()
        while self.peek_op() in ("+", "-"):
            op = self.peek_op()
            self.p += 1
            r = self.term()
            v = v + r if op == "+" else v - r
        return v

    def term(self):
        v = self.factor()
        while self.peek_op() in ("*", "/", "//", "%"):
            op = self.peek_op()
            self.p += 1
            r = self.factor()
            if op == "*":
                v = v * r
            elif op == "/":
                v = v / r
            elif op == "//":
                v = v // r
            else:
                v = v % r
        return v

    def factor(self):
        op = self.peek_op()
        if op == "+":
            self.p += 1
            return +self.factor()
        if op == "-":
            self.p += 1
            return -self.factor()
        return self.power()

    def power(self):
        base = self.atom()
        if self.peek_op() == "**":
            self.p += 1
            exp = self.factor()
            res = base ** exp
            if isinstance(res, complex):
                raise ValueError("complex result")
            return res
        return base

    def atom(self):
        tok = self.peek()
        if tok is None:
            raise ValueError("unexpected end")
        if tok[0] == "num":
            self.p += 1
            return tok[1]
        if tok[1] == "(":
            self.p += 1
            v = self.expr()
            if self.peek_op() != ")":
                raise ValueError("missing closing parenthesis")
            self.p += 1
            return v
        raise ValueError("unexpected token")


def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("input must be a string")
    try:
        return _Parser(_tokenize(s)).parse()
    except RecursionError:
        raise ValueError("expression too deeply nested")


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
