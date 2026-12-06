def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("expression must be a string")

    digits = frozenset("0123456789")
    size = len(s)

    # ---- 1. tokenise: ("n", number) | ("o", operator) | ("(", "(") | (")", ")")
    tokens = []
    i = 0
    while i < size:
        ch = s[i]
        if ch == " ":
            i += 1
        elif ch in digits:
            j = i
            while j < size and s[j] in digits:
                j += 1
            if j < size and s[j] == ".":
                k = j + 1
                if k >= size or s[k] not in digits:
                    raise ValueError("malformed number")
                while k < size and s[k] in digits:
                    k += 1
                tokens.append(("n", float(s[i:k])))
                i = k
            else:
                tokens.append(("n", int(s[i:j])))
                i = j
        elif ch == "*":
            if i + 1 < size and s[i + 1] == "*":
                tokens.append(("o", "**"))
                i += 2
            else:
                tokens.append(("o", "*"))
                i += 1
        elif ch == "/":
            if i + 1 < size and s[i + 1] == "/":
                tokens.append(("o", "//"))
                i += 2
            else:
                tokens.append(("o", "/"))
                i += 1
        elif ch == "+" or ch == "-" or ch == "%":
            tokens.append(("o", ch))
            i += 1
        elif ch == "(" or ch == ")":
            tokens.append((ch, ch))
            i += 1
        else:
            raise ValueError("unexpected character %r" % ch)

    # ---- 2. check syntax and convert to postfix (iterative shunting-yard) ----
    # Precedence (low -> high): + -  <  * / // %  <  unary + -  <  **
    # ** is right-associative and its right operand may carry a unary sign,
    # so -2**2 == -4, 2**-1 == 0.5 and 2**3**2 == 512, as in Python.
    prec = {"+": 1, "-": 1, "*": 2, "/": 2, "//": 2, "%": 2,
            "u+": 3, "u-": 3, "**": 4}
    out = []
    ops = []
    want_operand = True
    for kind, val in tokens:
        if want_operand:
            if kind == "n":
                out.append((kind, val))
                want_operand = False
            elif kind == "o" and (val == "+" or val == "-"):
                ops.append("u" + val)
            elif kind == "(":
                ops.append("(")
            else:
                raise ValueError("operand expected")
        elif kind == "o":
            p = prec[val]
            while ops and ops[-1] != "(":
                q = prec[ops[-1]]
                if q > p or (q == p and val != "**"):
                    out.append(("o", ops.pop()))
                else:
                    break
            ops.append(val)
            want_operand = True
        elif kind == ")":
            while ops and ops[-1] != "(":
                out.append(("o", ops.pop()))
            if not ops:
                raise ValueError("unbalanced parentheses")
            ops.pop()
        else:
            raise ValueError("operator expected")
    if want_operand:
        raise ValueError("unexpected end of expression")
    while ops:
        op = ops.pop()
        if op == "(":
            raise ValueError("unbalanced parentheses")
        out.append(("o", op))

    # ---- 3. run the postfix program with Python's own arithmetic ----
    st = []
    for kind, val in out:
        if kind == "n":
            st.append(val)
        elif val == "u-":
            st.append(-st.pop())
        elif val == "u+":
            st.append(+st.pop())
        else:
            b = st.pop()
            a = st.pop()
            if val == "+":
                st.append(a + b)
            elif val == "-":
                st.append(a - b)
            elif val == "*":
                st.append(a * b)
            elif val == "/":
                st.append(a / b)
            elif val == "//":
                st.append(a // b)
            elif val == "%":
                st.append(a % b)
            else:
                st.append(a ** b)
    return st[0]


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
