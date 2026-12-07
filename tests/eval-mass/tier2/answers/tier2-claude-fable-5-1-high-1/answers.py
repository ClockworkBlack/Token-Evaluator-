import re

_TOKEN_RE = re.compile(r'\s*(?:(\d+(?:\.\d+)?)|(\*\*|//|[-+*/%()]))')


def _tokenize(s):
    tokens = []
    pos = 0
    n = len(s)
    while pos < n:
        m = _TOKEN_RE.match(s, pos)
        if not m:
            if s[pos:].strip() == "":
                break
            raise ValueError("bad token at %d" % pos)
        if m.group(1) is not None:
            txt = m.group(1)
            end = m.end()
            # reject things like "1." or "1.2.3"
            if end < n and s[end] == '.':
                raise ValueError("bad number")
            tokens.append(('num', float(txt) if '.' in txt else int(txt)))
        else:
            tokens.append(('op', m.group(2)))
        pos = m.end()
    return tokens


class _Parser:
    def __init__(self, tokens):
        self.toks = tokens
        self.i = 0

    def peek(self):
        if self.i < len(self.toks):
            return self.toks[self.i]
        return (None, None)

    def next(self):
        t = self.peek()
        self.i += 1
        return t

    def expect_op(self, op):
        t = self.next()
        if t != ('op', op):
            raise ValueError("expected %s" % op)

    def expr(self):
        v = self.term()
        while self.peek() in (('op', '+'), ('op', '-')):
            op = self.next()[1]
            r = self.term()
            v = v + r if op == '+' else v - r
        return v

    def term(self):
        v = self.factor()
        while self.peek() in (('op', '*'), ('op', '/'), ('op', '//'), ('op', '%')):
            op = self.next()[1]
            r = self.factor()
            if op == '*':
                v = v * r
            elif op == '/':
                v = v / r
            elif op == '//':
                v = v // r
            else:
                v = v % r
        return v

    def factor(self):
        t = self.peek()
        if t == ('op', '-'):
            self.next()
            return -self.factor()
        if t == ('op', '+'):
            self.next()
            return +self.factor()
        return self.power()

    def power(self):
        base = self.atom()
        if self.peek() == ('op', '**'):
            self.next()
            exp = self.factor()
            return base ** exp
        return base

    def atom(self):
        kind, val = self.next()
        if kind == 'num':
            return val
        if kind == 'op' and val == '(':
            v = self.expr()
            self.expect_op(')')
            return v
        raise ValueError("unexpected token %r" % (val,))


def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("input must be a string")
    tokens = _tokenize(s)
    if not tokens:
        raise ValueError("empty expression")
    p = _Parser(tokens)
    result = p.expr()
    if p.i != len(tokens):
        raise ValueError("trailing tokens")
    return result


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
