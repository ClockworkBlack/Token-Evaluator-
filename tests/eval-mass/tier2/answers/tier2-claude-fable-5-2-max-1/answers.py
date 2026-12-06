"""answers.py - answers for H1-H4 and the H5 expression calculator."""

# ---------------------------------------------------------------------------
# H5: eval_expr
# ---------------------------------------------------------------------------

# Binary operators: symbol -> (precedence, right-associative, function).
_BINARY = {
    "+": (1, False, lambda a, b: a + b),
    "-": (1, False, lambda a, b: a - b),
    "*": (2, False, lambda a, b: a * b),
    "/": (2, False, lambda a, b: a / b),
    "//": (2, False, lambda a, b: a // b),
    "%": (2, False, lambda a, b: a % b),
    "**": (4, True, lambda a, b: a ** b),
}

# Unary signs: symbol -> (precedence, arity, function).  They bind tighter
# than * / // % but looser than **, as in Python:
# -2**2 == -(2**2), 2**-1 == 2**(-1), -7%3 == (-7)%3.
_UNARY = {
    "+": (3, 1, lambda a: +a),
    "-": (3, 1, lambda a: -a),
}

_CHUNK = 512


def _is_digit(ch):
    """True only for the ten ASCII digits (str.isdigit accepts many more)."""
    return "0" <= ch <= "9"


def _to_int(digits):
    """Convert a run of ASCII digits to an int, however long the run is."""
    if len(digits) <= _CHUNK:
        return int(digits)
    value = 0
    for k in range(0, len(digits), _CHUNK):
        chunk = digits[k:k + _CHUNK]
        value = value * 10 ** len(chunk) + int(chunk)
    return value


def eval_expr(s):
    """Return the value (int or float) of the arithmetic expression in s."""
    if not isinstance(s, str):
        raise ValueError("expression must be a string")

    # Phase 1: check the syntax and translate to postfix (shunting-yard).
    # Nothing is computed yet, so malformed input always gives ValueError.
    postfix = []         # numbers and (precedence, arity, function) tuples
    pending = []         # operator stack; None marks an open parenthesis
    want_operand = True  # True where a number, a sign or "(" must come next
    i, n = 0, len(s)
    while i < n:
        ch = s[i]
        if ch == " ":
            i += 1
        elif _is_digit(ch):
            if not want_operand:
                raise ValueError("unexpected number at position %d" % i)
            j = i + 1
            while j < n and _is_digit(s[j]):
                j += 1
            if j < n and s[j] == ".":
                k = j + 1
                while k < n and _is_digit(s[k]):
                    k += 1
                if k == j + 1:
                    raise ValueError(
                        "digit expected after '.' at position %d" % j
                    )
                postfix.append(float(s[i:k]))
                j = k
            else:
                postfix.append(_to_int(s[i:j]))
            i = j
            want_operand = False
        elif ch == "(":
            if not want_operand:
                raise ValueError("unexpected '(' at position %d" % i)
            pending.append(None)
            i += 1
        elif ch == ")":
            if want_operand:
                raise ValueError("unexpected ')' at position %d" % i)
            while pending and pending[-1] is not None:
                postfix.append(pending.pop())
            if not pending:
                raise ValueError("unmatched ')' at position %d" % i)
            pending.pop()
            i += 1
        else:
            op = s[i:i + 2]
            if op != "**" and op != "//":
                op = ch
            if want_operand:
                if op not in _UNARY:
                    raise ValueError("unexpected %r at position %d" % (op, i))
                pending.append(_UNARY[op])
            else:
                if op not in _BINARY:
                    raise ValueError("unexpected %r at position %d" % (op, i))
                prec, right_assoc, func = _BINARY[op]
                while pending and pending[-1] is not None and (
                    pending[-1][0] > prec
                    or (pending[-1][0] == prec and not right_assoc)
                ):
                    postfix.append(pending.pop())
                pending.append((prec, 2, func))
                want_operand = True
            i += len(op)
    if want_operand:
        raise ValueError("incomplete expression")
    while pending:
        entry = pending.pop()
        if entry is None:
            raise ValueError("unmatched '('")
        postfix.append(entry)

    # Phase 2: run the postfix program with Python's own arithmetic, which
    # gives Python's result types and raises ZeroDivisionError by itself.
    values = []
    for item in postfix:
        if type(item) is tuple:
            if item[1] == 2:
                right = values.pop()
                left = values.pop()
                values.append(item[2](left, right))
            else:
                values.append(item[2](values.pop()))
        else:
            values.append(item)
    return values[0]


# ---------------------------------------------------------------------------
# H1-H4
# ---------------------------------------------------------------------------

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
