import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from jobsim import simulate  # noqa: E402


def big(seed, n, workers, chain=False, groups=False):
    R = random.Random(seed)
    jobs = []
    for i in range(n):
        deps = []
        if chain and i > 0:
            deps = ["j%d" % (i - 1)]
        elif i > 0:
            for _ in range(R.randint(0, 2)):
                deps.append("j%d" % R.randrange(0, i))
        job = {"id": "j%d" % i, "submit": R.randint(0, 10**12), "duration": R.randint(1, 10**12),
               "priority": R.randint(-5, 5), "deps": deps, "fails": R.choice([0, 0, 0, 1, 2]),
               "retries": R.choice([0, 1, 3]), "backoff": R.choice([0, 7])}
        if groups:
            job["group"] = "g%d" % (i % 3)
        jobs.append(job)
    return jobs


def timed(label, *args, **kw):
    t = time.time()
    ev = simulate(*args, **kw)
    print(label, len(ev), "events", round(time.time() - t, 2), "s")


timed("200k random, 1000 workers", big(1, 200000, 1000), 1000, 10)
timed("100k chain, 1 worker", big(2, 100000, 1, chain=True), 1, 1)
timed("200k groups limit 1, 1000 workers", big(3, 200000, 1000, groups=True), 1000, 10,
      {"g0": 1, "g1": 1, "g2": 1})
timed("200k all submit 0, 1 worker (long queue)",
      [{"id": "j%d" % i, "submit": 0, "duration": 5, "priority": i % 7, "deps": [], "fails": 0}
       for i in range(200000)], 1, 3)
