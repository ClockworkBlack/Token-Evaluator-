"""Answers for H1-H5."""

# ---------------------------------------------------------------- H5 ------
# Arithmetic expression evaluator (tokenizer + recursive-descent parser).
# No eval/exec/compile/ast.  Parsing builds a tiny tuple tree first, so a
# malformed expression always raises ValueError (even if an earlier
# sub-expression would divide by zero); ZeroDivisionError comes only from
# actually evaluating a well-formed expression.

_DIGITS = frozenset("0123456789")
_SPACE = frozenset(" \t\n\r\f\v")
_SINGLE_OPS = frozenset("+-*/%()")
_MUL_OPS = ("*", "/", "//", "%")


def _tokenize(s):
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch in _SPACE:
            i += 1
            continue
        if ch in _DIGITS:
            j = i
            while j < n and s[j] in _DIGITS:
                j += 1
            if j < n and s[j] == ".":
                k = j + 1
                if k >= n or s[k] not in _DIGITS:
                    raise ValueError("malformed number at position %d" % i)
                while k < n and s[k] in _DIGITS:
                    k += 1
                tokens.append(("num", float(s[i:k])))
                i = k
            else:
                tokens.append(("num", int(s[i:j])))
                i = j
            continue
        if s.startswith("**", i):
            tokens.append(("op", "**"))
            i += 2
            continue
        if s.startswith("//", i):
            tokens.append(("op", "//"))
            i += 2
            continue
        if ch in _SINGLE_OPS:
            tokens.append(("op", ch))
            i += 1
            continue
        raise ValueError("invalid character %r at position %d" % (ch, i))
    return tokens


class _Parser(object):
    def __init__(self, tokens):
        self.toks = tokens
        self.i = 0

    def _peek(self):
        if self.i < len(self.toks):
            return self.toks[self.i]
        return None

    def _is_op(self, *ops):
        t = self._peek()
        return t is not None and t[0] == "op" and t[1] in ops

    # expr := term (('+'|'-') term)*            left associative
    def expr(self):
        node = self.term()
        while self._is_op("+", "-"):
            op = self.toks[self.i][1]
            self.i += 1
            node = ("bin", op, node, self.term())
        return node

    # term := factor (('*'|'/'|'//'|'%') factor)*   left associative
    def term(self):
        node = self.factor()
        while self._is_op(*_MUL_OPS):
            op = self.toks[self.i][1]
            self.i += 1
            node = ("bin", op, node, self.factor())
        return node

    # factor := ('+'|'-') factor | power
    def factor(self):
        if self._is_op("+", "-"):
            op = self.toks[self.i][1]
            self.i += 1
            return ("neg", self.factor()) if op == "-" else ("pos", self.factor())
        return self.power()

    # power := atom ['**' factor]               right associative
    def power(self):
        base = self.atom()
        if self._is_op("**"):
            self.i += 1
            return ("bin", "**", base, self.factor())
        return base

    # atom := NUMBER | '(' expr ')'
    def atom(self):
        t = self._peek()
        if t is None:
            raise ValueError("unexpected end of expression")
        if t[0] == "num":
            self.i += 1
            return ("num", t[1])
        if t[1] == "(":
            self.i += 1
            node = self.expr()
            if not self._is_op(")"):
                raise ValueError("expected ')'")
            self.i += 1
            return node
        raise ValueError("unexpected token %r" % (t[1],))


def _evaluate(node):
    kind = node[0]
    if kind == "num":
        return node[1]
    if kind == "neg":
        return -_evaluate(node[1])
    if kind == "pos":
        return +_evaluate(node[1])
    op = node[1]
    left = _evaluate(node[2])
    right = _evaluate(node[3])
    if op == "+":
        return left + right
    if op == "-":
        return left - right
    if op == "*":
        return left * right
    if op == "/":
        return left / right
    if op == "//":
        return left // right
    if op == "%":
        return left % right
    return left ** right


def eval_expr(s):
    """Evaluate an arithmetic expression string with Python semantics."""
    if not isinstance(s, str):
        raise ValueError("expression must be a string")
    parser = _Parser(_tokenize(s))
    tree = parser.expr()
    if parser.i != len(parser.toks):
        raise ValueError("unexpected trailing token")
    return _evaluate(tree)


# ------------------------------------------------------------- answers ----
# H1: every job except A, B, C needs B finished; B cannot end before hour 11
#     (A then B), and the remaining work D..I totals 22 hours, so two workers
#     need at least 11 more hours -> 22, which is achievable:
#       W1: A 0-5, B 5-11, D 11-13, E 13-16, I 16-22
#       W2: C 0-7, idle 7-11, F 11-14, H 14-18, G 18-22
# H4: 48*1 + 65920*2 + 364520*0.1 + 3830*5 = 48 + 131840 + 36452 + 19150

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
