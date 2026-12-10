"""Job scheduler simulation. See README.md."""
import heapq

_heappush = heapq.heappush
_heappop = heapq.heappop

PENDING, READY, RUNNING, DONE, DEAD, CANCELLED = range(6)


def simulate(jobs, workers, age_step, limits=None):
    n = len(jobs)
    if not isinstance(workers, int) or isinstance(workers, bool) or workers < 1:
        raise ValueError("workers must be >= 1")
    if limits is not None:
        for v in limits.values():
            if v < 1:
                raise ValueError("limit below 1")
    index = {}
    for i, j in enumerate(jobs):
        if j["id"] in index:
            raise ValueError("duplicate id")
        index[j["id"]] = i
    deps = []
    dependents = [[] for _ in range(n)]
    for i, j in enumerate(jobs):
        seen = []
        s = set()
        for d in j["deps"]:
            k = index.get(d)
            if k is None:
                raise ValueError("unknown dep")
            if k not in s:
                s.add(k)
                seen.append(k)
                dependents[k].append(i)
        deps.append(seen)
    group = [None] * n
    for i, j in enumerate(jobs):
        g = j.get("group")
        if g is not None:
            if limits is None or g not in limits:
                raise ValueError("group without limit")
            group[i] = g
    remaining = [len(d) for d in deps]
    # cycle check (Kahn)
    rem = remaining[:]
    stack = [i for i in range(n) if rem[i] == 0]
    seen_n = 0
    while stack:
        u = stack.pop()
        seen_n += 1
        for v in dependents[u]:
            rem[v] -= 1
            if rem[v] == 0:
                stack.append(v)
    if seen_n != n:
        raise ValueError("dependency cycle")

    submit = [j["submit"] for j in jobs]
    dur = [j["duration"] for j in jobs]
    prio = [j["priority"] for j in jobs]
    fails = [j["fails"] for j in jobs]
    retries = [j.get("retries", 0) for j in jobs]
    backoff = [j.get("backoff", 0) for j in jobs]
    state = [PENDING] * n
    curkey = [None] * n
    failed = [0] * n
    events = []

    pending = []  # (time, index)
    for i in range(n):
        if remaining[i] == 0:
            pending.append((submit[i], i))
    heapq.heapify(pending)

    running = []  # (end, worker, index)
    free_workers = list(range(workers))  # already a heap
    ready_global = []  # (-(p*A - r), -p, idx)
    group_heaps = {}
    group_run = {}
    if limits:
        for g in limits:
            group_heaps[g] = []
            group_run[g] = 0

    while running or pending:
        T = None
        if running:
            T = running[0][0]
        if pending and (T is None or pending[0][0] < T):
            T = pending[0][0]
        touched_groups = set()
        dead_now = []
        # step 1
        while running and running[0][0] == T:
            _end, w, i = _heappop(running)
            g = group[i]
            if g is not None:
                group_run[g] -= 1
                touched_groups.add(g)
            _heappush(free_workers, w)
            if failed[i] >= fails[i]:
                state[i] = DONE
                events.append([T, "done", jobs[i]["id"], w])
                for k in dependents[i]:
                    remaining[k] -= 1
                    if remaining[k] == 0 and state[k] == PENDING:
                        t = submit[k] if submit[k] > T else T
                        _heappush(pending, (t, k))
            else:
                failed[i] += 1
                events.append([T, "fail", jobs[i]["id"], w])
                if failed[i] > retries[i]:
                    state[i] = DEAD
                    dead_now.append(i)
                else:
                    state[i] = PENDING
                    _heappush(pending, (T + backoff[i] * (1 << (failed[i] - 1)), i))
        # step 2
        if dead_now:
            cancelled = []
            stack = []
            for d in dead_now:
                stack.extend(dependents[d])
            while stack:
                v = stack.pop()
                if state[v] == CANCELLED or state[v] == DEAD:
                    continue
                state[v] = CANCELLED
                cancelled.append(v)
                stack.extend(dependents[v])
            cancelled.sort()
            for v in cancelled:
                events.append([T, "cancel", jobs[v]["id"], None])
        # step 3
        while pending and pending[0][0] <= T:
            _t, i = _heappop(pending)
            if state[i] != PENDING:
                continue
            state[i] = READY
            key = (T - prio[i] * age_step, -prio[i], i)
            curkey[i] = key
            g = group[i]
            if g is None:
                _heappush(ready_global, key)
            else:
                gh = group_heaps[g]
                _heappush(gh, key)
                if gh[0] == key and group_run[g] < limits[g]:
                    _heappush(ready_global, key)
        for g in touched_groups:
            gh = group_heaps[g]
            while gh and (state[gh[0][2]] != READY or curkey[gh[0][2]] != gh[0]):
                _heappop(gh)
            if gh and group_run[g] < limits[g]:
                _heappush(ready_global, gh[0])
        # step 4
        while free_workers and ready_global:
            key = _heappop(ready_global)
            i = key[2]
            if state[i] != READY or curkey[i] != key:
                continue
            g = group[i]
            if g is not None:
                if group_run[g] >= limits[g]:
                    continue
                group_run[g] += 1
            w = _heappop(free_workers)
            state[i] = RUNNING
            events.append([T, "start", jobs[i]["id"], w])
            _heappush(running, (T + dur[i], w, i))
            if g is not None:
                gh = group_heaps[g]
                while gh and (state[gh[0][2]] != READY or curkey[gh[0][2]] != gh[0]):
                    _heappop(gh)
                if gh and group_run[g] < limits[g]:
                    _heappush(ready_global, gh[0])
    return events
