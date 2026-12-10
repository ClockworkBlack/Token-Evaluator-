import random, time
from jobsim import simulate


def naive(jobs, workers, A, limits):
    n = len(jobs)
    ids = {j["id"]: i for i, j in enumerate(jobs)}
    deps = [set(ids[d] for d in j["deps"]) for j in jobs]
    st = ["p"] * n  # p, r(ready), run, done, dead, canc
    rt = [None] * n
    att = [0] * n
    sched = {}
    for i, j in enumerate(jobs):
        if not deps[i]:
            rt[i] = j["submit"]
    run = {}
    ev = []
    T = 0
    while True:
        times = [e[0] for e in run.values()] + [rt[i] for i in range(n) if st[i] == "p" and rt[i] is not None]
        if not times:
            break
        T = min(times)
        canc = []
        for w in sorted(run):
            e, i = run[w]
            if e != T:
                continue
            del run[w]
            j = jobs[i]
            att[i] += 1
            if att[i] > j["fails"]:
                st[i] = "done"
                ev.append([T, "done", j["id"], w])
                for d in range(n):
                    if st[d] == "p" and i in deps[d] and all(st[k] == "done" for k in deps[d]):
                        rt[d] = max(jobs[d]["submit"], T)
            else:
                ev.append([T, "fail", j["id"], w])
                if att[i] < j.get("retries", 0) + 1:
                    st[i] = "p"
                    rt[i] = T + j.get("backoff", 0) * 2 ** (att[i] - 1)
                else:
                    st[i] = "dead"
                    ch = True
                    while ch:
                        ch = False
                        for d in range(n):
                            if st[d] == "p" and any(st[k] in ("dead", "canc") for k in deps[d]):
                                st[d] = "canc"
                                rt[d] = None
                                canc.append(d)
                                ch = True
        for d in sorted(canc):
            ev.append([T, "cancel", jobs[d]["id"], None])
        for i in range(n):
            if st[i] == "p" and rt[i] == T:
                st[i] = "r"
        while True:
            free = [w for w in range(workers) if w not in run]
            if not free:
                break
            cands = []
            for i in range(n):
                if st[i] == "r":
                    g = jobs[i].get("group")
                    if g is not None and sum(1 for e, k in run.values() if jobs[k].get("group") == g) >= limits[g]:
                        continue
                    u = jobs[i]["priority"] * A + T - rt[i]
                    cands.append((-u, -jobs[i]["priority"], i))
            if not cands:
                break
            i = min(cands)[2]
            w = free[0]
            run[w] = (T + jobs[i]["duration"], i)
            st[i] = "run"
            ev.append([T, "start", jobs[i]["id"], w])
    return ev


def gen(rng):
    n = rng.randint(1, 12)
    jobs = []
    for i in range(n):
        j = {"id": "j%d" % i, "submit": rng.randint(0, 6), "duration": rng.randint(1, 4),
             "priority": rng.randint(-3, 3), "deps": [("j%d" % k) for k in rng.sample(range(i), min(i, rng.randint(0, 2)))] * rng.randint(1, 2),
             "fails": rng.randint(0, 2)}
        if rng.random() < .6:
            j["retries"] = rng.randint(0, 2)
        if rng.random() < .5:
            j["backoff"] = rng.randint(0, 3)
        if rng.random() < .4:
            j["group"] = rng.choice("xy")
        jobs.append(j)
    return jobs, rng.randint(1, 3), rng.randint(1, 4), {"x": rng.randint(1, 2), "y": rng.randint(1, 2)}


rng = random.Random(1)
for _ in range(3000):
    jobs, w, a, lim = gen(rng)
    assert simulate(jobs, w, a, lim) == naive(jobs, w, a, lim), (jobs, w, a, lim)
print("random ok")

N = 200000
jobs = []
for i in range(N):
    jobs.append({"id": str(i), "submit": rng.randint(0, 10 ** 12 // 1000), "duration": rng.randint(1, 10 ** 9),
                 "priority": rng.randint(-50, 50), "deps": [str(rng.randrange(i))] * 1 if i and rng.random() < .8 else [],
                 "fails": rng.randint(0, 1), "retries": 1, "backoff": 5, "group": "g" if rng.random() < .5 else "h"})
t = time.time()
r = simulate(jobs, 1000, 7, {"g": 1, "h": 3})
print(len(r), time.time() - t)
chain = [{"id": str(i), "submit": 0, "duration": 10 ** 7, "priority": 0, "deps": [str(i - 1)] if i else [], "fails": 0} for i in range(100000)]
t = time.time(); simulate(chain, 5, 1); print(time.time() - t)
