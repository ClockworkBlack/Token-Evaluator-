import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from jobsim import simulate  # noqa: E402


def big_mixed(seed):
    rng = random.Random(seed)
    n = 200000
    jobs = []
    ids = ["x%d" % i for i in range(n)]
    for i in range(n):
        deps = []
        if i > 0 and rng.random() < 0.5:
            deps.append(ids[rng.randrange(max(0, i - 1000), i)])
        for _ in range(rng.randint(0, 2)):
            if i > 0:
                deps.append(ids[rng.randrange(0, i)])
        job = {"id": ids[i], "submit": rng.randint(0, 10 ** 12), "duration": rng.randint(1, 10 ** 12),
               "priority": rng.randint(-100, 100), "deps": deps, "fails": rng.choice([0, 0, 0, 1, 2]),
               "retries": 2, "backoff": rng.randint(0, 5), "group": rng.choice(["g1", "g2", "g3"])}
        jobs.append(job)
    return jobs, {"g1": 1, "g2": 3, "g3": 1000}


def chain(seed):
    rng = random.Random(seed)
    n = 100000
    jobs = []
    for i in range(n):
        jobs.append({"id": "c%d" % i, "submit": 0, "duration": rng.randint(1, 10 ** 12),
                     "priority": 0, "deps": ["c%d" % (i - 1)] if i else [], "fails": 0})
    return jobs


def many_waiting(seed):
    rng = random.Random(seed)
    n = 200000
    jobs = []
    for i in range(n):
        jobs.append({"id": "w%d" % i, "submit": rng.randint(0, 10),
                     "duration": 10 ** 12, "priority": rng.randint(-5, 5), "deps": [], "fails": 0,
                     "group": "one"})
    return jobs, {"one": 1}


def timed(label, fn):
    t0 = time.time()
    res = fn()
    print(label, "events", len(res), "time %.2fs" % (time.time() - t0))


if __name__ == "__main__":
    jobs, lim = big_mixed(5)
    timed("mixed", lambda: simulate(jobs, 1000, 10 ** 6, lim))
    timed("chain", lambda: simulate(chain(3), 1000, 1))
    jobs2, lim2 = many_waiting(7)
    timed("waiting", lambda: simulate(jobs2, 1000, 5, lim2))
