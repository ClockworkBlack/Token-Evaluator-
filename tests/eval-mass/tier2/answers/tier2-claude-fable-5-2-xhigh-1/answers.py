import operator

_DIGITS = "0123456789"

# Binding strength: binary +,- (1) < *,/,//,% (2) < unary +,- (3) < ** (4, right-assoc)
_BINARY_PREC = {"+": 1, "-": 1, "*": 2, "/": 2, "//": 2, "%": 2, "**": 4}
_UNARY_PREC = 3

_BINARY_FUNCS = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
    "/": operator.truediv,
    "//": operator.floordiv,
    "%": operator.mod,
    "**": operator.pow,
}


def _tokenize(s):
    tokens = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == " ":
            i += 1
        elif c in _DIGITS:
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
                j = k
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
        elif c == "+" or c == "-" or c == "%":
            tokens.append(("op", c))
            i += 1
        elif c == "(" or c == ")":
            tokens.append((c, c))
            i += 1
        else:
            raise ValueError("unexpected character %r at position %d" % (c, i))
    return tokens


def _to_rpn(tokens):
    output = []
    stack = []
    expect_operand = True
    for kind, val in tokens:
        if kind == "num":
            if not expect_operand:
                raise ValueError("unexpected number")
            output.append(("num", val))
            expect_operand = False
        elif kind == "op":
            if expect_operand:
                if val == "+" or val == "-":
                    stack.append(("unary", val))
                else:
                    raise ValueError("unexpected operator %r" % val)
            else:
                prec = _BINARY_PREC[val]
                if val != "**":  # ** is right-associative and binds tightest
                    while stack:
                        tkind, tval = stack[-1]
                        if tkind == "(":
                            break
                        tprec = _UNARY_PREC if tkind == "unary" else _BINARY_PREC[tval]
                        if tprec >= prec:
                            output.append(stack.pop())
                        else:
                            break
                stack.append(("binary", val))
                expect_operand = True
        elif kind == "(":
            if not expect_operand:
                raise ValueError("unexpected '('")
            stack.append(("(", "("))
        else:  # ")"
            if expect_operand:
                raise ValueError("unexpected ')'")
            while stack and stack[-1][0] != "(":
                output.append(stack.pop())
            if not stack:
                raise ValueError("unbalanced ')'")
            stack.pop()
    if expect_operand:
        raise ValueError("incomplete expression")
    while stack:
        top = stack.pop()
        if top[0] == "(":
            raise ValueError("unbalanced '('")
        output.append(top)
    return output


def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("expression must be a string")
    rpn = _to_rpn(_tokenize(s))  # full syntax validation before any evaluation
    vals = []
    for kind, val in rpn:
        if kind == "num":
            vals.append(val)
        elif kind == "unary":
            x = vals.pop()
            vals.append(-x if val == "-" else +x)
        else:
            b = vals.pop()
            a = vals.pop()
            vals.append(_BINARY_FUNCS[val](a, b))
    if len(vals) != 1:
        raise ValueError("malformed expression")
    return vals[0]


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
