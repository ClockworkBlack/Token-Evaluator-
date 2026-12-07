def tokenize(s):
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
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
            tokens.append(s[i:j])
            i = j
            continue
        if s[i:i + 2] == '**':
            tokens.append('**')
            i += 2
            continue
        if s[i:i + 2] == '//':
            tokens.append('//')
            i += 2
            continue
        if c in '+-*/%()':
            tokens.append(c)
            i += 1
            continue
        raise ValueError(f"Invalid character: {c!r}")
    return tokens


class _Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def peek(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def advance(self):
        tok = self.peek()
        self.pos += 1
        return tok

    def parse(self):
        if not self.tokens:
            raise ValueError("Empty expression")
        result = self.parse_expr()
        if self.pos != len(self.tokens):
            raise ValueError(f"Unexpected token: {self.peek()!r}")
        return result

    def parse_expr(self):
        val = self.parse_term()
        while self.peek() in ('+', '-'):
            op = self.advance()
            rhs = self.parse_term()
            val = val + rhs if op == '+' else val - rhs
        return val

    def parse_term(self):
        val = self.parse_unary()
        while self.peek() in ('*', '/', '//', '%'):
            op = self.advance()
            rhs = self.parse_unary()
            if op == '*':
                val = val * rhs
            elif op == '/':
                val = val / rhs
            elif op == '//':
                val = val // rhs
            else:
                val = val % rhs
        return val

    def parse_unary(self):
        if self.peek() in ('+', '-'):
            op = self.advance()
            val = self.parse_unary()
            return val if op == '+' else -val
        return self.parse_power()

    def parse_power(self):
        base = self.parse_atom()
        if self.peek() == '**':
            self.advance()
            exponent = self.parse_unary()
            return base ** exponent
        return base

    def parse_atom(self):
        tok = self.peek()
        if tok is None:
            raise ValueError("Unexpected end of expression")
        if tok == '(':
            self.advance()
            val = self.parse_expr()
            if self.peek() != ')':
                raise ValueError("Expected closing parenthesis")
            self.advance()
            return val
        if tok[0].isdigit():
            self.advance()
            return float(tok) if '.' in tok else int(tok)
        raise ValueError(f"Unexpected token: {tok!r}")


def eval_expr(s):
    tokens = tokenize(s)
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
