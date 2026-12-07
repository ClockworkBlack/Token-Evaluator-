# answers.py

_DIGITS = "0123456789"


def _tokenize(s):
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == ' ':
            i += 1
            continue
        if ch in _DIGITS:
            j = i
            while j < n and s[j] in _DIGITS:
                j += 1
            if j < n and s[j] == '.':
                j += 1
                if j >= n or s[j] not in _DIGITS:
                    raise ValueError("invalid number: trailing dot")
                while j < n and s[j] in _DIGITS:
                    j += 1
            text = s[i:j]
            if '.' in text:
                tokens.append(('num', float(text)))
            else:
                tokens.append(('num', int(text)))
            i = j
            continue
        if ch == '.':
            raise ValueError("invalid number: leading dot")
        if s.startswith('**', i):
            tokens.append(('op', '**'))
            i += 2
            continue
        if s.startswith('//', i):
            tokens.append(('op', '//'))
            i += 2
            continue
        if ch in '+-*/%':
            tokens.append(('op', ch))
            i += 1
            continue
        if ch == '(':
            tokens.append(('lp', '('))
            i += 1
            continue
        if ch == ')':
            tokens.append(('rp', ')'))
            i += 1
            continue
        raise ValueError("unexpected character: " + repr(ch))
    return tokens


class _Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def _peek(self):
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return None

    def _advance(self):
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def parse(self):
        value = self._expr()
        if self.pos != len(self.tokens):
            raise ValueError("unexpected trailing input")
        return value

    # expr := term (('+'|'-') term)*   left associative
    def _expr(self):
        value = self._term()
        while True:
            tok = self._peek()
            if tok is not None and tok[0] == 'op' and tok[1] in ('+', '-'):
                self._advance()
                right = self._term()
                if tok[1] == '+':
                    value = value + right
                else:
                    value = value - right
            else:
                return value

    # term := factor (('*'|'/'|'//'|'%') factor)*   left associative
    def _term(self):
        value = self._factor()
        while True:
            tok = self._peek()
            if tok is not None and tok[0] == 'op' and tok[1] in ('*', '/', '//', '%'):
                self._advance()
                right = self._factor()
                op = tok[1]
                if op == '*':
                    value = value * right
                elif op == '/':
                    value = value / right
                elif op == '//':
                    value = value // right
                else:
                    value = value % right
            else:
                return value

    # factor := ('+'|'-') factor | power   (unary binds tighter than * / // %,
    #                                       looser than **)
    def _factor(self):
        tok = self._peek()
        if tok is not None and tok[0] == 'op' and tok[1] in ('+', '-'):
            self._advance()
            operand = self._factor()
            if tok[1] == '-':
                return -operand
            return +operand
        return self._power()

    # power := atom ('**' factor)?   right associative, right side is a factor
    def _power(self):
        base = self._atom()
        tok = self._peek()
        if tok is not None and tok[0] == 'op' and tok[1] == '**':
            self._advance()
            exponent = self._factor()
            return base ** exponent
        return base

    # atom := number | '(' expr ')'
    def _atom(self):
        tok = self._peek()
        if tok is None:
            raise ValueError("unexpected end of input")
        if tok[0] == 'num':
            self._advance()
            return tok[1]
        if tok[0] == 'lp':
            self._advance()
            value = self._expr()
            nxt = self._peek()
            if nxt is None or nxt[0] != 'rp':
                raise ValueError("missing closing parenthesis")
            self._advance()
            return value
        raise ValueError("unexpected token: " + repr(tok))


def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("expression must be a string")
    tokens = _tokenize(s)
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
