import re
from collections import deque


def _grid(text):
    rows = [l.split() for l in text.strip().split("\n")]
    return tuple(0 if c == "_" else int(c) for r in rows for c in r)


def solve(prompt_text):
    s = re.search(r"Start:\n(.*?)\n\nGoal:\n(.*?)\n\n", prompt_text, re.S)
    start, goal = _grid(s.group(1)), _grid(s.group(2))
    steps = {"U": (-1, 0), "D": (1, 0), "L": (0, -1), "R": (0, 1)}
    prev = {start: None}
    q = deque([start])
    while q:
        st = q.popleft()
        if st == goal:
            break
        z = st.index(0)
        r, c = divmod(z, 3)
        for ch, (dr, dc) in steps.items():
            nr, nc = r + dr, c + dc
            if 0 <= nr < 3 and 0 <= nc < 3:
                l = list(st)
                j = nr * 3 + nc
                l[z], l[j] = l[j], l[z]
                t = tuple(l)
                if t not in prev:
                    prev[t] = (st, ch)
                    q.append(t)
    path = []
    st = goal
    while prev[st] is not None:
        st, ch = prev[st]
        path.append(ch)
    p = "".join(reversed(path))
    return "BFS found it.\nANSWER: " + p
