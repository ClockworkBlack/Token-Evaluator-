import io, re, contextlib


def solve(prompt_text):
    m = re.search(r"```python\n(.*?)```", prompt_text, re.S)
    code = m.group(1)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        exec(compile(code, "<prog>", "exec"), {"__name__": "prog"})
    out = buf.getvalue().strip().split("\n")[-1]
    return "Ran the program.\nANSWER: " + " ".join(out.split())
