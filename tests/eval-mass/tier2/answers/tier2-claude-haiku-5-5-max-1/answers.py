import operator

_DIGITS = frozenset("0123456789")
_PREC = {"+": 1, "-": 1, "*": 2, "/": 2, "//": 2, "%": 2, "**": 4}
_RIGHT_ASSOC = frozenset(["**"])
_UNARY_PREC = 3  # unary + and - bind tighter than * / // % but looser than **
_FUNCS = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
    "/": operator.truediv,
    "//": operator.floordiv,
    "%": operator.mod,
    "**": operator.pow,
}


def _digits_to_int(digits):
    # int() rejects very long digit strings on recent Pythons, so build the value in chunks
    value = 0
    for start in range(0, len(digits), 9):
        chunk = digits[start:start + 9]
        value = value * 10 ** len(chunk) + int(chunk)
    return value


def _tokenize(s):
    tokens = []
    i, n = 0, len(s)
    while i < n:
        ch = s[i]
        if ch == " ":
            i += 1
        elif ch in _DIGITS:
            start = i
            while i < n and s[i] in _DIGITS:
                i += 1
            if i < n and s[i] == ".":
                i += 1
                frac_start = i
                while i < n and s[i] in _DIGITS:
                    i += 1
                if i == frac_start:
                    raise ValueError("'.' must be followed by digits")
                tokens.append(("num", float(s[start:i])))
            else:
                tokens.append(("num", _digits_to_int(s[start:i])))
        elif ch in "*/" and s.startswith(ch, i + 1):
            tokens.append(("op", ch * 2))
            i += 2
        elif ch in "+-*/%()":
            tokens.append(("op", ch))
            i += 1
        else:
            raise ValueError(f"unexpected character {ch!r}")
    return tokens


def _rpn_name(op):
    return {"u+": "pos", "u-": "neg"}.get(op, op)


def _to_rpn(tokens):
    # Shunting-yard. The whole syntax is checked before anything is evaluated,
    # so malformed input is always a ValueError even if it also contains a division by zero.
    output = []
    stack = []  # pending operators, "(" markers, and "u+" / "u-" for unary signs
    expect_operand = True
    for kind, value in tokens:
        if kind == "num":
            if not expect_operand:
                raise ValueError("two values with no operator between them")
            output.append(("num", value))
            expect_operand = False
        elif value == "(":
            if not expect_operand:
                raise ValueError("'(' directly after a value")
            stack.append("(")
        elif value == ")":
            if expect_operand:
                raise ValueError("')' with no value before it")
            while stack and stack[-1] != "(":
                output.append(("op", _rpn_name(stack.pop())))
            if not stack:
                raise ValueError("')' with no matching '('")
            stack.pop()
        elif expect_operand:
            if value not in ("+", "-"):
                raise ValueError(f"operator {value!r} has no left operand")
            stack.append("u" + value)
        else:
            prec = _PREC[value]
            while stack and stack[-1] != "(":
                top = stack[-1]
                top_prec = _UNARY_PREC if top in ("u+", "u-") else _PREC[top]
                if top_prec > prec or (top_prec == prec and value not in _RIGHT_ASSOC):
                    output.append(("op", _rpn_name(stack.pop())))
                else:
                    break
            stack.append(value)
            expect_operand = True
    if expect_operand:
        raise ValueError("expression is empty or ends without a value")
    while stack:
        top = stack.pop()
        if top == "(":
            raise ValueError("'(' with no matching ')'")
        output.append(("op", _rpn_name(top)))
    return output


def _eval_rpn(rpn):
    values = []
    for kind, item in rpn:
        if kind == "num":
            values.append(item)
        elif item == "neg":
            values.append(-values.pop())
        elif item == "pos":
            values.append(+values.pop())
        else:
            right = values.pop()
            left = values.pop()
            result = _FUNCS[item](left, right)
            if isinstance(result, complex):  # e.g. (-8)**(1/3); the contract is int or float
                raise ValueError("result is not a real number")
            values.append(result)
    return values[0]


def eval_expr(s):
    return _eval_rpn(_to_rpn(_tokenize(s)))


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
