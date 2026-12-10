"""ORDER: relational reasoning with global consistency (find the one statement that breaks a race order).

N people finished a race with no ties. M statements "S7: Kova finished before Mira." are given; they cannot all be
true, but removing exactly one statement makes the rest consistent, and removing any other statement does not.
Answer: the label of that statement, e.g. `ANSWER: S17`.
Levels (N people, M statements, shortest cycle through the planted statement at least c):
(6,10,3) (9,16,4) (14,26,5) (22,42,7) (34,68,9) (52,110,12) (80,170,16) (120,260,20); beyond level 8 each of
N, M and c grows x1.5 per level.
Build: a hidden total order; forward statements mostly between people 1 to 3 places apart (so chains are long), a
few 4 to 6 apart; then one planted backward statement joins the ends of a long forward chain with redundancy.
From level 12 (_build_big; levels 1-11 are unchanged and frozen) random retries almost never give that redundancy,
so the ends are fixed first and every statement that all chains between them use gets a short forward bypass (a
statement on no chain is dropped for each one added, so M stays the same); the same exact checks then apply.
Exhaustively checked: removing statement e leaves the rest consistent if and only if e is the planted one; the
shortest cycle through the planted statement has length >= c; no duplicate statements; no pair stated both ways.
In the head: follow chains of "before" through many people, find the cycle, and see that the cycle has more than one
way around, so the statement to drop is the one that is on every cycle and contradicts the rest.
Wrong answers: another statement on the shortest cycle; a statement that is on no cycle.
Two-way key: for every statement the remove-one test by Kahn's algorithm against DFS colouring (they must agree
and single out the planted statement); the cycle length is re-derived from the rendered prompt text. Up to 3000
statements both tests run on every statement; above that, on every statement of one cycle through the planted
statement (removing any other statement leaves that cycle, so the check stays exhaustive). The generator itself uses
the same cycle argument (_removable_fast), which the selfcheck compares with Kahn's result.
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


def _find_cycle(n, edges):
    """Edge indices of one cycle (the shortest cycle through a DFS back edge), or None if the graph is acyclic."""
    adj = [[] for _ in range(n)]
    for i, (u, v) in enumerate(edges):
        adj[u].append(i)
    colour = [0] * n
    back = -1
    for s in range(n):
        if colour[s] or back >= 0:
            continue
        colour[s] = 1
        stack = [(s, 0)]
        while stack and back < 0:
            u, k = stack.pop()
            if k < len(adj[u]):
                stack.append((u, k + 1))
                i = adj[u][k]
                v = edges[i][1]
                if colour[v] == 1:
                    back = i
                elif colour[v] == 0:
                    colour[v] = 1
                    stack.append((v, 0))
            else:
                colour[u] = 2
    if back < 0:
        return None
    bu, bv = edges[back]
    via = [-1] * n  # edge index used to reach each node in a BFS from bv
    seen = [False] * n
    seen[bv] = True
    q = [bv]
    for u in q:
        if u == bu:
            break
        for i in adj[u]:
            v = edges[i][1]
            if not seen[v]:
                seen[v] = True
                via[v] = i
                q.append(v)
    cyc = [back]
    v = bu
    while v != bv:
        cyc.append(via[v])
        v = edges[via[v]][0]
    return cyc


def _removable_fast(n, edges):
    """Same list as _removable(n, edges, _acyclic_kahn), in near-linear time per candidate: a statement whose removal
    leaves the rest consistent lies on every cycle, so only the edges of one cycle C can qualify (removing any other
    edge leaves C intact); each edge of C is then tested exactly by Kahn's algorithm."""
    cyc = _find_cycle(n, edges)
    if cyc is None:
        return list(range(len(edges)))
    return sorted(e for e in set(cyc) if _acyclic_kahn(n, edges, e))


def _only_removable(n, edges, target):
    """True iff _removable(n, edges, _acyclic_kahn) == [target] (exhaustive by the cycle argument of _removable_fast,
    stopping at the first counter-example)."""
    cyc = _find_cycle(n, edges)
    if cyc is None:
        return len(edges) == 1 and target == 0
    if target not in cyc:
        return False
    for e in cyc:
        if e != target and _acyclic_kahn(n, edges, e):
            return False
    return _acyclic_kahn(n, edges, target)


def _cycle_through(n, edges, k):
    """Edge indices of statement k plus a shortest chain from its head back to its tail (None if there is none)."""
    u0, v0 = edges[k]
    adj = [[] for _ in range(n)]
    for i, (u, v) in enumerate(edges):
        if i != k:
            adj[u].append(i)
    via = [-2] * n
    via[v0] = -1
    q = [v0]
    for u in q:
        for i in adj[u]:
            v = edges[i][1]
            if via[v] == -2:
                via[v] = i
                q.append(v)
    if via[u0] == -2:
        return None
    out = [k]
    v = u0
    while v != v0:
        out.append(via[v])
        v = edges[via[v]][0]
    return out


_FULL_TWO_WAY = 3000  # selfcheck runs the full O(M^2) Kahn and DFS remove-one tests up to this many statements


def _weights_pick(r):
    x = r.below(100)
    if x < 38:
        return 1
    if x < 72:
        return 2
    if x < 90:
        return 3
    return 4 + r.below(3)


def _second_path(n, adj, radj, y, x):
    """Unit-capacity flow from y to x with up to two paths. Returns (True, None) when two edge-disjoint paths exist,
    else (False, S) with S the nodes reachable from y in the residual graph after one path (S holds y, not x, and
    exactly one edge leaves S: the edge every y -> x path uses; when x is not reachable at all, S is the set reachable
    from y and no edge leaves it)."""
    flow = set()
    for _ in range(2):
        par = [-2] * n
        par[y] = -1
        q = [y]
        for u in q:
            if u == x:
                break
            for v in adj[u]:
                if par[v] == -2 and (u, v) not in flow:
                    par[v] = u
                    q.append(v)
            for w in radj[u]:
                if par[w] == -2 and (w, u) in flow:
                    par[w] = u
                    q.append(w)
        if par[x] == -2:
            return False, q
        v = x
        while v != y:
            u = par[v]
            if (v, u) in flow:
                flow.discard((v, u))
            else:
                flow.add((u, v))
            v = u
    return True, None


def _build_big(level, seed):
    """Levels >= _BIG_FROM: the retry loop of _build almost never succeeds at this size (a long random forward chain
    nearly always has some statement that every chain from y to x uses), so build the forward statements as in
    _build, fix the ends y and x, then repair: while one statement is on every chain from y to x (found as the cut of
    a two-path unit flow), add a short forward statement across that cut and drop a statement that is on no chain,
    so M stays fixed. The result is then checked exactly as in _build (remove-one test and cycle length)."""
    kn = knobs(level)
    n, m, c = kn["people"], kn["statements"], kn["cycle_min"]
    root = R("tier4", EPOCH, NAME, level, seed)
    for attempt in range(60):
        r = root.child("big", attempt)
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
        radj = [[] for _ in range(n)]
        for a, b in sorted(fwd):
            adj[a].append(b)
            radj[b].append(a)
        # ends: y early in the hidden order; x at shortest distance a little over c - 1 from y (as the cycles of
        # _build), or, when the chains from y die out before that, at the place where that distance is expected
        y = r.below(max(1, n // 8))
        dist, _ = _bfs(n, adj, y)
        margin = max(2, c // 8)
        xs = [v for v in range(n) if c - 1 + margin <= dist[v] <= c - 1 + 2 * margin]
        if xs:
            x = xs[r.below(len(xs))]
        else:
            top = max(v for v in range(n) if dist[v] >= 0)
            per = float(top - y) / max(1, dist[top]) if top > y else 3.0
            x = min(n - 1, y + int(round((c - 1 + margin + margin // 2) * per)))
        if x - y < c - 1:
            continue
        done = False
        for _ in range(4 * n):
            two, cut = _second_path(n, adj, radj, y, x)
            if two:
                done = True
                break
            ins = [False] * n
            for u in cut:
                ins[u] = True
            # the statement (a, b) every chain uses, if any; a bypass (u, w) with u <= a < b <= w, u in S (reached from
            # y through places <= a, so without (a, b)) and w reaching x (through places >= b) gives a chain that
            # avoids (a, b). With no chain at all, any u in S and w outside S that reaches x add one.
            leave = [(u, v) for u in cut for v in adj[u] if not ins[v]]
            a, b = min(leave) if leave else (n, -1)
            tox, _ = _bfs(n, radj, x)
            opts, tot, span = [], 0, 6
            while not opts and span < 2 * n:
                for u in sorted(cut):
                    if u > a:
                        continue
                    for w in range(max(b, u + 1), min(n, u + span + 1)):
                        if not ins[w] and tox[w] >= 0 and (u, w) not in have and (u, w) != (y, x):
                            wt = {1: 2, 2: 4, 3: 3}.get(w - u, 1)
                            opts.append(((u, w), wt))
                            tot += wt
                span *= 2
            if not opts:
                break
            k = r.below(tot)
            for e, wt in opts:
                k -= wt
                if k < 0:
                    break
            fwd.append(e)
            have.add(e)
            adj[e[0]].append(e[1])
            radj[e[1]].append(e[0])
            # drop a statement on no chain from y to x (that leaves every chain, so every cut, as it was)
            fromy, _ = _bfs(n, adj, y)
            tox, _ = _bfs(n, radj, x)
            off = [f for f in fwd if not (fromy[f[0]] >= 0 and tox[f[1]] >= 0)]
            if len(off) < 4:
                break
            g = off[r.below(len(off))]
            fwd.remove(g)
            have.discard(g)
            adj[g[0]].remove(g[1])
            radj[g[1]].remove(g[0])
        if not done:
            continue
        adj = [[] for _ in range(n)]
        for a, b in sorted(fwd):
            adj[a].append(b)
        fd, par = _bfs(n, adj, y)
        d = fd[x]
        if d < c - 1:
            continue
        edges = list(fwd) + [(x, y)]
        if not _only_removable(n, edges, len(edges) - 1):
            continue
        path = []
        v = x
        while v != y:
            path.append((par[v], v))
            v = par[v]
        on_cycle = path[r.below(len(path))]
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


_BIG_FROM = 12  # levels below keep the original construction (their instances are frozen in the manifest)


def _build(level, seed):
    if level >= _BIG_FROM:
        return _build_big(level, seed)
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
            if not _only_removable(n, edges, len(edges) - 1):  # == (_removable(.., _acyclic_kahn) == [last])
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
            if len(edges) <= _FULL_TWO_WAY:
                rk = _removable(nn, edges, _acyclic_kahn)
                rd = _removable(nn, edges, _acyclic_dfs)
            else:
                # still exhaustive: removing an edge off the cycle Z (the planted statement plus a shortest chain
                # back, from the rendered text) leaves Z, so only Z's edges can qualify; each is tested both ways
                z = _cycle_through(nn, edges, k)
                if z is None or _acyclic_kahn(nn, edges) or _acyclic_dfs(nn, edges):
                    fails.append(tag + ": the statements are consistent as they stand")
                    z = []
                rk = [e for e in sorted(z) if _acyclic_kahn(nn, edges, e)]
                rd = [e for e in sorted(z) if _acyclic_dfs(nn, edges, e)]
            if _removable_fast(nn, edges) != rk:
                fails.append(tag + ": fast remove-one test differs from Kahn")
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
