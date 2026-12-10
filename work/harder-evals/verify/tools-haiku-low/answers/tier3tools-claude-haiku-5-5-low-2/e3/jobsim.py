"""Job scheduler simulation. See README.md."""
import heapq


def _check(jobs, workers, limits):
    if not isinstance(workers, int) or isinstance(workers, bool) or workers < 1:
        raise ValueError("workers must be an int >= 1")
    if limits is not None:
        for g, lim in limits.items():
            if not isinstance(lim, int) or isinstance(lim, bool) or lim < 1:
                raise ValueError("limit for %r must be an int >= 1" % (g,))
    index = {}
    for i, job in enumerate(jobs):
        jid = job["id"]
        if jid in index:
            raise ValueError("duplicate job id %r" % (jid,))
        index[jid] = i
    for job in jobs:
        g = job.get("group")
        if g is not None and (limits is None or g not in limits):
            raise ValueError("group %r has no limit" % (g,))
    return index


def simulate(jobs, workers, age_step, limits=None):
    index = _check(jobs, workers, limits)
    n = len(jobs)
    ids = [job["id"] for job in jobs]
    submit = [job["submit"] for job in jobs]
    dur = [job["duration"] for job in jobs]
    prio = [job["priority"] for job in jobs]
    fails = [job["fails"] for job in jobs]
    retries = [job.get("retries", 0) for job in jobs]
    backoff = [job.get("backoff", 0) for job in jobs]
    group = [job.get("group") for job in jobs]

    # dependency graph over distinct deps
    children = [[] for _ in range(n)]
    dep_count = [0] * n
    for i, job in enumerate(jobs):
        for d in set(job["deps"]):
            if d not in index:
                raise ValueError("unknown dependency %r" % (d,))
            j = index[d]
            children[j].append(i)
            dep_count[i] += 1

    # cycle check (Kahn's algorithm)
    indeg = dep_count[:]
    stack = [i for i in range(n) if indeg[i] == 0]
    seen = 0
    while stack:
        x = stack.pop()
        seen += 1
        for c in children[x]:
            indeg[c] -= 1
            if indeg[c] == 0:
                stack.append(c)
    if seen < n:
        raise ValueError("dependency cycle")

    remaining = dep_count[:]
    ready_time = [0] * n
    started = [0] * n          # attempts started so far
    failed = [0] * n           # attempts failed so far
    cancelled = [False] * n

    timers = []                # (time, job index): job becomes ready then
    for i in range(n):
        if dep_count[i] == 0:
            ready_time[i] = submit[i]
            timers.append((submit[i], i))
    heapq.heapify(timers)

    # `ready` holds (urgency key, index) entries that may start: every ready job without a
    # group, and for each group with running attempts below its limit the most urgent ready
    # job of that group (a token; stale tokens are skipped when popped).
    ready = []
    queue = {}                 # group -> heap of all ready, not started jobs of the group
    running = {}               # group -> attempts running
    free = list(range(workers))
    attempts = []              # heap of (end, worker, index, will_fail)
    events = []

    gen = [0] * n             # counts how often each job became ready; tells current entries from stale ones

    def entry(i):
        gen[i] += 1
        return (-(prio[i] * age_step - ready_time[i]), -prio[i], i, gen[i])

    def make_ready(i):
        g = group[i]
        e = entry(i)
        if g is None:
            heapq.heappush(ready, e)
            return
        q = queue.setdefault(g, [])
        heapq.heappush(q, e)
        if running.get(g, 0) < limits[g]:
            heapq.heappush(ready, e)

    def group_slot_freed(g):
        q = queue.get(g)
        if q and running[g] < limits[g]:
            heapq.heappush(ready, q[0])

    while attempts or timers:
        t_now = None
        if attempts:
            t_now = attempts[0][0]
        if timers and (t_now is None or timers[0][0] < t_now):
            t_now = timers[0][0]

        # step 1: attempts ending now, by worker number
        ending = []
        while attempts and attempts[0][0] == t_now:
            ending.append(heapq.heappop(attempts))
        cancel_list = []
        for end, w, i, will_fail in ending:
            heapq.heappush(free, w)
            g = group[i]
            if g is not None:
                running[g] -= 1
                group_slot_freed(g)
            if not will_fail:
                events.append([t_now, "done", ids[i], w])
                for c in children[i]:
                    remaining[c] -= 1
                    if remaining[c] == 0 and not cancelled[c]:
                        ready_time[c] = max(submit[c], t_now)
                        heapq.heappush(timers, (ready_time[c], c))
            else:
                events.append([t_now, "fail", ids[i], w])
                failed[i] += 1
                if started[i] > retries[i]:
                    # dead: cancel every not-yet-started dependent, transitively
                    todo = [i]
                    while todo:
                        x = todo.pop()
                        for c in children[x]:
                            if not cancelled[c] and started[c] == 0:
                                cancelled[c] = True
                                cancel_list.append(c)
                                todo.append(c)
                else:
                    ready_time[i] = t_now + backoff[i] * 2 ** (failed[i] - 1)
                    heapq.heappush(timers, (ready_time[i], i))

        # step 2: cancellations caused by deaths at this moment
        for c in sorted(cancel_list):
            events.append([t_now, "cancel", ids[c], None])

        # step 3: jobs whose ready time is now
        while timers and timers[0][0] <= t_now:
            _, i = heapq.heappop(timers)
            if not cancelled[i]:
                make_ready(i)

        # step 4: start the most urgent startable ready jobs on the lowest free workers
        while free and ready:
            e = heapq.heappop(ready)
            i = e[2]
            g = group[i]
            if g is not None:
                q = queue[g]
                if running.get(g, 0) >= limits[g] or not q or q[0] != e:
                    continue  # stale token, or the group is at its limit
                heapq.heappop(q)
                running[g] = running.get(g, 0) + 1
                if running[g] < limits[g] and q:
                    heapq.heappush(ready, q[0])
            w = heapq.heappop(free)
            a = started[i]
            started[i] = a + 1
            events.append([t_now, "start", ids[i], w])
            heapq.heappush(attempts, (t_now + dur[i], w, i, a < fails[i]))

    return events
