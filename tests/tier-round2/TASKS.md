# Five tasks

Write ONE file named `answers.py` in the folder you were given. It must define the function for H5 and a dict `ANSWERS` for H1-H4. Use exactly one tool call (the Write). Do not run code, do not use any other tool, and do not read any other file: reason everything out yourself.

## H1. Project plan

Nine jobs, two workers. Each job runs without interruption on one worker, a worker does one job at a time, and a job can start only after all its prerequisites have finished. What is the minimum total elapsed time in hours to finish all jobs? Answer with an integer.

| Job | Hours | Prerequisites |
|---|---|---|
| A | 5 | none |
| B | 6 | A |
| C | 7 | none |
| D | 2 | B, C |
| E | 3 | D |
| F | 3 | A, B |
| G | 4 | E, F |
| H | 4 | D |
| I | 6 | D |

## H2. Running order

Seven people present one after another in slots 1 to 7. Find the order.

- Cy does not present immediately before or after Gus.
- Ana does not present immediately before or after Dee.
- Exactly two people present between Dee and Fay.
- Cy does not present immediately before or after Ben.
- Ben does not present immediately before or after Fay.
- Cy presents neither first nor last.
- Ana does not present immediately before or after Cy.
- Exactly two people present between Gus and Ana.
- Ana presents some time before Eli.

Answer with the list of names from slot 1 to slot 7.

## H3. What does this print?

Give the exact output of this Python 3 program as a list of strings, one per printed line.

```python
def make():
    fs = []
    for i in range(3):
        fs.append(lambda x: x + i)
    return fs

def add(item, bucket=[]):
    bucket.append(item)
    return bucket

a = [f(10) for f in make()]
b = add(1); c = add(2, []); d = add(3)
g = (n * n for n in range(4))
first = list(g); second = list(g)
m = {"b": 1, "a": 2}
m["c"] = 0; m["b"] = 5
words = sorted(["pear", "Fig", "apple", "kiwi"], key=len)
print(a)
print(b, c, d, b is d)
print(first, second)
print(list(m), sum(m.values()))
print(words)
print(round(0.5), round(1.5), round(2.5), round(-0.5))
print("abcdef"[4:1:-2], [1, 2, 3][::-1][1:], 7 // -2, -7 % 3)
```

## H4. Weighted usage

Eight requests used the tokens below. Weighted usage counts each input token as 1, each cache-write token as 2, each cache-read token as 0.1 and each output token as 5. What is the total weighted usage of all eight requests? Answer with an integer.

| Request | Input | Cache write | Cache read | Output |
|---|---|---|---|---|
| 1 | 12 | 41200 | 0 | 310 |
| 2 | 4 | 1850 | 41200 | 95 |
| 3 | 6 | 2240 | 43050 | 720 |
| 4 | 3 | 960 | 45290 | 60 |
| 5 | 9 | 15300 | 46250 | 1480 |
| 6 | 2 | 480 | 61550 | 35 |
| 7 | 5 | 3120 | 62030 | 890 |
| 8 | 7 | 770 | 65150 | 240 |

## H5. eval_expr(s: str)

Evaluate an arithmetic expression given as a string and return an int or float.

- Numbers: ASCII digits with an optional fraction, such as `42` or `3.25`. No exponent notation, no leading or trailing dot.
- Binary operators `+ - * / // % **`, unary `+` and `-`, parentheses, and spaces between tokens.
- Results, precedence and associativity exactly as in Python: `-2**2` is -4, `2**3**2` is 512, `2**-1` is 0.5, `7//-2` is -4, `-7%3` is 2, `1/2` is 0.5, `4/2` is 2.0.
- Malformed input raises ValueError. Division or modulo by zero raises ZeroDivisionError.
- Do not use eval, exec, compile or the ast module.

## Format of answers.py

```python
def eval_expr(s): ...
ANSWERS = {"h1": 0, "h2": ["name", "..."], "h3": ["line 1", "..."], "h4": 0}   # replace with your answers
```
