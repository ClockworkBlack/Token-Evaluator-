"""Answers for tasks H1-H5."""

import operator

# ---------------------------------------------------------------------------
# H5: eval_expr
# ---------------------------------------------------------------------------

_WS = " \t\n\r\f\v"

# Python precedence: + - (binary) < * / // % < unary + - < **
_BINARY_PREC = {"+": 1, "-": 1, "*": 2, "/": 2, "//": 2, "%": 2, "**": 4}
_UNARY_PREC = 3

_BINOPS = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
    "/": operator.truediv,
    "//": operator.floordiv,
    "%": operator.mod,
    "**": operator.pow,
}


def _prec(op):
    if op in ("u+", "u-"):
        return _UNARY_PREC
    return _BINARY_PREC[op]


def _tokenize(s):
    if not isinstance(s, str):
        raise TypeError("expression must be a string")
    tokens = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c in _WS:
            i += 1
            continue
        if "0" <= c <= "9":
            j = i
            while j < n and "0" <= s[j] <= "9":
                j += 1
            if j < n and s[j] == ".":
                k = j + 1
                while k < n and "0" <= s[k] <= "9":
                    k += 1
                if k == j + 1:
                    raise ValueError("malformed number at position %d" % i)
                tokens.append(("num", float(s[i:k])))
                i = k
            else:
                tokens.append(("num", int(s[i:j])))
                i = j
            continue
        if c == "*" or c == "/":
            if i + 1 < n and s[i + 1] == c:
                tokens.append(("op", c * 2))
                i += 2
            else:
                tokens.append(("op", c))
                i += 1
            continue
        if c == "+" or c == "-" or c == "%":
            tokens.append(("op", c))
            i += 1
            continue
        if c == "(" or c == ")":
            tokens.append((c, c))
            i += 1
            continue
        raise ValueError("unexpected character %r at position %d" % (c, i))
    return tokens


def _to_rpn(tokens):
    """Shunting-yard conversion with full syntax validation (no recursion)."""
    out = []
    stack = []
    expect_operand = True
    for kind, val in tokens:
        if expect_operand:
            if kind == "num":
                out.append(("num", val))
                expect_operand = False
            elif kind == "(":
                stack.append("(")
            elif kind == "op" and val in ("+", "-"):
                stack.append("u" + val)
            else:
                raise ValueError("expected an operand")
        else:
            if kind == "op":
                p = _BINARY_PREC[val]
                while stack and stack[-1] != "(":
                    tp = _prec(stack[-1])
                    if tp > p or (tp == p and val != "**"):
                        out.append(("op", stack.pop()))
                    else:
                        break
                stack.append(val)
                expect_operand = True
            elif kind == ")":
                while stack and stack[-1] != "(":
                    out.append(("op", stack.pop()))
                if not stack:
                    raise ValueError("unbalanced ')'")
                stack.pop()
            else:
                raise ValueError("expected an operator")
    if expect_operand:
        raise ValueError("incomplete expression")
    while stack:
        op = stack.pop()
        if op == "(":
            raise ValueError("unbalanced '('")
        out.append(("op", op))
    return out


def _eval_rpn(rpn):
    st = []
    for kind, val in rpn:
        if kind == "num":
            st.append(val)
        elif val == "u-":
            st.append(-st.pop())
        elif val == "u+":
            st.append(+st.pop())
        else:
            b = st.pop()
            a = st.pop()
            st.append(_BINOPS[val](a, b))
    if len(st) != 1:
        raise ValueError("malformed expression")
    return st[0]


def eval_expr(s):
    """Evaluate an arithmetic expression with Python semantics."""
    rpn = _to_rpn(_tokenize(s))
    return _eval_rpn(rpn)


# ---------------------------------------------------------------------------
# Answers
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
