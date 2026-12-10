"""Job scheduler simulation. See README.md."""
from heapq import heappush, heappop


def simulate(jobs, workers, age_step, limits=None):
    n = len(jobs)
    if workers < 1:
        raise ValueError("workers")
    ids = {}
    for i, j in enumerate(jobs):
        if j["id"] in ids:
            raise ValueError("duplicate id")
        ids[j["id"]] = i
    if limits is not None:
        for v in limits.values():
            if v < 1:
                raise ValueError("limit")
    dependents = [[] for _ in range(n)]
    ndeps = [0] * n
    for i, j in enumerate(jobs):
        seen = set()
        for d in j["deps"]:
            k = ids.get(d)
            if k is None:
                raise ValueError("unknown dep")
            if k in seen:
                continue
            seen.add(k)
            dependents[k].append(i)
        ndeps[i] = len(seen)
    group = [None] * n
    for i, j in enumerate(jobs):
        g = j.get("group")
        if g is not None:
            if limits is None or g not in limits:
                raise ValueError("group without limit")
            group[i] = g
    # cycle check (Kahn)
    cnt = ndeps[:]
    stack = [i for i in range(n) if cnt[i] == 0]
    seen_n = 0
    while stack:
        u = stack.pop()
        seen_n += 1
        for v in dependents[u]:
            cnt[v] -= 1
            if cnt[v] == 0:
                stack.append(v)
    if seen_n != n:
        raise ValueError("cycle")

    submit = [j["submit"] for j in jobs]
    dur = [j["duration"] for j in jobs]
    prio = [j["priority"] for j in jobs]
    fails = [j["fails"] for j in jobs]
    maxatt = [j.get("retries", 0) + 1 for j in jobs]
    backoff = [j.get("backoff", 0) for j in jobs]
    attempts = [0] * n
    state = [0] * n  # 0 pending, 1 waiting, 2 running, 3 done, 4 dead, 5 cancelled
    remaining = ndeps[:]

    events = []
    revents = []  # (time, idx)
    for i in range(n):
        if remaining[i] == 0:
            revents.append((submit[i], i))
    revents.sort()  # a sorted list is a valid heap
    ends = []  # (time, worker)
    running_job = [None] * workers
    free = list(range(workers))  # sorted list is a valid heap
    ready = []  # (neg key, -prio, idx)
    parked = {}
    running_g = {}
    if limits:
        for g in limits:
            parked[g] = []
            running_g[g] = 0

    while ends or revents:
        if ends and (not revents or ends[0][0] <= revents[0][0]):
            T = ends[0][0]
        else:
            T = revents[0][0]
        cancelled = []
        # step 1
        while ends and ends[0][0] == T:
            _, w = heappop(ends)
            i = running_job[w]
            running_job[w] = None
            heappush(free, w)
            g = group[i]
            if g is not None:
                running_g[g] -= 1
                pk = parked[g]
                if pk:
                    heappush(ready, heappop(pk))
            attempts[i] += 1
            if attempts[i] > fails[i]:
                state[i] = 3
                events.append([T, "done", jobs[i]["id"], w])
                for d in dependents[i]:
                    remaining[d] -= 1
                    if remaining[d] == 0 and state[d] == 0:
                        s = submit[d]
                        heappush(revents, (s if s > T else T, d))
            else:
                events.append([T, "fail", jobs[i]["id"], w])
                if attempts[i] < maxatt[i]:
                    state[i] = 0
                    heappush(revents, (T + backoff[i] * (1 << (attempts[i] - 1)), i))
                else:
                    state[i] = 4
                    st = [i]
                    while st:
                        u = st.pop()
                        for d in dependents[u]:
                            if state[d] == 0:
                                state[d] = 5
                                cancelled.append(d)
                                st.append(d)
        # step 2
        if cancelled:
            cancelled.sort()
            for d in cancelled:
                events.append([T, "cancel", jobs[d]["id"], None])
        # step 3
        a = age_step
        while revents and revents[0][0] == T:
            _, i = heappop(revents)
            if state[i] != 0:
                continue
            state[i] = 1
            heappush(ready, (T - prio[i] * a, -prio[i], i))
        # step 4
        while free and ready:
            item = heappop(ready)
            i = item[2]
            g = group[i]
            if g is not None and running_g[g] >= limits[g]:
                heappush(parked[g], item)
                continue
            w = heappop(free)
            if g is not None:
                running_g[g] += 1
            state[i] = 2
            running_job[w] = i
            heappush(ends, (T + dur[i], w))
            events.append([T, "start", jobs[i]["id"], w])
    return events
