"""Job scheduler simulation. See README.md."""
import heapq


def simulate(jobs, workers, age_step, limits=None):
    heappush = heapq.heappush
    heappop = heapq.heappop

    # ---- validation (before anything is simulated) ----
    if not isinstance(workers, int) or isinstance(workers, bool) or workers < 1:
        raise ValueError("workers must be at least 1")
    if limits is None:
        limits = {}
    for lim in limits.values():
        if not isinstance(lim, int) or isinstance(lim, bool) or lim < 1:
            raise ValueError("limit below 1")

    n = len(jobs)
    ids = [job["id"] for job in jobs]
    index = {}
    for i, jid in enumerate(ids):
        if jid in index:
            raise ValueError("duplicate job id %r" % (jid,))
        index[jid] = i

    submit = [0] * n
    dur = [0] * n
    prio = [0] * n
    fails = [0] * n
    retries = [0] * n
    backoff = [0] * n
    group = [None] * n
    deps = [None] * n
    for i, job in enumerate(jobs):
        submit[i] = job["submit"]
        dur[i] = job["duration"]
        prio[i] = job["priority"]
        fails[i] = job["fails"]
        retries[i] = job.get("retries", 0)
        backoff[i] = job.get("backoff", 0)
        ds = set()
        for d in job["deps"]:
            if d not in index:
                raise ValueError("unknown dependency %r" % (d,))
            ds.add(index[d])
        deps[i] = ds
        g = job.get("group")
        if g is not None:
            if g not in limits:
                raise ValueError("group %r has no limit" % (g,))
            group[i] = g

    dependents = [[] for _ in range(n)]
    for i in range(n):
        for d in deps[i]:
            dependents[d].append(i)

    # cycle check (Kahn's algorithm)
    indeg = [len(deps[i]) for i in range(n)]
    stack = [i for i in range(n) if indeg[i] == 0]
    seen = 0
    while stack:
        x = stack.pop()
        seen += 1
        for c in dependents[x]:
            indeg[c] -= 1
            if indeg[c] == 0:
                stack.append(c)
    if seen != n:
        raise ValueError("dependency cycle")

    # ---- simulation state ----
    remaining = [len(deps[i]) for i in range(n)]
    attempts = [0] * n
    dead = [False] * n
    cancelled = [False] * n
    running = {g: 0 for g in limits}
    ver = {g: 0 for g in limits}
    waiting = {g: [] for g in limits}   # per-group heaps of (key, -prio, index)
    ungrouped = []                      # heap of (key, -prio, index)
    head = []                           # heap of (key, -prio, index, group, version)
    pending = []                        # heap of (ready time, index)
    ends = []                           # heap of (end time, worker, index)
    free = list(range(workers))         # heap of free worker numbers
    events = []
    age = age_step

    def publish(g):
        ver[g] += 1
        q = waiting[g]
        if q and running[g] < limits[g]:
            heappush(head, q[0] + (g, ver[g]))

    def enqueue(j, ready):
        key = (ready - prio[j] * age, -prio[j], j)
        g = group[j]
        if g is None:
            heappush(ungrouped, key)
        else:
            q = waiting[g]
            if not q or key < q[0]:
                heappush(q, key)
                publish(g)
            else:
                heappush(q, key)

    def best_grouped():
        while head:
            e = head[0]
            if e[4] == ver[e[3]]:
                return e
            heappop(head)
        return None

    for i in range(n):
        if not deps[i]:
            heappush(pending, (submit[i], i))

    while True:
        T = None
        if ends:
            T = ends[0][0]
        if pending and (T is None or pending[0][0] < T):
            T = pending[0][0]
        if T is None:
            break

        # step 1: attempts ending at T, by worker number
        newly = []
        while ends and ends[0][0] == T:
            _, w, j = heappop(ends)
            heappush(free, w)
            g = group[j]
            if g is not None:
                running[g] -= 1
                publish(g)
            k = attempts[j]
            if k > fails[j]:
                events.append([T, "done", ids[j], w])
                for c in dependents[j]:
                    remaining[c] -= 1
                    if remaining[c] == 0 and not cancelled[c]:
                        heappush(pending, (max(submit[c], T), c))
            else:
                events.append([T, "fail", ids[j], w])
                if k > retries[j]:
                    dead[j] = True
                    stack = [j]
                    while stack:
                        x = stack.pop()
                        for c in dependents[x]:
                            if not cancelled[c] and not dead[c]:
                                cancelled[c] = True
                                newly.append(c)
                                stack.append(c)
                else:
                    heappush(pending, (T + backoff[j] * 2 ** (k - 1), j))

        # step 2: cancellations caused by deaths at T
        newly.sort()
        for c in newly:
            events.append([T, "cancel", ids[c], None])

        # step 3: jobs whose ready time is T become ready
        while pending and pending[0][0] <= T:
            ready, j = heappop(pending)
            enqueue(j, ready)

        # step 4: start the most urgent startable jobs on the lowest free workers
        while free:
            cand_h = best_grouped()
            cand_u = ungrouped[0] if ungrouped else None
            if cand_h is None and cand_u is None:
                break
            if cand_h is not None and (cand_u is None or cand_h[:3] < cand_u):
                heappop(head)
                g = cand_h[3]
                j = cand_h[2]
                heappop(waiting[g])
                running[g] += 1
                publish(g)
            else:
                heappop(ungrouped)
                j = cand_u[2]
            w = heappop(free)
            attempts[j] += 1
            heappush(ends, (T + dur[j], w, j))
            events.append([T, "start", ids[j], w])

    return events
