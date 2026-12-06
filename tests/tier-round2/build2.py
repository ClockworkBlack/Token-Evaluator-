#!/usr/bin/env python3
"""Build the harder round-2 tier test: writes /home/claude/tier-test2/TASKS.md and keys.json next to this file."""
import contextlib
import io
import itertools
import json
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = "/home/claude/tier-test2"
os.makedirs(OUT, exist_ok=True)
keys = {}


# ---------------- H1: resource-constrained schedule whose optimum beats both simple lower bounds
def optimum(dur, pre, workers):
    best = 10 ** 9
    for order in itertools.permutations(dur):
        pos = {j: i for i, j in enumerate(order)}
        if any(pos[p] > pos[j] for j in dur for p in pre[j]):
            continue
        free, end = [0] * workers, {}
        for j in order:
            ready = max([end[p] for p in pre[j]] or [0])
            w = min(range(workers), key=lambda k: max(free[k], ready))
            end[j] = free[w] = max(free[w], ready) + dur[j]
        best = min(best, max(end.values()))
    return best


def critical(dur, pre):
    memo = {}

    def f(j):
        if j not in memo:
            memo[j] = dur[j] + max([f(p) for p in pre[j]] or [0])
        return memo[j]
    return max(f(j) for j in dur)


rng = random.Random(11)
names = "ABCDEFGHI"
while True:
    dur = {n: rng.randint(2, 7) for n in names}
    pre = {}
    for i, n in enumerate(names):
        cands = list(names[:i])
        pre[n] = "".join(sorted(rng.sample(cands, min(len(cands), rng.choice([0, 1, 1, 2])))))
    lb = max(critical(dur, pre), -(-sum(dur.values()) // 2))
    if critical(dur, pre) >= sum(dur.values()) * 0.45:
        opt = optimum(dur, pre, 2)
        if opt >= lb + 1:
            break
keys["h1"] = opt
h1_rows = "\n".join("| %s | %d | %s |" % (n, dur[n], ", ".join(pre[n]) or "none") for n in names)
h1_note = "critical path %d, work/2 = %.1f, optimum %d" % (critical(dur, pre), sum(dur.values()) / 2, opt)

# ---------------- H2: ordering puzzle with a unique solution
people = ["Ana", "Ben", "Cy", "Dee", "Eli", "Fay", "Gus"]
rng = random.Random(5)
target = people[:]
rng.shuffle(target)
pos = {p: i for i, p in enumerate(target)}
pool = []
for a, b in itertools.permutations(people, 2):
    pool.append(("%s presents some time before %s." % (a, b), lambda o, a=a, b=b: o.index(a) < o.index(b)))
    pool.append(("%s does not present immediately before or after %s." % (a, b),
                 lambda o, a=a, b=b: abs(o.index(a) - o.index(b)) != 1))
    pool.append(("Exactly two people present between %s and %s." % (a, b),
                 lambda o, a=a, b=b: abs(o.index(a) - o.index(b)) == 3))
for a in people:
    pool.append(("%s presents neither first nor last." % a, lambda o, a=a: o.index(a) not in (0, 6)))
    pool.append(("%s presents in an even-numbered slot." % a, lambda o, a=a: o.index(a) % 2 == 1))
true = [c for c in pool if c[1](target)]
rng.shuffle(true)
true.sort(key=lambda c: "some time before" in c[0])  # prefer the less direct clue types first
chosen, sols = [], list(itertools.permutations(people))
for c in true:
    left = [s for s in sols if c[1](list(s))]
    if len(left) < len(sols):
        chosen.append(c)
        sols = left
    if len(sols) == 1:
        break
for c in chosen[:]:  # drop clues that are not needed
    rest = [x for x in chosen if x is not c]
    if sum(all(x[1](list(s)) for x in rest) for s in itertools.permutations(people)) == 1:
        chosen = rest
assert sum(all(x[1](list(s)) for x in chosen) for s in itertools.permutations(people)) == 1
keys["h2"] = target
h2_clues = "\n".join("- " + c[0] for c in chosen)

# ---------------- H3: trace a program
PROGRAM = '''def make():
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
'''
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    exec(PROGRAM, {})
keys["h3"] = buf.getvalue().splitlines()

# ---------------- H4: weighted total
ROWS = [(12, 41200, 0, 310), (4, 1850, 41200, 95), (6, 2240, 43050, 720), (3, 960, 45290, 60),
        (9, 15300, 46250, 1480), (2, 480, 61550, 35), (5, 3120, 62030, 890), (7, 770, 65150, 240)]
keys["h4"] = sum(i + 2 * w + r // 10 + 5 * o for i, w, r, o in ROWS)
h4_rows = "\n".join("| %d | %d | %d | %d | %d |" % ((n + 1,) + row) for n, row in enumerate(ROWS))

json.dump(keys, open(os.path.join(HERE, "keys.json"), "w"), indent=1)
open(os.path.join(OUT, "TASKS.md"), "w").write('''# Five tasks

Write ONE file named `answers.py` in the folder you were given. It must define the function for H5 and a dict `ANSWERS` for H1-H4. Use exactly one tool call (the Write). Do not run code, do not use any other tool, and do not read any other file: reason everything out yourself.

## H1. Project plan

Nine jobs, two workers. Each job runs without interruption on one worker, a worker does one job at a time, and a job can start only after all its prerequisites have finished. What is the minimum total elapsed time in hours to finish all jobs? Answer with an integer.

| Job | Hours | Prerequisites |
|---|---|---|
%s

## H2. Running order

Seven people present one after another in slots 1 to 7. Find the order.

%s

Answer with the list of names from slot 1 to slot 7.

## H3. What does this print?

Give the exact output of this Python 3 program as a list of strings, one per printed line.

```python
%s```

## H4. Weighted usage

Eight requests used the tokens below. Weighted usage counts each input token as 1, each cache-write token as 2, each cache-read token as 0.1 and each output token as 5. What is the total weighted usage of all eight requests? Answer with an integer.

| Request | Input | Cache write | Cache read | Output |
|---|---|---|---|---|
%s

## H5. eval_expr(s: str)

Evaluate an arithmetic expression given as a string and return an int or float.

- Numbers: ASCII digits with an optional fraction, such as `42` or `3.25`. No exponent notation, no leading or trailing dot.
- Binary operators `+ - * / // %% **`, unary `+` and `-`, parentheses, and spaces between tokens.
- Results, precedence and associativity exactly as in Python: `-2**2` is -4, `2**3**2` is 512, `2**-1` is 0.5, `7//-2` is -4, `-7%%3` is 2, `1/2` is 0.5, `4/2` is 2.0.
- Malformed input raises ValueError. Division or modulo by zero raises ZeroDivisionError.
- Do not use eval, exec, compile or the ast module.

## Format of answers.py

```python
def eval_expr(s): ...
ANSWERS = {"h1": 0, "h2": ["name", "..."], "h3": ["line 1", "..."], "h4": 0}   # replace with your answers
```
''' % (h1_rows, h2_clues, PROGRAM, h4_rows))
print("H1:", h1_note, "| H2 clues:", len(chosen), "| keys:", json.dumps(keys))
