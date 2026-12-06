DIGITS = "0123456789"


def _tokenize(s):
    if not isinstance(s, str):
        raise ValueError("expression must be a string")
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == " ":
            i += 1
            continue
        if c in DIGITS:
            j = i
            while j < n and s[j] in DIGITS:
                j += 1
            is_float = False
            if j < n and s[j] == ".":
                j += 1
                k = j
                while j < n and s[j] in DIGITS:
                    j += 1
                if j == k:
                    raise ValueError("malformed number: trailing dot")
                is_float = True
            text = s[i:j]
            tokens.append(("num", float(text) if is_float else int(text)))
            i = j
            continue
        if s.startswith("**", i) or s.startswith("//", i):
            tokens.append((s[i:i + 2], None))
            i += 2
            continue
        if c in "+-*/%()":
            tokens.append((c, None))
            i += 1
            continue
        raise ValueError("unexpected character: %r" % c)
    return tokens


class _Parser:
    # Grammar (Python precedence and associativity):
    #   expr   := term (('+' | '-') term)*
    #   term   := factor (('*' | '/' | '//' | '%') factor)*
    #   factor := ('+' | '-') factor | power
    #   power  := atom ('**' factor)?
    #   atom   := NUMBER | '(' expr ')'

    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def peek(self):
        if self.pos < len(self.tokens):
            return self.tokens[self.pos][0]
        return None

    def advance(self):
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def parse_expr(self):
        value = self.parse_term()
        while self.peek() in ("+", "-"):
            op = self.advance()[0]
            right = self.parse_term()
            value = value + right if op == "+" else value - right
        return value

    def parse_term(self):
        value = self.parse_factor()
        while self.peek() in ("*", "/", "//", "%"):
            op = self.advance()[0]
            right = self.parse_factor()
            if op == "*":
                value = value * right
            elif op == "/":
                value = value / right
            elif op == "//":
                value = value // right
            else:
                value = value % right
        return value

    def parse_factor(self):
        if self.peek() in ("+", "-"):
            op = self.advance()[0]
            value = self.parse_factor()
            return value if op == "+" else -value
        return self.parse_power()

    def parse_power(self):
        base = self.parse_atom()
        if self.peek() == "**":
            self.advance()
            exponent = self.parse_factor()
            return base ** exponent
        return base

    def parse_atom(self):
        kind = self.peek()
        if kind == "num":
            return self.advance()[1]
        if kind == "(":
            self.advance()
            value = self.parse_expr()
            if self.peek() != ")":
                raise ValueError("missing closing parenthesis")
            self.advance()
            return value
        raise ValueError("unexpected or missing token")


def eval_expr(s):
    tokens = _tokenize(s)
    parser = _Parser(tokens)
    value = parser.parse_expr()
    if parser.pos != len(tokens):
        raise ValueError("unexpected trailing tokens")
    return value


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
