import random, time
from jobsim import simulate


def brute(jobs, workers, A, limits=None):
    n = len(jobs)
    idx = {j["id"]: i for i, j in enumerate(jobs)}
    deps = [set(idx[d] for d in j["deps"]) for j in jobs]
    state = ["p"] * n  # p, r, run, done, dead, can
    failed = [0] * n
    rt = [None] * n
    depT = [0] * n
    run = {}  # worker -> (end, i)
    ev = []
    T = 0
    # ready time for pending jobs computed when deps done
    avail = {}  # i -> time becomes ready (once known)
    def known(i):
        if all(state[d] == "done" for d in deps[i]):
            return True
    while True:
        # compute candidate next moments
        cands = [e for e, _ in run.values()]
        for i in range(n):
            if state[i] == "p" and i in avail:
                cands.append(avail[i])
        if not cands:
            break
        T = min(cands)
        for w in sorted(w for w in run if run[w][0] == T):
            _, i = run.pop(w)
            j = jobs[i]
            if failed[i] >= j["fails"]:
                state[i] = "done"; ev.append([T, "done", j["id"], w])
                for k in range(n):
                    if state[k] == "p" and i in deps[k] and k not in avail and all(state[d] == "done" for d in deps[k]):
                        avail[k] = max(jobs[k]["submit"], T)
            else:
                failed[i] += 1
                ev.append([T, "fail", j["id"], w])
                if failed[i] > j.get("retries", 0):
                    state[i] = "dead"
                else:
                    state[i] = "p"
                    avail[i] = T + j.get("backoff", 0) * 2 ** (failed[i] - 1)
        # cancel
        changed = True
        can = []
        while changed:
            changed = False
            for k in range(n):
                if state[k] in ("p", "r") and any(state[d] in ("dead", "can") for d in deps[k]):
                    state[k] = "can"; can.append(k); changed = True
        for k in sorted(can):
            ev.append([T, "cancel", jobs[k]["id"], None])
        for i in range(n):
            if state[i] == "p" and avail.get(i) == T:
                state[i] = "r"; rt[i] = T
        free = [w for w in range(workers) if w not in run]
        while free:
            best = None
            for i in range(n):
                if state[i] != "r":
                    continue
                g = jobs[i].get("group")
                if g is not None and sum(1 for (_, x) in run.values() if jobs[x].get("group") == g) >= limits[g]:
                    continue
                u = (jobs[i]["priority"] * A + T - rt[i], jobs[i]["priority"], -i)
                if best is None or u > best[0]:
                    best = (u, i)
            if best is None:
                break
            i = best[1]
            w = free.pop(0)
            state[i] = "run"
            run[w] = (T + jobs[i]["duration"], i)
            ev.append([T, "start", jobs[i]["id"], w])
        # initial no-dep avail
    return ev


def brute_wrap(jobs, workers, A, limits=None):
    # seed avail for no-dep jobs: patch by wrapping via submit
    return brute2(jobs, workers, A, limits)


def brute2(jobs, workers, A, limits):
    import types
    src = brute
    # simple: inject initial avail by modifying brute through default; re-implement quickly
    return _run(jobs, workers, A, limits)


def _run(jobs, workers, A, limits):
    # copy of brute with initial avail seeded
    global brute
    code = brute.__code__
    return brute_seeded(jobs, workers, A, limits)


def brute_seeded(jobs, workers, A, limits):
    # seed by treating no-dep jobs: add into avail via closure hack -> reimplement thin
    import inspect
    s = inspect.getsource(brute).replace("    while True:\n        # compute", "    for i in range(n):\n        if not deps[i]:\n            avail[i] = jobs[i]['submit']\n    while True:\n        # compute", 1)
    ns = {}
    exec(s, ns)
    return ns["brute"](jobs, workers, A, limits)


def gen(r):
    n = r.randint(1, 12)
    jobs = []
    for i in range(n):
        d = r.sample(range(i), r.randint(0, min(i, 2))) if i else []
        j = {"id": "j%d" % i, "submit": r.randint(0, 8), "duration": r.randint(1, 5),
             "priority": r.randint(-3, 3), "deps": ["j%d" % x for x in d] + (["j%d" % d[0]] if d and r.random() < .2 else []),
             "fails": r.randint(0, 2)}
        if r.random() < .6:
            j["retries"] = r.randint(0, 2)
        if r.random() < .5:
            j["backoff"] = r.randint(0, 3)
        if r.random() < .4:
            j["group"] = r.choice("xy")
        jobs.append(j)
    return jobs


r = random.Random(5)
for it in range(3000):
    jobs = gen(r)
    w = r.randint(1, 3)
    A = r.randint(1, 4)
    lim = {"x": r.randint(1, 2), "y": r.randint(1, 3)}
    a = simulate(jobs, w, A, lim)
    b = brute(jobs, w, A, lim) if False else brute_seeded(jobs, w, A, lim)
    assert a == b, (jobs, w, A, lim, a, b)
print("random ok")

N = 200000
r = random.Random(1)
jobs = []
for i in range(N):
    d = []
    if i and r.random() < .9:
        d = ["j%d" % (i - 1)] if r.random() < .5 else ["j%d" % r.randrange(i)]
    jobs.append({"id": "j%d" % i, "submit": r.randint(0, 10**12 // 2), "duration": r.randint(1, 10**9),
                 "priority": r.randint(-100, 100), "deps": d, "fails": r.randint(0, 1), "retries": 1,
                 "backoff": 5, "group": r.choice(["a", "b", None])} if False else
                {"id": "j%d" % i, "submit": r.randint(0, 100), "duration": r.randint(1, 10**9),
                 "priority": r.randint(-100, 100), "deps": d, "fails": r.randint(0, 1), "retries": 1,
                 "backoff": 5, **({"group": "a"} if r.random() < .5 else {})})
t = time.time()
ev = simulate(jobs, 1000, 7, {"a": 1})
print(len(ev), time.time() - t)
t = time.time()
jobs = [{"id": "c%d" % i, "submit": 0, "duration": 1, "priority": 0, "deps": [("c%d" % (i - 1)) if i else "c0"][:0 if i == 0 else 1], "fails": 0} for i in range(100000)]
ev = simulate(jobs, 3, 1)
print(len(ev), time.time() - t)
