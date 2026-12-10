"""Naive reference simulator (slow, literal reading of README) used to cross-check jobsim."""
import random
import sys
import time

sys.path.insert(0, ".")
from jobsim import simulate  # noqa: E402


def naive(jobs, workers, age_step, limits=None):
    limits = limits or {}
    n = len(jobs)
    idx = {j["id"]: i for i, j in enumerate(jobs)}
    deps = [sorted({idx[d] for d in j["deps"]}) for j in jobs]
    dependents = [[] for _ in range(n)]
    for i in range(n):
        for d in deps[i]:
            dependents[d].append(i)
    ready_at = [None] * n           # ready time once known
    dep_done = [0] * n              # number of succeeded deps
    last_t = [0] * n
    attempts = [0] * n
    state = ["wait"] * n            # wait, ready, running, done, dead, cancelled
    for i in range(n):
        if not deps[i]:
            ready_at[i] = jobs[i]["submit"]
            state[i] = "ready"
    workers_busy = {}               # worker -> (end, job)
    running_group = {}
    events = []
    now = -1
    while True:
        cands = []
        if workers_busy:
            cands.append(min(e for e, _ in workers_busy.values()))
        for i in range(n):
            if state[i] == "ready" and ready_at[i] > now:
                cands.append(ready_at[i])
        if not cands:
            break
        T = min(cands)
        now = T
        # step 1
        ending = sorted((w, job) for w, (e, job) in workers_busy.items() if e == T)
        newly_dead = []
        for w, j in ending:
            del workers_busy[w]
            g = jobs[j].get("group")
            if g is not None:
                running_group[g] -= 1
            k = attempts[j]
            if k > jobs[j]["fails"]:
                events.append([T, "done", jobs[j]["id"], w])
                state[j] = "done"
                for c in dependents[j]:
                    dep_done[c] += 1
                    last_t[c] = T
                    if dep_done[c] == len(deps[c]) and state[c] == "wait":
                        ready_at[c] = max(jobs[c]["submit"], T)
                        state[c] = "ready"
            else:
                events.append([T, "fail", jobs[j]["id"], w])
                if k > jobs[j].get("retries", 0):
                    state[j] = "dead"
                    newly_dead.append(j)
                else:
                    state[j] = "ready"
                    ready_at[j] = T + jobs[j].get("backoff", 0) * 2 ** (k - 1)
        # cancellations
        cancelled = set()
        stack = list(newly_dead)
        while stack:
            x = stack.pop()
            for c in dependents[x]:
                if state[c] not in ("dead", "cancelled") and c not in cancelled:
                    cancelled.add(c)
                    stack.append(c)
        for c in sorted(cancelled):
            state[c] = "cancelled"
            events.append([T, "cancel", jobs[c]["id"], None])
        # step 3/4
        while True:
            free = [w for w in range(workers) if w not in workers_busy]
            if not free:
                break
            ready = [i for i in range(n) if state[i] == "ready" and ready_at[i] <= T]
            ready = [i for i in ready if jobs[i].get("group") is None or
                     running_group.get(jobs[i]["group"], 0) < limits[jobs[i]["group"]]]
            if not ready:
                break
            def key(i):
                urg = jobs[i]["priority"] * age_step + (T - ready_at[i])
                return (-urg, -jobs[i]["priority"], i)
            j = min(ready, key=key)
            w = min(free)
            state[j] = "running"
            attempts[j] += 1
            g = jobs[j].get("group")
            if g is not None:
                running_group[g] = running_group.get(g, 0) + 1
            workers_busy[w] = (T + jobs[j]["duration"], j)
            events.append([T, "start", jobs[j]["id"], w])
    return events


def random_case(rnd, n):
    jobs = []
    ids = ["j%d" % i for i in range(n)]
    for i in range(n):
        deps = [ids[k] for k in range(i) if rnd.random() < 0.15]
        job = {"id": ids[i], "submit": rnd.randint(0, 30), "duration": rnd.randint(1, 6),
               "priority": rnd.randint(-2, 3), "deps": deps, "fails": rnd.choice([0, 0, 1, 2, 4]),
               "retries": rnd.choice([0, 1, 2, 3]), "backoff": rnd.choice([0, 1, 2, 5])}
        if rnd.random() < 0.5:
            job["group"] = rnd.choice(["A", "B"])
        jobs.append(job)
    return jobs


if __name__ == "__main__":
    ex = [{"id": "a", "submit": 0, "duration": 3, "priority": 1, "deps": [], "fails": 0},
          {"id": "b", "submit": 0, "duration": 2, "priority": 5, "deps": ["a"], "fails": 1, "retries": 1},
          {"id": "c", "submit": 1, "duration": 1, "priority": 0, "deps": [], "fails": 0}]
    expected = [[0, "start", "a", 0], [3, "done", "a", 0], [3, "start", "b", 0],
                [5, "fail", "b", 0], [5, "start", "b", 0], [7, "done", "b", 0],
                [7, "start", "c", 0], [8, "done", "c", 0]]
    assert simulate(ex, 1, 10) == expected
    print("example ok")
    rnd = random.Random(7)
    mismatches = 0
    for trial in range(1500):
        n = rnd.randint(1, 12)
        jobs = random_case(rnd, n)
        workers = rnd.randint(1, 3)
        age = rnd.randint(1, 20)
        limits = {"A": rnd.randint(1, 2), "B": rnd.randint(1, 2)}
        a = simulate(jobs, workers, age, limits)
        b = naive(jobs, workers, age, limits)
        if a != b:
            mismatches += 1
            if mismatches <= 2:
                print("MISMATCH trial", trial, jobs, workers, age, limits)
                print(" fast ", a)
                print(" naive", b)
    print("random mismatches:", mismatches)
