import random
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from jobsim import simulate  # noqa: E402


def brute(jobs, workers, age, limits=None):
    """Plain scan-based reference: the same rules, no heaps."""
    n = len(jobs)
    idx = {j["id"]: i for i, j in enumerate(jobs)}
    deps = [sorted({idx[d] for d in j["deps"]}) for j in jobs]
    dependents = [[] for _ in range(n)]
    for i in range(n):
        for d in deps[i]:
            dependents[d].append(i)
    # state: 'wait', 'ready', 'run', 'done', 'dead', 'canc'
    st = ["wait"] * n
    rt = [None] * n
    rem = [len(d) for d in deps]
    mx = [0] * n
    failed = [0] * n
    started = [0] * n
    run = {}  # worker -> (end, i, failing)
    free = set(range(workers))
    gcount = {}
    ev = []
    for i in range(n):
        if not deps[i]:
            st[i] = "pend"
            rt[i] = jobs[i]["submit"]
    T = None
    while True:
        cands = [rt[i] for i in range(n) if st[i] in ("pend", "retry") and rt[i] is not None]
        ends = [v[0] for v in run.values()]
        times = cands + ends
        if not times:
            break
        T = min(times)
        dead = []
        for w in sorted(w for w in run if run[w][0] == T):
            end, i, failing = run.pop(w)
            free.add(w)
            g = jobs[i].get("group")
            if g is not None:
                gcount[g] -= 1
            if failing:
                ev.append([T, "fail", jobs[i]["id"], w])
                failed[i] += 1
                if failed[i] > jobs[i].get("retries", 0):
                    st[i] = "dead"
                    dead.append(i)
                else:
                    st[i] = "retry"
                    rt[i] = T + jobs[i].get("backoff", 0) * 2 ** (failed[i] - 1)
            else:
                ev.append([T, "done", jobs[i]["id"], w])
                st[i] = "done"
                for c in dependents[i]:
                    if st[c] == "wait":
                        rem[c] -= 1
                        mx[c] = max(mx[c], T)
                        if rem[c] == 0:
                            st[c] = "pend"
                            rt[c] = max(jobs[c]["submit"], mx[c])
        canc = set()
        stack = list(dead)
        while stack:
            u = stack.pop()
            for c in dependents[u]:
                if st[c] in ("wait", "pend", "retry", "ready"):
                    if c not in canc:
                        canc.add(c)
                        st[c] = "canc"
                        stack.append(c)
        for c in sorted(canc):
            ev.append([T, "cancel", jobs[c]["id"], None])
        for i in range(n):
            if st[i] in ("pend", "retry") and rt[i] == T:
                st[i] = "ready"
        while free:
            best = None
            for i in range(n):
                if st[i] != "ready":
                    continue
                g = jobs[i].get("group")
                if g is not None and gcount.get(g, 0) >= limits[g]:
                    continue
                urg = jobs[i]["priority"] * age + (T - rt[i])
                k = (-urg, -jobs[i]["priority"], i)
                if best is None or k < best[0]:
                    best = (k, i)
            if best is None:
                break
            i = best[1]
            w = min(free)
            free.discard(w)
            started[i] += 1
            failing = started[i] <= jobs[i]["fails"]
            st[i] = "run"
            g = jobs[i].get("group")
            if g is not None:
                gcount[g] = gcount.get(g, 0) + 1
            ev.append([T, "start", jobs[i]["id"], w])
            run[w] = (T + jobs[i]["duration"], i, failing)
        # keep rt for "ready"/"run" jobs out of the candidate list
        for i in range(n):
            if st[i] == "ready" or st[i] == "run":
                rt[i] = rt[i] if st[i] == "ready" else None
    return ev


def rand_case(R, nmax, group_on):
    n = R.randint(1, nmax)
    jobs = []
    groups = ["g", "h"] if group_on else []
    for i in range(n):
        deps = []
        for j in range(i):
            if R.random() < 0.25 and len(deps) < 3:
                deps.append("j%d" % j)
        job = {"id": "j%d" % i, "submit": R.randint(0, 20), "duration": R.randint(1, 6),
               "priority": R.randint(-2, 3), "deps": deps, "fails": R.choice([0, 0, 1, 2, 3]),
               "retries": R.choice([0, 1, 2]), "backoff": R.choice([0, 1, 3])}
        if groups and R.random() < 0.6:
            job["group"] = R.choice(groups)
        jobs.append(job)
    R.shuffle(jobs)  # index order is random; deps still refer to ids
    limits = {"g": R.randint(1, 2), "h": R.randint(1, 3)} if group_on else None
    return jobs, R.randint(1, 3), R.randint(1, 10), limits


def main():
    example_jobs = [{"id": "a", "submit": 0, "duration": 3, "priority": 1, "deps": [], "fails": 0},
                    {"id": "b", "submit": 0, "duration": 2, "priority": 5, "deps": ["a"], "fails": 1, "retries": 1},
                    {"id": "c", "submit": 1, "duration": 1, "priority": 0, "deps": [], "fails": 0}]
    want = [[0, "start", "a", 0], [3, "done", "a", 0], [3, "start", "b", 0],
            [5, "fail", "b", 0], [5, "start", "b", 0], [7, "done", "b", 0],
            [7, "start", "c", 0], [8, "done", "c", 0]]
    print("example", simulate(example_jobs, 1, 10) == want)

    R = random.Random(7)
    bad = 0
    for it in range(1500):
        jobs, workers, age, limits = rand_case(R, 12, it % 2 == 0)
        a = simulate(jobs, workers, age, limits)
        b = brute(jobs, workers, age, limits)
        if a != b:
            bad += 1
            if bad <= 2:
                print("DIFF", it, workers, age, limits)
                print(" jobs", jobs)
                print(" fast", a)
                print(" slow", b)
    print("random mismatches", bad)


if __name__ == "__main__":
    main()
