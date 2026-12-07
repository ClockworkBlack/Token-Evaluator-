import re


def tokenize(s):
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == ' ':
            i += 1
            continue
        if c.isdigit():
            j = i
            while j < n and s[j].isdigit():
                j += 1
            if j < n and s[j] == '.':
                k = j + 1
                if k < n and s[k].isdigit():
                    j = k
                    while j < n and s[j].isdigit():
                        j += 1
                else:
                    raise ValueError("bad number")
            tokens.append(('NUM', s[i:j]))
            i = j
            continue
        if s[i:i + 2] == '**':
            tokens.append(('OP', '**'))
            i += 2
            continue
        if s[i:i + 2] == '//':
            tokens.append(('OP', '//'))
            i += 2
            continue
        if c in '+-*/%()':
            tokens.append(('OP', c))
            i += 1
            continue
        raise ValueError(f"bad character {c!r}")
    return tokens


class _Parser:
    def __init__(self, tokens):
        self.toks = tokens
        self.pos = 0

    def peek(self):
        return self.toks[self.pos] if self.pos < len(self.toks) else None

    def next(self):
        t = self.peek()
        self.pos += 1
        return t

    def parse(self):
        v = self.expr()
        if self.pos != len(self.toks):
            raise ValueError("trailing tokens")
        return v

    def expr(self):
        v = self.term()
        while True:
            t = self.peek()
            if t and t[0] == 'OP' and t[1] in ('+', '-'):
                self.next()
                r = self.term()
                v = v + r if t[1] == '+' else v - r
            else:
                break
        return v

    def term(self):
        v = self.factor()
        while True:
            t = self.peek()
            if t and t[0] == 'OP' and t[1] in ('*', '/', '//', '%'):
                self.next()
                r = self.factor()
                if t[1] == '*':
                    v = v * r
                elif t[1] == '/':
                    v = v / r
                elif t[1] == '//':
                    v = v // r
                else:
                    v = v % r
            else:
                break
        return v

    def factor(self):
        t = self.peek()
        if t and t[0] == 'OP' and t[1] in ('+', '-'):
            self.next()
            v = self.factor()
            return v if t[1] == '+' else -v
        return self.power()

    def power(self):
        v = self.atom()
        t = self.peek()
        if t and t[0] == 'OP' and t[1] == '**':
            self.next()
            r = self.factor()
            return v ** r
        return v

    def atom(self):
        t = self.peek()
        if t is None:
            raise ValueError("unexpected end of expression")
        if t[0] == 'NUM':
            self.next()
            return float(t[1]) if '.' in t[1] else int(t[1])
        if t[0] == 'OP' and t[1] == '(':
            self.next()
            v = self.expr()
            t2 = self.peek()
            if not (t2 and t2[0] == 'OP' and t2[1] == ')'):
                raise ValueError("expected )")
            self.next()
            return v
        raise ValueError(f"unexpected token {t}")


def eval_expr(s):
    tokens = tokenize(s)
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
