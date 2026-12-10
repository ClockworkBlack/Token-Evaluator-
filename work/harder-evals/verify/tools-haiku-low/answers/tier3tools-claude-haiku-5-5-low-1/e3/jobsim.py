"""Job scheduler simulation. See README.md.

Event-driven: time jumps from one moment to the next moment at which an attempt
ends or a job becomes ready. At each moment the steps of the README run in order.

Urgency at a moment T is priority*age_step + (T - ready_time). T is the same for
all jobs compared at a moment, so the order is the same as the order of the static
key priority*age_step - ready_time, which lets the ready jobs live in heaps.

Group limits use lazy heaps: every newly ready job goes to the global heap of
startable candidates. A candidate of a full group is moved to that group's
waiting heap. When an attempt of a group ends, the most urgent waiting job of that
group goes back to the candidate heap (one freed slot, one job).
"""

import heapq
from collections import deque


def _validate(jobs, workers, limits):
    if not isinstance(workers, int) or isinstance(workers, bool) or workers < 1:
        raise ValueError("workers must be an int >= 1")
    if limits is not None:
        for g, lim in limits.items():
            if not isinstance(lim, int) or isinstance(lim, bool) or lim < 1:
                raise ValueError("a limit must be an int >= 1")
    index = {}
    for i, job in enumerate(jobs):
        jid = job["id"]
        if jid in index:
            raise ValueError("duplicate job id")
        index[jid] = i
    for job in jobs:
        g = job.get("group")
        if g is not None and (limits is None or g not in limits):
            raise ValueError("job group has no limit")
        for d in job["deps"]:
            if d not in index:
                raise ValueError("unknown dependency")
    return index


def _check_acyclic(n, deps_idx):
    indeg = [0] * n
    children = [[] for _ in range(n)]
    for j in range(n):
        for d in deps_idx[j]:
            indeg[j] += 1
            children[d].append(j)
    queue = deque(i for i in range(n) if indeg[i] == 0)
    seen = 0
    while queue:
        u = queue.popleft()
        seen += 1
        for c in children[u]:
            indeg[c] -= 1
            if indeg[c] == 0:
                queue.append(c)
    if seen != n:
        raise ValueError("dependency cycle")
    return children


def simulate(jobs, workers, age_step, limits=None):
    index = _validate(jobs, workers, limits)
    n = len(jobs)

    ids = [job["id"] for job in jobs]
    submit = [job["submit"] for job in jobs]
    dur = [job["duration"] for job in jobs]
    prio = [job["priority"] for job in jobs]
    fails = [job["fails"] for job in jobs]
    retries = [job.get("retries", 0) for job in jobs]
    backoff = [job.get("backoff", 0) for job in jobs]
    group = [job.get("group") for job in jobs]

    deps_idx = []
    for job in jobs:
        deps_idx.append(sorted({index[d] for d in job["deps"]}))
    dependents = _check_acyclic(n, deps_idx)

    # status: 0 waiting for deps, 1 waiting for ready time / ready, 2 running,
    # 3 succeeded, 4 dead, 5 cancelled
    WAIT_DEPS, PENDING, RUNNING, DONE, DEAD, CANCELLED = range(6)
    status = [WAIT_DEPS] * n
    remaining = [len(d) for d in deps_idx]
    maxsucc = [0] * n
    failed = [0] * n
    started = [0] * n

    ready_events = []  # (time, index): the job becomes ready at that time
    running = []  # (end, worker, index, fails_this_attempt)
    gfree = []  # candidate heap: (-urgency_static, -priority, index)
    gheap = {}  # group -> waiting heap of the same keys
    gcount = {}  # group -> attempts running
    free = list(range(workers))  # already a heap
    events = []
    age = age_step

    def key_of(i, rt):
        return (-(prio[i] * age - rt), -prio[i], i)

    for i in range(n):
        if not deps_idx[i]:
            status[i] = PENDING
            heapq.heappush(ready_events, (submit[i], i))

    while running or ready_events:
        if running and ready_events:
            T = min(running[0][0], ready_events[0][0])
        elif running:
            T = running[0][0]
        else:
            T = ready_events[0][0]

        # Step 1: attempts ending at T, in increasing worker number.
        dead_now = []
        while running and running[0][0] == T:
            _, w, i, failing = heapq.heappop(running)
            heapq.heappush(free, w)
            g = group[i]
            if g is not None:
                gcount[g] -= 1
            if failing:
                events.append([T, "fail", ids[i], w])
                failed[i] += 1
                if failed[i] > retries[i]:
                    status[i] = DEAD
                    dead_now.append(i)
                else:
                    status[i] = PENDING
                    rt = T + backoff[i] * (2 ** (failed[i] - 1))
                    heapq.heappush(ready_events, (rt, i))
            else:
                events.append([T, "done", ids[i], w])
                status[i] = DONE
                for c in dependents[i]:
                    if status[c] == WAIT_DEPS:
                        remaining[c] -= 1
                        if maxsucc[c] < T:
                            maxsucc[c] = T
                        if remaining[c] == 0:
                            status[c] = PENDING
                            rt = max(submit[c], maxsucc[c])
                            heapq.heappush(ready_events, (rt, c))
            if g is not None and gheap.get(g):
                heapq.heappush(gfree, heapq.heappop(gheap[g]))

        # Step 2: cancel the transitive dependents of the jobs that died now.
        cancelled_now = []
        for d in dead_now:
            stack = [d]
            while stack:
                u = stack.pop()
                for c in dependents[u]:
                    if status[c] != DEAD and status[c] != CANCELLED and status[c] != DONE:
                        status[c] = CANCELLED
                        cancelled_now.append(c)
                        stack.append(c)
        cancelled_now.sort()
        for c in cancelled_now:
            events.append([T, "cancel", ids[c], None])

        # Step 3: jobs whose ready time is T become ready.
        while ready_events and ready_events[0][0] == T:
            rt, i = heapq.heappop(ready_events)
            if status[i] == CANCELLED:
                continue
            status[i] = PENDING
            heapq.heappush(gfree, key_of(i, rt))

        # Step 4: start the most urgent startable jobs on the lowest free workers.
        while free and gfree:
            k = heapq.heappop(gfree)
            i = k[2]
            g = group[i]
            if g is not None and gcount.get(g, 0) >= limits[g]:
                heapq.heappush(gheap.setdefault(g, []), k)
                continue
            w = heapq.heappop(free)
            started[i] += 1
            failing = started[i] <= fails[i]
            status[i] = RUNNING
            if g is not None:
                gcount[g] = gcount.get(g, 0) + 1
            events.append([T, "start", ids[i], w])
            heapq.heappush(running, (T + dur[i], w, i, failing))

    return events
