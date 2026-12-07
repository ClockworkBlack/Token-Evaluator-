def eval_expr(s):
    if not isinstance(s, str):
        raise ValueError("expected a string")
    DIGITS = "0123456789"
    tokens = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == " ":
            i += 1
        elif c in DIGITS:
            j = i
            while j < n and s[j] in DIGITS:
                j += 1
            if j < n and s[j] == ".":
                j += 1
                if j >= n or s[j] not in DIGITS:
                    raise ValueError("malformed number")
                while j < n and s[j] in DIGITS:
                    j += 1
                tokens.append(("num", float(s[i:j])))
            else:
                tokens.append(("num", int(s[i:j])))
            i = j
        elif s.startswith("**", i):
            tokens.append(("op", "**"))
            i += 2
        elif s.startswith("//", i):
            tokens.append(("op", "//"))
            i += 2
        elif c in "+-*/%()":
            tokens.append(("op", c))
            i += 1
        else:
            raise ValueError("bad character: %r" % c)

    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def advance():
        pos[0] += 1

    def atom():
        t = peek()
        if t is None:
            raise ValueError("unexpected end of input")
        if t[0] == "num":
            advance()
            return t[1]
        if t == ("op", "("):
            advance()
            v = expr()
            if peek() != ("op", ")"):
                raise ValueError("missing closing parenthesis")
            advance()
            return v
        raise ValueError("unexpected token: %r" % (t,))

    def power():
        v = atom()
        if peek() == ("op", "**"):
            advance()
            return v ** factor()
        return v

    def factor():
        t = peek()
        if t == ("op", "-"):
            advance()
            return -factor()
        if t == ("op", "+"):
            advance()
            return +factor()
        return power()

    def term():
        v = factor()
        while True:
            t = peek()
            if t == ("op", "*"):
                advance()
                v = v * factor()
            elif t == ("op", "/"):
                advance()
                v = v / factor()
            elif t == ("op", "//"):
                advance()
                v = v // factor()
            elif t == ("op", "%"):
                advance()
                v = v % factor()
            else:
                return v

    def expr():
        v = term()
        while True:
            t = peek()
            if t == ("op", "+"):
                advance()
                v = v + term()
            elif t == ("op", "-"):
                advance()
                v = v - term()
            else:
                return v

    result = expr()
    if pos[0] != len(tokens):
        raise ValueError("unexpected trailing tokens")
    return result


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
