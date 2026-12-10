"""Job scheduler simulation. See README.md."""
import heapq

_PENDING = 0    # waiting for dependencies
_QUEUED = 1     # ready time set (in release heap, ready pool or group wait list)
_RUNNING = 2
_SUCCESS = 3
_DEAD = 4
_CANCELLED = 5


def simulate(jobs, workers, age_step, limits=None):
    # ---------------------------------------------------------------- checks
    if type(workers) is not int or workers < 1:
        raise ValueError("workers must be an int >= 1")
    if type(age_step) is not int or age_step < 1:
        raise ValueError("age_step must be an int >= 1")
    if limits is not None:
        for g, lim in limits.items():
            if type(lim) is not int or lim < 1:
                raise ValueError("limit below 1 for group %r" % (g,))
    n = len(jobs)
    ids = []
    index = {}
    for i, job in enumerate(jobs):
        jid = job["id"]
        if jid in index:
            raise ValueError("duplicate job id %r" % (jid,))
        index[jid] = i
        ids.append(jid)

    submit = [int(job["submit"]) for job in jobs]
    dur = [int(job["duration"]) for job in jobs]
    prio = [int(job["priority"]) for job in jobs]
    fails = [int(job["fails"]) for job in jobs]
    retries = [int(job.get("retries", 0) or 0) for job in jobs]
    backoff = [int(job.get("backoff", 0) or 0) for job in jobs]
    group = [job.get("group") for job in jobs]
    for g in group:
        if g is not None and (limits is None or g not in limits):
            raise ValueError("group %r has no limit" % (g,))

    deps = []
    for job in jobs:
        ds = set()
        for d in job["deps"]:
            if d not in index:
                raise ValueError("unknown dependency %r" % (d,))
            ds.add(index[d])
        deps.append(ds)

    dependents = [[] for _ in range(n)]
    indeg = [len(ds) for ds in deps]
    for i, ds in enumerate(deps):
        for d in ds:
            dependents[d].append(i)
    # cycle check (Kahn): every job must be removable
    stack = [i for i in range(n) if indeg[i] == 0]
    seen = 0
    while stack:
        i = stack.pop()
        seen += 1
        for c in dependents[i]:
            indeg[c] -= 1
            if indeg[c] == 0:
                stack.append(c)
    if seen != n:
        raise ValueError("dependency cycle")

    # ------------------------------------------------------------ simulation
    status = [_PENDING] * n
    pending = [len(ds) for ds in deps]
    ready_time = [None] * n
    attempts = [0] * n
    release = []          # (ready time, index)
    for i in range(n):
        if pending[i] == 0:
            ready_time[i] = submit[i]
            status[i] = _QUEUED
            release.append((submit[i], i))
    heapq.heapify(release)

    pool = []             # ready jobs that may be started: (key, key, index)
    waiting = {}          # group -> heap of ready jobs held back by the limit
    running_in = {}       # group -> attempts running
    free = list(range(workers))
    heapq.heapify(free)
    run = []              # (end time, worker, index)
    events = []

    def key_of(i):
        return (-(prio[i] * age_step - ready_time[i]), -prio[i], i)

    T = 0
    while run or release:
        if run and (not release or run[0][0] <= release[0][0]):
            T = run[0][0]
        else:
            T = release[0][0]

        # step 1: attempts ending now, in worker order
        ending = []
        while run and run[0][0] == T:
            ending.append(heapq.heappop(run))
        if len(ending) > 1:
            ending.sort(key=lambda e: e[1])
        newly_cancelled = []
        for _end, w, i in ending:
            g = group[i]
            if g is not None:
                running_in[g] -= 1
                wl = waiting.get(g)
                if wl:
                    heapq.heappush(pool, heapq.heappop(wl))
            heapq.heappush(free, w)
            if attempts[i] <= fails[i]:
                events.append([T, "fail", ids[i], w])
                if attempts[i] < retries[i] + 1:
                    f = attempts[i]
                    ready_time[i] = T + backoff[i] * (2 ** (f - 1))
                    status[i] = _QUEUED
                    heapq.heappush(release, (ready_time[i], i))
                else:
                    status[i] = _DEAD
                    stack = list(dependents[i])
                    while stack:
                        c = stack.pop()
                        if status[c] == _PENDING:
                            status[c] = _CANCELLED
                            newly_cancelled.append(c)
                            stack.extend(dependents[c])
            else:
                events.append([T, "done", ids[i], w])
                status[i] = _SUCCESS
                for c in dependents[i]:
                    pending[c] -= 1
                    if pending[c] == 0:
                        ready_time[c] = max(submit[c], T)
                        status[c] = _QUEUED
                        heapq.heappush(release, (ready_time[c], c))

        # step 2: cancellations caused by deaths at this moment
        for c in sorted(newly_cancelled):
            events.append([T, "cancel", ids[c], None])

        # step 3: jobs whose ready time is now
        while release and release[0][0] == T:
            _r, i = heapq.heappop(release)
            heapq.heappush(pool, key_of(i))

        # step 4: start the most urgent startable jobs
        while free and pool:
            item = heapq.heappop(pool)
            i = item[2]
            g = group[i]
            if g is not None and running_in.get(g, 0) >= limits[g]:
                heapq.heappush(waiting.setdefault(g, []), item)
                continue
            w = heapq.heappop(free)
            attempts[i] += 1
            status[i] = _RUNNING
            heapq.heappush(run, (T + dur[i], w, i))
            if g is not None:
                running_in[g] = running_in.get(g, 0) + 1
            events.append([T, "start", ids[i], w])

    return events
