"""SLIDE: solve the 3x3 sliding puzzle in exactly its optimal number of moves (search with spatial state).

Goal is `1 2 3 / 4 5 6 / 7 8 _`. A move is named by the direction the EMPTY cell travels (U, D, L, R). The prompt gives
the start board and the exact optimal length d, and asks for one move sequence of exactly d moves.
Levels: d = 4, 7, 10, 13, 16, 19, 22, 25; beyond that 28 (level 9), 30 (level 10) and 31 (level 11 and higher).
31 is the maximum distance of the 8-puzzle, so the table stops there; levels above 11 repeat d = 31.
The start state is picked by the seed from the deterministically sorted list of ALL states at distance d (a BFS from the
goal over all 181,440 reachable states, cached in the process).
In the head: a search with look-ahead and backtracking over a spatial state; the length d means every wasted move fails.
Check: letters UDLR only (case, spaces, commas ignored), exactly d moves, every move legal, ends at the goal. Any such
sequence is accepted (a sequence of d moves that reaches the goal is optimal by definition of d).
Two-way key: the BFS distance table against an independent bidirectional BFS from the start state (list based, meeting in
the middle), for every selfcheck instance; plus a replay of the reference answer on the rendered board.
"""
import re

from rng import R, EPOCH

NAME = "slide"
TITLE = "Slide the tiles home"
SKILL = "search with spatial state"
ANSWER_KIND = "line"

_D = {1: 4, 2: 7, 3: 10, 4: 13, 5: 16, 6: 19, 7: 22, 8: 25, 9: 28, 10: 30}
MAX_D = 31
GOAL = "12345678_"
# direction the empty cell travels: (row delta, col delta)
_DIRS = (("U", -1, 0), ("D", 1, 0), ("L", 0, -1), ("R", 0, 1))


def knobs(level):
    level = max(1, int(level))
    return {"d": _D.get(level, MAX_D)}


def _step(state, letter):
    """State after moving the empty cell in direction `letter`, or None when that is illegal."""
    e = state.index("_")
    r, c = divmod(e, 3)
    for ch, dr, dc in _DIRS:
        if ch == letter:
            nr, nc = r + dr, c + dc
            if not (0 <= nr < 3 and 0 <= nc < 3):
                return None
            t = nr * 3 + nc
            s = list(state)
            s[e], s[t] = s[t], s[e]
            return "".join(s)
    return None


def _neighbours(state):
    out = []
    for ch, _, _ in _DIRS:
        n = _step(state, ch)
        if n is not None:
            out.append((ch, n))
    return out


_TABLE = {}


def _table():
    """Distance of every reachable state to the goal (cached)."""
    if not _TABLE:
        _TABLE[GOAL] = 0
        frontier = [GOAL]
        d = 0
        while frontier:
            d += 1
            nxt = []
            for s in frontier:
                for _, n in _neighbours(s):
                    if n not in _TABLE:
                        _TABLE[n] = d
                        nxt.append(n)
            frontier = nxt
    return _TABLE


_LEVELS = {}


def _states_at(d):
    if d not in _LEVELS:
        _LEVELS[d] = sorted(s for s, v in _table().items() if v == d)
    return _LEVELS[d]


def _optimal(start):
    """One optimal move string (first improving move in U, D, L, R order)."""
    t = _table()
    s, out = start, []
    while t[s] > 0:
        for ch, n in _neighbours(s):
            if t[n] == t[s] - 1:
                out.append(ch)
                s = n
                break
    return "".join(out)


def _replay(start, moves):
    """Final state after the moves, or None if one is illegal."""
    s = start
    for ch in moves:
        s = _step(s, ch)
        if s is None:
            return None
    return s


_OPP = {"U": "D", "D": "U", "L": "R", "R": "L"}


def _longer(start, sol):
    """A correct but longer solution: two cancelling moves inserted where the first is legal."""
    s = start
    for i in range(len(sol) + 1):
        for ch, n in _neighbours(s):
            if i < len(sol) and ch == _OPP[sol[i]]:
                continue  # keep it simple: do not shorten into the solution itself
            cand = sol[:i] + ch + _OPP[ch] + sol[i:]
            if _replay(start, cand) == GOAL:
                return cand
        if i < len(sol):
            s = _step(s, sol[i])
    return sol + "UD" if _replay(start, sol + "UD") == GOAL else sol + "LR"


def _rendered(state):
    return "\n".join(" ".join(state[3 * r:3 * r + 3]) for r in range(3))


def _wrongs(start, sol):
    out = [("last move removed", sol[:-1]), ("longer solution", _longer(start, sol))]
    rev = sol[::-1]
    if _replay(start, rev) != GOAL or len(rev) != len(sol):
        out.append(("moves in reverse order", rev))
    return out


def generate(level, seed):
    d = knobs(level)["d"]
    r = R("tier4", EPOCH, NAME, level, seed)
    pool = _states_at(d)
    start = pool[r.below(len(pool))]
    sol = _optimal(start)
    ws = _wrongs(start, sol)
    prompt = ("A 3x3 sliding puzzle holds the tiles 1 to 8 and one empty cell, shown as `_`. A move slides one "
              "neighbouring tile into the empty cell. A move is named by the direction the EMPTY cell travels: U, D, "
              "L or R. For example, if the empty cell is in the centre, U swaps it with the tile above it, D with the "
              "tile below, L with the tile to its left and R with the tile to its right. A move that would take the "
              "empty cell off the board is not allowed.\n\n"
              "Start:\n%s\n\nGoal:\n%s\n\n"
              "The shortest possible solution has exactly %d moves. Give one sequence of exactly %d moves that turns "
              "the start into the goal, as the letters U, D, L, R written one after another. "
              "Finish with one line, for example: `ANSWER: UDLRUDLR`\n") % (
        _rendered(start), _rendered(GOAL), d, d)
    key = {"start": start, "d": d, "sol": sol, "wrong": [[lab, a] for lab, a in ws]}
    return {"prompt": prompt, "key": key, "meta": dict(knobs(level), chars=len(prompt), start=start)}


def check(key, answer):
    try:
        text = str(answer).upper()
        text = re.sub(r"[\s,`'\"]", "", text)
        if not text:
            return False, "no moves found"
        if re.search(r"[^UDLR]", text):
            return False, "only the letters U, D, L, R are allowed"
        if len(text) != key["d"]:
            return False, "wrong number of moves"
        s = key["start"]
        for i, ch in enumerate(text):
            s = _step(s, ch)
            if s is None:
                return False, "move %d is illegal" % (i + 1)
        if s != GOAL:
            return False, "does not end at the goal"
        return True, "ok"
    except Exception as e:  # never raise
        return False, "unreadable answer (%s)" % type(e).__name__


def reference(key):
    return key["sol"]


def wrong(key):
    return [(lab, ans) for lab, ans in key["wrong"]]


def _bidir(start, goal):
    """Independent check: bidirectional BFS on tuples of ints, no shared code with the table."""
    a, b = tuple(0 if ch == "_" else int(ch) for ch in start), tuple(0 if ch == "_" else int(ch) for ch in goal)
    if a == b:
        return 0

    def expand(layer, seen):
        nxt = []
        for st in layer:
            z = st.index(0)
            for t in ((z - 3) if z > 2 else None, (z + 3) if z < 6 else None,
                      (z - 1) if z % 3 else None, (z + 1) if z % 3 != 2 else None):
                if t is None:
                    continue
                l = list(st)
                l[z], l[t] = l[t], l[z]
                l = tuple(l)
                if l not in seen:
                    nxt.append(l)
                    seen[l] = None
        return nxt
    sa, sb = {a: 0}, {b: 0}
    fa, fb = [a], [b]
    da = db = 0
    while fa and fb:
        if len(fa) <= len(fb):
            fa = expand(fa, sa)
            da += 1
            for k in fa:
                sa[k] = da
            if any(k in sb for k in fa):
                return _meet(sa, sb, fa)
        else:
            fb = expand(fb, sb)
            db += 1
            for k in fb:
                sb[k] = db
            if any(k in sa for k in fb):
                return _meet(sa, sb, fb)
    return -1


def _meet(sa, sb, layer):
    return min(sa[k] + sb[k] for k in layer if k in sa and k in sb)


def selfcheck(levels=(1, 2, 3, 4), seeds=(1, 2)):
    fails = []
    for level in levels:
        for seed in seeds:
            tag = "%s L%s s%s" % (NAME, level, seed)
            a, b = generate(level, seed), generate(level, seed)
            if a != b:
                fails.append(tag + ": not deterministic")
            key = a["key"]
            if _table()[key["start"]] != key["d"] or len(key["sol"]) != key["d"]:
                fails.append(tag + ": table distance differs from d")
            bd = _bidir(key["start"], GOAL)
            if bd != key["d"]:
                fails.append(tag + ": bidirectional BFS gives %s, table says %s" % (bd, key["d"]))
            m = re.search(r"Start:\n(.*?)\n\nGoal:\n(.*?)\n\n", a["prompt"], re.S)
            if m is None or m.group(1).replace(" ", "").replace("\n", "") != key["start"] \
                    or m.group(2).replace(" ", "").replace("\n", "") != GOAL:
                fails.append(tag + ": rendered board differs from the key")
            elif _replay(m.group(1).replace(" ", "").replace("\n", ""), reference(key)) != GOAL:
                fails.append(tag + ": reference does not solve the rendered board")
            if not check(key, reference(key))[0]:
                fails.append(tag + ": reference rejected")
            if not check(key, " ".join(reference(key).lower()))[0] or not check(key, ",".join(reference(key)))[0]:
                fails.append(tag + ": form variants rejected")
            ws = wrong(key)
            if len(ws) < 2:
                fails.append(tag + ": fewer than 2 wrong answers")
            for lab, ans in ws:
                if check(key, ans)[0]:
                    fails.append(tag + ": wrong answer accepted (%s)" % lab)
            if check(key, "")[0] or check(key, None)[0] or check(key, "UUUU?")[0]:
                fails.append(tag + ": junk accepted")
            if reference(key) in a["prompt"]:
                fails.append(tag + ": the answer occurs in the prompt")
    return fails


if __name__ == "__main__":
    f = selfcheck()
    print("selfcheck %s: %s" % (NAME, "OK" if not f else "; ".join(f)))
    raise SystemExit(1 if f else 0)
