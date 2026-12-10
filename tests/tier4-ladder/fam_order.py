"""ORDER: relational reasoning with global consistency (find the one statement that breaks a race order).

N people finished a race with no ties. M statements "S7: Kova finished before Mira." are given; they cannot all be
true, but removing exactly one statement makes the rest consistent, and removing any other statement does not.
Answer: the label of that statement, e.g. `ANSWER: S17`.
Levels (N people, M statements, shortest cycle through the planted statement at least c):
(6,10,3) (9,16,4) (14,26,5) (22,42,7) (34,68,9) (52,110,12) (80,170,16) (120,260,20); beyond level 8 each of
N, M and c grows x1.5 per level.
Build: a hidden total order; forward statements mostly between people 1 to 3 places apart (so chains are long), a
few 4 to 6 apart; then one planted backward statement joins the ends of a long forward chain with redundancy.
Exhaustively checked: removing statement e leaves the rest consistent if and only if e is the planted one; the
shortest cycle through the planted statement has length >= c; no duplicate statements; no pair stated both ways.
In the head: follow chains of "before" through many people, find the cycle, and see that the cycle has more than one
way around, so the statement to drop is the one that is on every cycle and contradicts the rest.
Wrong answers: another statement on the shortest cycle; a statement that is on no cycle.
Two-way key: for every statement the remove-one test by Kahn's algorithm against DFS colouring (they must agree
and single out the planted statement); the cycle length is re-derived from the rendered prompt text.
"""
import re

from rng import R, EPOCH

NAME = "order"
TITLE = "Find the statement that breaks the race order"
SKILL = "relational reasoning and global consistency"
ANSWER_KIND = "line"

_TABLE = {1: (6, 10, 3), 2: (9, 16, 4), 3: (14, 26, 5), 4: (22, 42, 7), 5: (34, 68, 9), 6: (52, 110, 12),
          7: (80, 170, 16), 8: (120, 260, 20)}
_ONSETS = ["b", "d", "f", "g", "k", "l", "m", "n", "p", "r", "s", "t", "v", "z"]
_VOWELS = ["a", "e", "i", "o", "u"]
_CODAS = ["", "n", "r", "l", "s", "x", "m", "k"]


def knobs(level):
    level = max(1, int(level))
    if level in _TABLE:
        n, m, c = _TABLE[level]
    else:
        f = 1.5 ** (level - 8)
        n, m, c = [int(round(v * f)) for v in _TABLE[8]]
    return {"people": n, "statements": m, "cycle_min": c}


def _all_names():
    """Deterministic pool of two-syllable names (first syllable CV, second CV plus optional coda)."""
    syl = [o + v for o in _ONSETS for v in _VOWELS]
    out = []
    for a in syl:
        for b in syl:
            if a == b:
                continue
            for cd in _CODAS:
                out.append((a + b + cd).capitalize())
    return out


_POOL = None


def _names(r, n):
    global _POOL
    if _POOL is None:
        _POOL = _all_names()
    return r.sample(_POOL, n)


# ---------------------------------------------------------------- graph helpers (nodes 0..n-1, edges (u, v)=u before v)

def _acyclic_kahn(n, edges, skip=-1):
    indeg = [0] * n
    adj = [[] for _ in range(n)]
    for i, (u, v) in enumerate(edges):
        if i == skip:
            continue
        adj[u].append(v)
        indeg[v] += 1
    stack = [i for i in range(n) if indeg[i] == 0]
    seen = 0
    while stack:
        u = stack.pop()
        seen += 1
        for v in adj[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                stack.append(v)
    return seen == n


def _acyclic_dfs(n, edges, skip=-1):
    adj = [[] for _ in range(n)]
    for i, (u, v) in enumerate(edges):
        if i != skip:
            adj[u].append(v)
    colour = [0] * n  # 0 white, 1 grey, 2 black
    for s in range(n):
        if colour[s]:
            continue
        colour[s] = 1
        stack = [(s, 0)]
        while stack:
            u, i = stack.pop()
            if i < len(adj[u]):
                stack.append((u, i + 1))
                v = adj[u][i]
                if colour[v] == 1:
                    return False
                if colour[v] == 0:
                    colour[v] = 1
                    stack.append((v, 0))
            else:
                colour[u] = 2
    return True


def _bfs(n, adj, src):
    dist = [-1] * n
    par = [-1] * n
    dist[src] = 0
    q = [src]
    for u in q:
        for v in adj[u]:
            if dist[v] < 0:
                dist[v] = dist[u] + 1
                par[v] = u
                q.append(v)
    return dist, par


def _removable(n, edges, fn):
    """Indices e such that removing statement e leaves a consistent set."""
    return [e for e in range(len(edges)) if fn(n, edges, e)]


def _weights_pick(r):
    x = r.below(100)
    if x < 38:
        return 1
    if x < 72:
        return 2
    if x < 90:
        return 3
    return 4 + r.below(3)


def _build(level, seed):
    kn = knobs(level)
    n, m, c = kn["people"], kn["statements"], kn["cycle_min"]
    root = R("tier4", EPOCH, NAME, level, seed)
    for attempt in range(400):
        r = root.child("try", attempt)
        fwd = []
        have = set()
        guard = 0
        while len(fwd) < m - 1 and guard < 100 * m:
            guard += 1
            a = r.below(n)
            b = a + _weights_pick(r)
            if b >= n or (a, b) in have:
                continue
            have.add((a, b))
            fwd.append((a, b))
        if len(fwd) < m - 1:
            continue
        adj = [[] for _ in range(n)]
        for a, b in sorted(fwd):
            adj[a].append(b)
        cands = []
        for y in range(n):
            dist, _ = _bfs(n, adj, y)
            for x in range(n):
                if dist[x] >= c - 1:
                    cands.append((y, x, dist[x]))
        if not cands:
            continue
        r.shuffle(cands)
        for (y, x, d) in cands[:30]:
            if (y, x) in have:
                continue
            edges = list(fwd) + [(x, y)]  # planted statement is the last, shuffled below
            ok = _removable(n, edges, _acyclic_kahn)
            if ok != [len(edges) - 1]:
                continue
            # wrong answers: one on the shortest cycle, one on no cycle
            _, par = _bfs(n, adj, y)
            path = []
            v = x
            while v != y:
                path.append((par[v], v))
                v = par[v]
            on_cycle = path[r.below(len(path))]
            fd, _ = _bfs(n, adj, y)
            radj = [[] for _ in range(n)]
            for a, b in fwd:
                radj[b].append(a)
            bd, _ = _bfs(n, radj, x)
            off = [e for e in sorted(fwd) if not (fd[e[0]] >= 0 and bd[e[1]] >= 0)]
            if not off:
                continue
            off_edge = off[r.below(len(off))]
            return r, fwd, (x, y), on_cycle, off_edge, d + 1
    raise RuntimeError("order: no instance for level %s seed %s" % (level, seed))


def generate(level, seed):
    kn = knobs(level)
    n, m = kn["people"], kn["statements"]
    r, fwd, planted, on_cycle, off_edge, cyc = _build(level, seed)
    nr = r.child("names")
    names = _names(nr, n)  # names[i] is the person who finished in place i+1 (hidden)
    stm = [(a, b) for a, b in fwd] + [planted]
    r.child("shuffle").shuffle(stm)
    lab = {e: "S%d" % (i + 1) for i, e in enumerate(stm)}
    lines = ["%s: %s finished before %s." % (lab[e], names[e[0]], names[e[1]]) for e in stm]
    order = names[:]
    r.child("people").shuffle(order)
    prompt = ("%d people ran a race: %s.\nNobody tied, so each person finished in a different place, and \"A finished "
              "before B\" means A's place was earlier than B's.\nBelow are %d statements, each labelled. They cannot "
              "all be true at once. Exactly one statement can be removed so that all the remaining statements can be "
              "true together (some finishing order satisfies every one of them); removing any other single "
              "statement leaves the rest contradictory.\n\n%s\n\nWhich statement is the one to remove? Give its "
              "label.\nFinish with one line holding just that label, for example: `ANSWER: S%d`\n"
              % (n, ", ".join(order), m, "\n".join(lines), m + 7))
    key = {"label": lab[planted], "n": n, "m": m, "wrong": [["on the shortest cycle", lab[on_cycle]],
                                                           ["on no cycle", lab[off_edge]]]}
    return {"prompt": prompt, "key": key, "meta": dict(kn, cycle=cyc, chars=len(prompt))}


_LAB = re.compile(r"s?\s*(\d+)", re.I)


def check(key, answer):
    try:
        text = str(answer).strip().strip("`'\"*$ ").strip()
        text = re.sub(r"^(?i:answer)\s*:\s*", "", text).strip("`'\"*$ .").strip()
        mt = re.fullmatch(r"[sS]?\s*(\d+)", text)
        if not mt:
            return False, "the answer must be one statement label such as S12"
        got = int(mt.group(1))
        want = int(str(key["label"])[1:])
        return (got == want), ("ok" if got == want else "that statement is not the one to remove")
    except Exception as e:  # never raise
        return False, "unreadable answer (%s)" % type(e).__name__


def reference(key):
    return str(key["label"])


def wrong(key):
    return [(lab, ans) for lab, ans in key["wrong"]]


def _parse(prompt):
    """Re-read the statements from the rendered prompt: returns (names list, edges, labels)."""
    stm = re.findall(r"^S(\d+): (\w+) finished before (\w+)\.$", prompt, re.M)
    names = {}
    for _, a, b in stm:
        for w in (a, b):
            names.setdefault(w, len(names))
    edges = [(names[a], names[b]) for _, a, b in stm]
    labels = ["S" + i for i, _, _ in stm]
    return len(names), edges, labels


def selfcheck(levels=(1, 2, 3, 4), seeds=(1, 2)):
    fails = []
    for level in levels:
        for seed in seeds:
            tag = "%s L%s s%s" % (NAME, level, seed)
            a, b = generate(level, seed), generate(level, seed)
            if a != b:
                fails.append(tag + ": not deterministic")
            key, prompt = a["key"], a["prompt"]
            kn = knobs(level)
            nn, edges, labels = _parse(prompt)
            if len(edges) != kn["statements"] or len(labels) != len(set(labels)):
                fails.append(tag + ": wrong statement count or duplicate labels")
            if nn > kn["people"]:
                fails.append(tag + ": too many names")
            if len(set(edges)) != len(edges):
                fails.append(tag + ": duplicate statement")
            if any((v, u) in set(edges) for u, v in edges):
                fails.append(tag + ": a pair is stated both ways")
            if any(u == v for u, v in edges):
                fails.append(tag + ": self statement")
            k = labels.index(key["label"]) if key["label"] in labels else -1
            if k < 0:
                fails.append(tag + ": planted label missing")
                continue
            rk = _removable(nn, edges, _acyclic_kahn)
            rd = _removable(nn, edges, _acyclic_dfs)
            if rk != rd:
                fails.append(tag + ": Kahn and DFS disagree")
            if rk != [k]:
                fails.append(tag + ": removable set is %s, planted is %d" % (rk, k))
            # shortest cycle through the planted statement, from the rendered text
            adj = [[] for _ in range(nn)]
            for i, (u, v) in enumerate(edges):
                if i != k:
                    adj[u].append(v)
            pu, pv = edges[k]
            dist, _ = _bfs(nn, adj, pv)
            if dist[pu] < 0 or dist[pu] + 1 < kn["cycle_min"]:
                fails.append(tag + ": shortest cycle %s shorter than %d" % (dist[pu] + 1, kn["cycle_min"]))
            if a["meta"]["cycle"] != dist[pu] + 1:
                fails.append(tag + ": meta cycle length differs")
            if not check(key, reference(key))[0]:
                fails.append(tag + ": reference rejected")
            num = key["label"][1:]
            for variant in (key["label"].lower(), num, "`%s`" % key["label"], "ANSWER: %s" % key["label"],
                            " " + key["label"] + " "):
                if not check(key, variant)[0]:
                    fails.append(tag + ": tolerant form rejected: %r" % variant)
            ws = wrong(key)
            if len(ws) < 2:
                fails.append(tag + ": fewer than 2 wrong answers")
            for lab, ans in ws:
                if ans == key["label"] or check(key, ans)[0] or ans not in labels:
                    fails.append(tag + ": wrong answer accepted or invalid (%s)" % lab)
            wi = [labels.index(ans) for _, ans in ws]
            # wrong 0 is on a shortest cycle: removing it must still leave a cycle, and it lies on a path pv -> pu
            d0, _ = _bfs(nn, adj, pv)
            u0, v0 = edges[wi[0]]
            rev = [[] for _ in range(nn)]
            for i, (u, v) in enumerate(edges):
                if i != k:
                    rev[v].append(u)
            dr, _ = _bfs(nn, rev, pu)
            if not (d0[u0] >= 0 and dr[v0] >= 0 and d0[u0] + 1 + dr[v0] == dist[pu]):
                fails.append(tag + ": wrong[0] not on a shortest cycle")
            u1, v1 = edges[wi[1]]
            if d0[u1] >= 0 and dr[v1] >= 0:
                fails.append(tag + ": wrong[1] lies on a cycle")
            for junk in ("", "abc", None, "S", "S1S2", "1 2", "S-3"):
                try:
                    if check(key, junk)[0]:
                        fails.append(tag + ": junk accepted %r" % (junk,))
                except Exception:
                    fails.append(tag + ": check raised")
            if "\n" in key["label"] or prompt != "\n".join(x.rstrip() for x in prompt.split("\n")):
                fails.append(tag + ": trailing spaces in prompt")
    return fails


if __name__ == "__main__":
    f = selfcheck()
    print("selfcheck %s: %s" % (NAME, "OK" if not f else "; ".join(f)))
    raise SystemExit(1 if f else 0)
