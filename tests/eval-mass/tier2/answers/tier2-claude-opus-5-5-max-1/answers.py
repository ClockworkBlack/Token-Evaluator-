import operator


class _NotAStringError(TypeError, ValueError):
    """Raised for non-string input, which also counts as malformed input."""


_SPACE = frozenset(" \t\n\r\f\v")
_DIGITS = frozenset("0123456789")

# Binary operators: symbol -> (precedence, left associative, function).
_BINARY = {
    "+": (1, True, operator.add),
    "-": (1, True, operator.sub),
    "*": (2, True, operator.mul),
    "/": (2, True, operator.truediv),
    "//": (2, True, operator.floordiv),
    "%": (2, True, operator.mod),
    "**": (4, False, operator.pow),
}

# Unary signs bind tighter than * / // % but looser than a ** to their right,
# as in Python: -2**2 == -(2**2) and 2**-1 == 2**(-1).
_UNARY_PREC = 3
_UNARY = {"u+": operator.pos, "u-": operator.neg}


def _tokenize(s):
    tokens = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c in _SPACE:
            i += 1
        elif c in _DIGITS:
            j = i
            while j < n and s[j] in _DIGITS:
                j += 1
            if j < n and s[j] == ".":
                k = j + 1
                while k < n and s[k] in _DIGITS:
                    k += 1
                if k == j + 1:
                    raise ValueError("number with a trailing dot at position %d" % i)
                tokens.append(("num", float(s[i:k])))
                i = k
            else:
                tokens.append(("num", int(s[i:j])))
                i = j
        elif c == "*" or c == "/":
            if i + 1 < n and s[i + 1] == c:
                tokens.append(("op", c + c))
                i += 2
            else:
                tokens.append(("op", c))
                i += 1
        elif c in "+-%()":
            tokens.append(("op", c))
            i += 1
        else:
            raise ValueError("unexpected character %r at position %d" % (c, i))
    return tokens


def _to_rpn(tokens):
    # Shunting-yard with an operand/operator state machine; the whole input is
    # validated here before any arithmetic happens.
    output = []
    stack = []
    expect_operand = True
    for kind, value in tokens:
        if expect_operand:
            if kind == "num":
                output.append(("num", value))
                expect_operand = False
            elif value == "(":
                stack.append("(")
            elif value == "+" or value == "-":
                stack.append("u" + value)
            else:
                raise ValueError("expected a number, '(' or a sign, got %r" % (value,))
        elif kind == "num" or value == "(":
            raise ValueError("expected an operator or ')', got %r" % (value,))
        elif value == ")":
            while stack and stack[-1] != "(":
                output.append(("op", stack.pop()))
            if not stack:
                raise ValueError("unbalanced ')'")
            stack.pop()
        else:
            prec, left_assoc = _BINARY[value][0], _BINARY[value][1]
            while stack and stack[-1] != "(":
                top = stack[-1]
                top_prec = _UNARY_PREC if top in _UNARY else _BINARY[top][0]
                if top_prec > prec or (top_prec == prec and left_assoc):
                    output.append(("op", stack.pop()))
                else:
                    break
            stack.append(value)
            expect_operand = True
    if expect_operand:
        raise ValueError("incomplete expression")
    while stack:
        top = stack.pop()
        if top == "(":
            raise ValueError("unbalanced '('")
        output.append(("op", top))
    return output


def _run(rpn):
    values = []
    for kind, value in rpn:
        if kind == "num":
            values.append(value)
        elif value in _UNARY:
            values.append(_UNARY[value](values.pop()))
        else:
            right = values.pop()
            left = values.pop()
            values.append(_BINARY[value][2](left, right))
    if len(values) != 1:
        raise ValueError("malformed expression")
    return values[0]


def eval_expr(s):
    """Compute an arithmetic expression string with Python's semantics."""
    if not isinstance(s, str):
        raise _NotAStringError("expression must be a str, not %s" % type(s).__name__)
    return _run(_to_rpn(_tokenize(s)))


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
