import re


def _acyclic(nodes, edges):
    indeg = {n: 0 for n in nodes}
    adj = {n: [] for n in nodes}
    for a, b in edges:
        adj[a].append(b)
        indeg[b] += 1
    st = [n for n in nodes if indeg[n] == 0]
    seen = 0
    while st:
        x = st.pop()
        seen += 1
        for y in adj[x]:
            indeg[y] -= 1
            if indeg[y] == 0:
                st.append(y)
    return seen == len(nodes)


def solve(prompt_text):
    m = re.search(r"ran a race: (.*?)\.\n", prompt_text)
    names = [x.strip() for x in m.group(1).split(",")]
    stm = re.findall(r"^(S\d+): (\w+) finished before (\w+)\.$", prompt_text, re.M)
    ok = []
    for lab, a, b in stm:
        edges = [(x, y) for l, x, y in stm if l != lab]
        if _acyclic(names, edges):
            ok.append(lab)
    return "Candidates: %s\nANSWER: %s" % (",".join(ok), ok[0] if ok else "S0")
