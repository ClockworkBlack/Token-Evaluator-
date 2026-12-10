import re


def solve(prompt_text):
    n = int(re.search(r"strings of length (\d+)", prompt_text).group(1))
    letters = re.search(r"written with the letters ([A-Z, ]+?) \(", prompt_text).group(1)
    letters = [c for c in letters if c.isalpha()]
    fb = re.search(r"as consecutive letters, overlapping occurrences included: ([A-Z, ]+)\.", prompt_text).group(1)
    forb = [w.strip() for w in fb.split(",")]
    diff = "must not have the same letter at its first and its last position" in prompt_text
    k = max(len(w) for w in forb) - 1
    # state: (first letter, last up-to-k letters)
    cur = {}
    for c in letters:
        if not any(w in c for w in forb):
            cur[(c, c)] = 1
    for _ in range(n - 1):
        nxt = {}
        for (f, t), v in cur.items():
            for c in letters:
                s = t + c
                if any(s.endswith(w) for w in forb):
                    continue
                nt = s[-k:] if k > 0 else ""
                key = (f, nt)
                nxt[key] = nxt.get(key, 0) + v
        cur = nxt
    total = 0
    for (f, t), v in cur.items():
        if diff and n > 0 and t[-1:] == f:
            continue
        total += v
    return "Counted by DP.\nANSWER: %d" % total
