import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from jobsim import simulate  # noqa: E402


def brute(jobs, workers, age_step, limits=None):
    """Naive unit-step reference implementation of the README rules."""
    n = len(jobs)
    idx = {j["id"]: i for i, j in enumerate(jobs)}
    deps = [sorted({idx[d] for d in j["deps"]}) for j in jobs]
    dependents = [[] for _ in range(n)]
    for i, ds in enumerate(deps):
        for d in ds:
            dependents[d].append(i)
    state = ["pend"] * n           # pend, ready, run, succ, dead, canc
    ready_t = [None] * n
    att = [0] * n
    failed = [0] * n
    finish = {}                   # worker -> (end, index)
    free = set(range(workers))
    run_group = {}
    ev = []
    succ_t = [None] * n
    for i in range(n):
        if not deps[i]:
            state[i] = "ready"
            ready_t[i] = jobs[i]["submit"]
    T = 0
    while any(s in ("pend", "ready", "run") for s in state):
        # step 1
        ending = sorted((w, i) for w, (e, i) in finish.items() if e == T)
        newcanc = []
        for w, i in ending:
            del finish[w]
            free.add(w)
            g = jobs[i].get("group")
            if g is not None:
                run_group[g] -= 1
            att_no = att[i]
            if att_no <= jobs[i]["fails"]:
                ev.append([T, "fail", jobs[i]["id"], w])
                failed[i] += 1
                if att_no < jobs[i].get("retries", 0) + 1:
                    state[i] = "ready"
                    ready_t[i] = T + jobs[i].get("backoff", 0) * 2 ** (failed[i] - 1)
                else:
                    state[i] = "dead"
                    stack = list(dependents[i])
                    while stack:
                        c = stack.pop()
                        if state[c] == "pend":
                            state[c] = "canc"
                            newcanc.append(c)
                            stack.extend(dependents[c])
            else:
                ev.append([T, "done", jobs[i]["id"], w])
                state[i] = "succ"
                succ_t[i] = T
        # step 2
        for c in sorted(newcanc):
            ev.append([T, "cancel", jobs[c]["id"], None])
        # release jobs whose deps are all done (ready time computed now)
        for i in range(n):
            if state[i] == "pend" and deps[i] and all(state[d] == "succ" for d in deps[i]):
                t = max(succ_t[d] for d in deps[i])
                if t <= T or True:
                    state[i] = "ready"
                    ready_t[i] = max(jobs[i]["submit"], t)
        # step 3: nothing extra (ready jobs with ready_t > T wait)
        # step 4
        while True:
            if len(free) == 0:
                break
            cands = []
            for i in range(n):
                if state[i] == "ready" and ready_t[i] <= T:
                    j = jobs[i]
                    g = j.get("group")
                    if g is not None and run_group.get(g, 0) >= limits[g]:
                        continue
                    urg = j["priority"] * age_step + (T - ready_t[i])
                    cands.append((-urg, -j["priority"], i))
            if not cands:
                break
            cands.sort()
            i = cands[0][2]
            w = min(free)
            free.discard(w)
            att[i] += 1
            state[i] = "run"
            g = jobs[i].get("group")
            if g is not None:
                run_group[g] = run_group.get(g, 0) + 1
            finish[w] = (T + jobs[i]["duration"], i)
            ev.append([T, "start", jobs[i]["id"], w])
        T += 1
        if T > 10 ** 6:
            raise RuntimeError("runaway")
    return ev


def rand_case(rng):
    n = rng.randint(1, 9)
    ids = ["j%d" % i for i in range(n)]
    jobs = []
    groups = ["A", "B"]
    for i in range(n):
        deps = []
        for k in range(i):
            if rng.random() < 0.3:
                deps.append(ids[k])
        job = {"id": ids[i], "submit": rng.randint(0, 12), "duration": rng.randint(1, 5),
               "priority": rng.randint(-3, 3), "deps": deps, "fails": rng.randint(0, 3)}
        if rng.random() < 0.5:
            job["retries"] = rng.randint(0, 3)
        if rng.random() < 0.5:
            job["backoff"] = rng.randint(0, 3)
        if rng.random() < 0.3:
            job["group"] = rng.choice(groups)
        jobs.append(job)
    workers = rng.randint(1, 3)
    age = rng.randint(1, 6)
    limits = {"A": rng.randint(1, 2), "B": rng.randint(1, 2)}
    return jobs, workers, age, limits


def main():
    example_jobs = [{"id": "a", "submit": 0, "duration": 3, "priority": 1, "deps": [], "fails": 0},
                    {"id": "b", "submit": 0, "duration": 2, "priority": 5, "deps": ["a"], "fails": 1, "retries": 1},
                    {"id": "c", "submit": 1, "duration": 1, "priority": 0, "deps": [], "fails": 0}]
    want = [[0, "start", "a", 0], [3, "done", "a", 0], [3, "start", "b", 0],
            [5, "fail", "b", 0], [5, "start", "b", 0], [7, "done", "b", 0],
            [7, "start", "c", 0], [8, "done", "c", 0]]
    print("example", simulate(example_jobs, 1, 10) == want)
    rng = random.Random(1)
    bad = 0
    for trial in range(3000):
        jobs, workers, age, limits = rand_case(rng)
        use_limits = rng.random() < 0.7
        lim = limits if use_limits else None
        if not use_limits:
            for j in jobs:
                j.pop("group", None)
        got = simulate(jobs, workers, age, lim)
        exp = brute(jobs, workers, age, lim)
        if got != exp:
            bad += 1
            if bad <= 2:
                print("MISMATCH", trial, jobs, workers, age, lim)
                print(" got", got)
                print(" exp", exp)
    print("random mismatches:", bad)


if __name__ == "__main__":
    main()
