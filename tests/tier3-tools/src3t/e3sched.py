"""E3: job scheduler simulation (prose spec, tie rules, performance). Python 3.8-compatible."""

E3_README = """# E3. Job scheduler simulation

Implement `simulate(jobs, workers, age_step, limits=None)` in `jobsim.py` (a stub now), importable as `from jobsim import simulate` from inside this folder. Standard library only. It returns the list of events described below and never modifies its arguments.

## Input

- `jobs`: a list of dicts. Each job has `"id"` (str), `"submit"` (int >= 0), `"duration"` (int >= 1), `"priority"` (int, may be negative), `"deps"` (list of job ids) and `"fails"` (int >= 0), and may have `"retries"` (int >= 0; 0 when the key is absent), `"backoff"` (int >= 0; 0 when absent) and `"group"` (str; a job without it is in no group). A job's *index* is its position in `jobs`.
- `workers`: the number of workers (int), numbered `0` to `workers - 1`.
- `age_step`: an int >= 1.
- `limits`: `None` or a dict from group name to an int >= 1: the most attempts of that group that may run at the same time.

`simulate` raises `ValueError` before simulating anything when: `workers < 1`, two jobs share an id, a dep names an id that is not a job, or the deps contain a cycle (a job that depends on itself, directly or through other jobs), or a limit is below 1, or a job has a group that is not a key of `limits` (`limits=None` has no keys). A dep may be listed more than once in one job; it counts once.

## Rules

A job *succeeds* when one of its attempts ends successfully. Each attempt takes `duration` time units on one worker. The first `fails` attempts of a job fail; the attempt after them succeeds. A job may make at most `retries + 1` attempts: if an attempt fails and the job has no attempts left, the job is *dead*.

A job becomes *ready* at time `max(submit, t)` where `t` is the time its last dep succeeded (`t = 0` when it has no deps). That time is its *ready time*. A job whose attempt failed while it has attempts left becomes ready again at time `T + backoff * 2**(f - 1)`, where `T` is the time the attempt ended and `f` is the number of attempts of the job that have failed so far, this one included. That time is its new ready time. A ready job waits until it is started.

When a job is dead, every job that depends on it, directly or through other jobs, and is not dead or cancelled yet, is *cancelled* at that same time; a cancelled job never runs. (A job can be cancelled before its submit time.)

The *urgency* of a ready job at time `T` is `priority * age_step + (T - ready time)`. More urgent jobs start first; between equal urgencies, the job with the higher priority starts first, and between equal priorities too, the lower index.

## Time steps and events

Time jumps from one moment to the next moment at which something happens; nothing happens between them. At each moment `T`, do these steps in order:

1. Every attempt that ends at `T`, in increasing worker number: emit `[T, "done", id, worker]` for a success or `[T, "fail", id, worker]` for a failure, and free the worker.
2. Emit `[T, "cancel", id, None]` for every job cancelled at `T` (because of a death in step 1), in increasing index.
3. Make ready every job whose ready time is `T`.
4. While there is a free worker and a ready job that may start (it has no group, or fewer attempts of its group are running than the limit of the group): start the most urgent such job on the free worker with the lowest number and emit `[T, "start", id, worker]`. The attempt ends at `T + duration`. A job that may not start waits; it does not hold back less urgent jobs.

The simulation ends when no attempt is running and no job can still become ready. The result is the list of all events in the order emitted. Each event is a list of four items: an int, a str, a str, and an int or `None`.

## Size and speed

Hidden tests include inputs of up to 200,000 jobs, 400,000 deps in all, 1,000 workers, times and durations up to 10**12, dependency chains up to 100,000 jobs long, more than 100,000 jobs waiting at once, and groups with tens of thousands of waiting jobs and a limit of 1. Each call must return within 10 seconds on the grading machine (one core; a straightforward event-driven solution with heaps needs about 2 seconds there). Time is not simulated one unit at a time.

## Example

    jobs = [{"id": "a", "submit": 0, "duration": 3, "priority": 1, "deps": [], "fails": 0},
            {"id": "b", "submit": 0, "duration": 2, "priority": 5, "deps": ["a"], "fails": 1, "retries": 1},
            {"id": "c", "submit": 1, "duration": 1, "priority": 0, "deps": [], "fails": 0}]
    simulate(jobs, 1, 10) == [[0, "start", "a", 0], [3, "done", "a", 0], [3, "start", "b", 0],
                              [5, "fail", "b", 0], [5, "start", "b", 0], [7, "done", "b", 0],
                              [7, "start", "c", 0], [8, "done", "c", 0]]

At time 5, `b` (urgency 50) beats `c` (urgency 0 + 4).
"""

E3_STUB = '''"""Job scheduler simulation. See README.md."""


def simulate(jobs, workers, age_step, limits=None):
    raise NotImplementedError
'''

E3_REF = '''"""Job scheduler simulation. See README.md."""
import heapq


def simulate(jobs, workers, age_step, limits=None):
    if workers < 1:
        raise ValueError("workers")
    limits = limits or {}
    for v in limits.values():
        if v < 1:
            raise ValueError("limit")
    n = len(jobs)
    index = {}
    for i, j in enumerate(jobs):
        if j["id"] in index:
            raise ValueError("duplicate id")
        index[j["id"]] = i
    deps = []
    dependents = [[] for _ in range(n)]
    for j in jobs:
        if j.get("group") is not None and j["group"] not in limits:
            raise ValueError("group")
    for i, j in enumerate(jobs):
        ds = []
        seen = set()
        for d in j["deps"]:
            if d not in index:
                raise ValueError("unknown dep")
            k = index[d]
            if k not in seen:
                seen.add(k)
                ds.append(k)
                dependents[k].append(i)
        deps.append(ds)
    # cycle check (Kahn, iterative)
    left = [len(ds) for ds in deps]
    stack = [i for i in range(n) if left[i] == 0]
    seen_count = 0
    while stack:
        i = stack.pop()
        seen_count += 1
        for k in dependents[i]:
            left[k] -= 1
            if left[k] == 0:
                stack.append(k)
    if seen_count != n:
        raise ValueError("cycle")
    waiting = [len(ds) for ds in deps]
    attempts = [0] * n
    state = [0] * n  # 0 waiting, 1 dead, 2 cancelled, 3 done
    pending = []  # (ready time, index)
    for i in range(n):
        if waiting[i] == 0:
            heapq.heappush(pending, (jobs[i]["submit"], i))
    ready = []  # (ready_time - priority*age_step, -priority, index): smallest is most urgent
    blocked = {}  # group -> heap of ready jobs held back while the group is at its limit
    cnt = {}  # group -> running attempts
    running = []  # (end, worker, index)
    free = list(range(workers))
    events = []

    def refill(g):
        if g is not None and blocked.get(g) and cnt.get(g, 0) < limits[g]:
            heapq.heappush(ready, heapq.heappop(blocked[g]))

    while running or pending:
        t = None
        if running:
            t = running[0][0]
        if pending and (t is None or pending[0][0] < t):
            t = pending[0][0]
        died = []
        while running and running[0][0] == t:
            _e, w, i = heapq.heappop(running)
            j = jobs[i]
            heapq.heappush(free, w)
            g = j.get("group")
            if g is not None:
                cnt[g] -= 1
                refill(g)
            if attempts[i] <= j["fails"]:
                events.append([t, "fail", j["id"], w])
                if attempts[i] <= j.get("retries", 0):
                    heapq.heappush(pending, (t + j.get("backoff", 0) * 2 ** (attempts[i] - 1), i))
                else:
                    state[i] = 1
                    died.append(i)
            else:
                events.append([t, "done", j["id"], w])
                state[i] = 3
                for k in dependents[i]:
                    waiting[k] -= 1
                    if waiting[k] == 0 and state[k] == 0:
                        heapq.heappush(pending, (max(jobs[k]["submit"], t), k))
        if died:
            cancelled = []
            stack = list(died)
            while stack:
                i = stack.pop()
                for k in dependents[i]:
                    if state[k] == 0:
                        state[k] = 2
                        cancelled.append(k)
                        stack.append(k)
            for k in sorted(cancelled):
                events.append([t, "cancel", jobs[k]["id"], None])
        while pending and pending[0][0] == t:
            _r, i = heapq.heappop(pending)
            g = jobs[i].get("group")
            e = (t - jobs[i]["priority"] * age_step, -jobs[i]["priority"], i)
            if g is not None and cnt.get(g, 0) >= limits[g]:
                heapq.heappush(blocked.setdefault(g, []), e)
            else:
                heapq.heappush(ready, e)
        while free and ready:
            e = heapq.heappop(ready)
            i = e[2]
            g = jobs[i].get("group")
            if g is not None and cnt.get(g, 0) >= limits[g]:
                heapq.heappush(blocked.setdefault(g, []), e)
                continue
            if g is not None:
                cnt[g] = cnt.get(g, 0) + 1
                refill(g)
            w = heapq.heappop(free)
            attempts[i] += 1
            events.append([t, "start", jobs[i]["id"], w])
            heapq.heappush(running, (t + jobs[i]["duration"], w, i))
    return events
'''

# e3w1: semantics right, but the most urgent startable job is found by scanning every ready job (O(n) per start):
# passes every small case, times out on the large ones.
E3_W1 = E3_REF.replace('''            g = jobs[i].get("group")
            e = (t - jobs[i]["priority"] * age_step, -jobs[i]["priority"], i)
            if g is not None and cnt.get(g, 0) >= limits[g]:
                heapq.heappush(blocked.setdefault(g, []), e)
            else:
                heapq.heappush(ready, e)
        while free and ready:
            e = heapq.heappop(ready)
            i = e[2]
            g = jobs[i].get("group")
            if g is not None and cnt.get(g, 0) >= limits[g]:
                heapq.heappush(blocked.setdefault(g, []), e)
                continue
            if g is not None:
                cnt[g] = cnt.get(g, 0) + 1
                refill(g)
            w = heapq.heappop(free)''', '''            ready.append((i, t))
        while free:
            best = None
            for pos, (i, rt) in enumerate(ready):
                g = jobs[i].get("group")
                if g is not None and cnt.get(g, 0) >= limits[g]:
                    continue
                u = (rt - jobs[i]["priority"] * age_step, -jobs[i]["priority"], i)
                if best is None or u < best[0]:
                    best = (u, i, pos)
            if best is None:
                break
            i = best[1]
            ready.pop(best[2])
            g = jobs[i].get("group")
            if g is not None:
                cnt[g] = cnt.get(g, 0) + 1
            w = heapq.heappop(free)''')

# e3w2: fast, but a retried job keeps its first ready time (aging is not reset after a failure).
E3_W2 = E3_REF.replace('''            e = (t - jobs[i]["priority"] * age_step, -jobs[i]["priority"], i)''',
                       '''            e = (first_ready.setdefault(i, t) - jobs[i]["priority"] * age_step, -jobs[i]["priority"], i)''').replace(
    '''    events = []

    def refill''', '''    events = []
    first_ready = {}

    def refill''')
assert E3_W1 != E3_REF and E3_W2 != E3_REF and E3_W2.count("first_ready") == 2


def naive_simulate(jobs, workers, age_step, limits=None):
    """Independent, deliberately plain implementation (second way to compute the key)."""
    if workers < 1:
        raise ValueError
    limits = limits or {}
    if any(v < 1 for v in limits.values()):
        raise ValueError
    if any(j.get("group") is not None and j["group"] not in limits for j in jobs):
        raise ValueError
    ids = [j["id"] for j in jobs]
    if len(set(ids)) != len(ids):
        raise ValueError
    pos = dict((x, i) for i, x in enumerate(ids))
    dep = []
    for j in jobs:
        s = set()
        for d in j["deps"]:
            if d not in pos:
                raise ValueError
            s.add(pos[d])
        dep.append(s)
    # cycle: repeatedly remove jobs with no unremoved deps
    alive = set(range(len(jobs)))
    changed = True
    while changed:
        changed = False
        for i in sorted(alive):
            if not (dep[i] & alive):
                alive.discard(i)
                changed = True
    if alive:
        raise ValueError
    n = len(jobs)
    status = ["wait"] * n
    done_at = {}
    ready_at = {}
    tries = [0] * n
    busy = {}  # worker -> (end, i)
    ev = []

    def deps_time(i):
        if any(status[d] != "done" for d in dep[i]):
            return None
        return max([done_at[d] for d in dep[i]] + [0])

    while True:
        cands = [e for e, _ in busy.values()]
        for i in range(n):
            if status[i] == "wait":
                t0 = deps_time(i)
                if t0 is not None:
                    cands.append(max(jobs[i]["submit"], t0))
            elif status[i] == "retry":
                cands.append(ready_at[i])
        future = [c for c in cands]
        if not future:
            break
        T = min(future)
        deaths = []
        for w in sorted(busy):
            e, i = busy[w]
            if e == T:
                del busy[w]
                if tries[i] <= jobs[i]["fails"]:
                    ev.append([T, "fail", ids[i], w])
                    if tries[i] <= jobs[i].get("retries", 0):
                        status[i] = "retry"
                        ready_at[i] = T + jobs[i].get("backoff", 0) * 2 ** (tries[i] - 1)
                    else:
                        status[i] = "dead"
                        deaths.append(i)
                else:
                    ev.append([T, "done", ids[i], w])
                    status[i] = "done"
                    done_at[i] = T
        if deaths:
            bad = set(deaths)
            grow = True
            while grow:
                grow = False
                for i in range(n):
                    if i not in bad and dep[i] & bad and status[i] in ("wait",):
                        bad.add(i)
                        grow = True
            for i in range(n):
                if i in bad and status[i] == "wait":
                    status[i] = "cancel"
                    ev.append([T, "cancel", ids[i], None])
        for i in range(n):
            if status[i] == "wait":
                t0 = deps_time(i)
                if t0 is not None and max(jobs[i]["submit"], t0) == T:
                    status[i] = "ready"
                    ready_at[i] = T
            elif status[i] == "retry" and ready_at[i] == T:
                status[i] = "ready"
        while len(busy) < workers:
            def room(k):
                g = jobs[k].get("group")
                return g is None or sum(1 for _e, r in busy.values() if jobs[r].get("group") == g) < limits[g]
            rs = [i for i in range(n) if status[i] == "ready" and room(i)]
            if not rs:
                break
            i = max(rs, key=lambda k: (jobs[k]["priority"] * age_step + (T - ready_at[k]), jobs[k]["priority"], -k))
            w = min(set(range(workers)) - set(busy))
            tries[i] += 1
            status[i] = "run"
            busy[w] = (T + jobs[i]["duration"], i)
            ev.append([T, "start", ids[i], w])
    return ev


def _j(i, submit, dur, prio, deps=(), fails=0, retries=None, backoff=None, group=None):
    d = {"id": i, "submit": submit, "duration": dur, "priority": prio, "deps": list(deps), "fails": fails}
    if retries is not None:
        d["retries"] = retries
    if backoff is not None:
        d["backoff"] = backoff
    if group is not None:
        d["group"] = group
    return d


def small_cases():
    """Hidden small cases: (case id, args, spec sentence). Expected values are computed by the caller."""
    C = []

    def add(cid, spec, jobs, workers=1, age=10, limits=None):
        C.append((cid, [jobs, workers, age, limits], spec))

    ex = [_j("a", 0, 3, 1), _j("b", 0, 2, 5, ["a"], 1, 1), _j("c", 1, 1, 0)]
    add("s01", "At time 5, `b` (urgency 50) beats `c` (urgency 0 + 4).", ex, 1, 10)
    add("s02", "and between equal priorities too, the lower index.",
        [_j("z", 0, 1, 2), _j("a", 0, 1, 2), _j("m", 0, 1, 2)], 1, 5)
    add("s03", "start the most urgent such job on the free worker with the lowest number",
        [_j("p", 0, 5, 0), _j("q", 0, 2, 0), _j("r", 0, 1, 0), _j("s", 1, 1, 9), _j("t", 2, 4, 1)], 3, 3)
    add("s04", "The *urgency* of a ready job at time `T` is `priority * age_step + (T - ready time)`.",
        [_j("long", 0, 10, 0), _j("old", 0, 1, 0), _j("new", 7, 1, 1)], 1, 5)
    add("s05", "The *urgency* of a ready job at time `T` is `priority * age_step + (T - ready time)`.",
        [_j("long", 0, 10, 0), _j("old", 0, 1, 0), _j("new", 3, 1, 1)], 1, 5)
    add("s06", "That time is its new ready time.",
        [_j("x", 0, 4, 0, fails=1, retries=2), _j("y", 1, 1, 0), _j("w", 0, 9, 0)], 2, 2)
    add("s07", "That time is its new ready time.",
        [_j("hog", 0, 10, 0), _j("x", 0, 2, 3, fails=2, retries=5), _j("y", 0, 3, 0), _j("v", 6, 2, 1)], 2, 1)
    add("s08", "if an attempt fails and the job has no attempts left, the job is *dead*.",
        [_j("a", 0, 2, 0, fails=3, retries=2), _j("b", 0, 1, 0, ["a"]), _j("c", 0, 1, 0, ["b"]), _j("d", 0, 1, 0)], 1, 1)
    add("s09", "Emit `[T, \"cancel\", id, None]` for every job cancelled at `T` (because of a death in step 1), in increasing index.",
        [_j("late", 50, 1, 0, ["root"]), _j("root", 0, 3, 0, fails=1), _j("mid", 0, 1, 0, ["root"]),
         _j("leaf", 0, 1, 0, ["mid", "late"]), _j("other", 0, 3, 0, fails=1), _j("free", 0, 2, 0)], 2, 1)
    add("s10", "(A job can be cancelled before its submit time.)",
        [_j("a", 0, 1, 0, fails=1, retries=0), _j("b", 100, 1, 0, ["a"])], 1, 1)
    add("s11", "A job becomes *ready* at time `max(submit, t)` where `t` is the time its last dep succeeded",
        [_j("a", 0, 5, 0), _j("b", 2, 1, 0, ["a"]), _j("c", 9, 1, 0, ["a"]), _j("d", 0, 1, 0, ["a", "c"])], 1, 1)
    add("s12", "A dep may be listed more than once in one job; it counts once.",
        [_j("a", 0, 1, 0), _j("b", 0, 1, 0, ["a", "a", "a"])], 1, 1)
    add("s13", "Every attempt that ends at `T`, in increasing worker number",
        [_j("a", 0, 4, 0), _j("b", 0, 2, 0), _j("c", 2, 2, 5), _j("d", 0, 9, 0), _j("e", 0, 1, 0)], 3, 1)
    add("s14", "Make ready every job whose ready time is `T`.",
        [_j("a", 0, 3, 0), _j("b", 3, 1, 1), _j("c", 0, 1, 0)], 1, 1)
    add("s15", "`\"priority\"` (int, may be negative)",
        [_j("neg", 0, 1, -2), _j("zero", 5, 1, 0), _j("blk", 0, 6, 0)], 1, 2)
    add("s16", "Time is not simulated one unit at a time.",
        [_j("a", 0, 10 ** 12, 1), _j("b", 10 ** 12 - 1, 10 ** 12, 0), _j("c", 3 * 10 ** 12, 1, 0, ["b"])], 1, 10 ** 12)
    add("s17", "and may have `\"retries\"` (int >= 0; 0 when the key is absent)",
        [_j("a", 0, 1, 0, fails=1), _j("b", 0, 1, 0, fails=1, retries=1), _j("c", 0, 1, 0, ["a"]), _j("d", 0, 1, 0, ["b"])], 2, 1)
    add("s18", "The first `fails` attempts of a job fail; the attempt after them succeeds.",
        [_j("a", 0, 2, 0, fails=2, retries=2), _j("b", 0, 2, 0, fails=2, retries=1)], 1, 1)
    add("s19", "The simulation ends when no attempt is running and no job can still become ready.",
        [], 3, 1)
    add("s20", "The *urgency* of a ready job at time `T` is `priority * age_step + (T - ready time)`.",
        [_j("w%d" % k, k, 7, k % 3 - 1, ([] if k < 3 else ["w%d" % (k - 3)]), fails=(1 if k % 4 == 0 else 0), retries=1)
         for k in range(14)], 2, 4)
    add("s21", "When a job is dead, every job that depends on it, directly or through other jobs, and is not dead or cancelled yet, is *cancelled* at that same time",
        [_j("a", 0, 2, 0, fails=1), _j("b", 0, 2, 0, fails=1), _j("c", 0, 1, 0, ["a", "b"]), _j("d", 0, 1, 0, ["c"])], 2, 1)
    add("s22", "between equal urgencies, the job with the higher priority starts first",
        [_j("b", 0, 1, 1), _j("a", 4, 1, 3), _j("blk", 0, 6, 50)], 1, 2)
    add("s23", "becomes ready again at time `T + backoff * 2**(f - 1)`",
        [_j("x", 0, 2, 0, fails=3, retries=3, backoff=3), _j("y", 0, 1, 0, fails=1, retries=1, backoff=1),
         _j("z", 5, 4, 2)], 2, 1)
    add("s24", "A job that may not start waits; it does not hold back less urgent jobs.",
        [_j("g1", 0, 5, 9, group="g"), _j("g2", 0, 5, 8, group="g"), _j("g3", 0, 5, 7, group="g"),
         _j("o1", 0, 3, 0), _j("o2", 0, 3, 0, group="h")], 3, 1, {"g": 1, "h": 2})
    add("s25", "fewer attempts of its group are running than the limit of the group",
        [_j("a", 0, 3, 5, group="g", fails=1, retries=1, backoff=1), _j("b", 0, 3, 4, group="g"),
         _j("c", 0, 3, 3, group="g"), _j("d", 1, 2, 0, group="h"), _j("e", 1, 2, 0, group="h"), _j("f", 2, 1, 9)], 4, 2,
        {"g": 2, "h": 1})
    add("s26", "A job whose attempt failed while it has attempts left becomes ready again",
        [_j("d%d" % k, 0, 2 + k % 3, k % 4 - 1, ([] if k < 4 else ["d%d" % (k - 4)]), fails=(2 if k % 5 == 0 else 0),
             retries=(1 if k % 5 == 0 else 3), backoff=k % 3, group=("g" if k % 2 else "h")) for k in range(16)],
        3, 3, {"g": 2, "h": 1})
    add("s27", "starts first, and between equal priorities too, the lower index",
        [_j("blk", 0, 5, 9, group="g"), _j("q", 0, 1, 0, group="g"), _j("r", 0, 1, 0, group="g"),
         _j("s", 1, 1, 2, group="g"), _j("t", 3, 1, 0)], 2, 2, {"g": 1})
    E = "ValueError"
    for cid, spec, jobs, w, lim in (
            ("v01", "`workers < 1`", [_j("a", 0, 1, 0)], 0, None),
            ("v02", "two jobs share an id", [_j("a", 0, 1, 0), _j("a", 1, 1, 0)], 1, None),
            ("v03", "a dep names an id that is not a job", [_j("a", 0, 1, 0, ["b"])], 1, None),
            ("v04", "a job that depends on itself", [_j("a", 0, 1, 0, ["a"])], 1, None),
            ("v05", "directly or through other jobs", [_j("a", 0, 1, 0, ["c"]), _j("b", 0, 1, 0, ["a"]), _j("c", 0, 1, 0, ["b"]), _j("d", 0, 1, 0)], 1, None),
            ("v06", "or a limit is below 1", [_j("a", 0, 1, 0, group="g")], 1, {"g": 0}),
            ("v07", "or a job has a group that is not a key of `limits`", [_j("a", 0, 1, 0, group="g")], 1, {"h": 1}),
            ("v08", "(`limits=None` has no keys)", [_j("a", 0, 1, 0, group="g")], 1, None)):
        C.append((cid, [jobs, w, 1, lim], spec, E))
    return C


# ---------------------------------------------------------------- big cases (generator shared with grade3t.py)
BIG_SPECS = [
    # spec: Hidden tests include inputs of up to 200,000 jobs, 400,000 deps in all, 1,000 workers, ... and more than 100,000 jobs waiting at once.
    {"id": "b1", "kind": "flood", "seed": 11, "n": 120000, "workers": 16, "age": 1000},
    # spec: groups with tens of thousands of waiting jobs and a limit of 1
    {"id": "b4", "kind": "groups", "seed": 14, "n": 120000, "workers": 200, "age": 20},
    # spec: dependency chains up to 100,000 jobs long
    {"id": "b2", "kind": "chain", "seed": 12, "n": 200000, "workers": 1000, "age": 7},
    # spec: Each call must return within 10 seconds on the grading machine
    {"id": "b3", "kind": "dag", "seed": 13, "n": 150000, "workers": 64, "age": 50},
]
