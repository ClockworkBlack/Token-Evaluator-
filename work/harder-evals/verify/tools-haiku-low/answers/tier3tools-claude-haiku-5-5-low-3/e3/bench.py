"""Timing checks at the README's sizes."""
import random
import sys
import time

sys.path.insert(0, ".")
from jobsim import simulate  # noqa: E402


def run(label, jobs, workers, age, limits=None):
    t = time.time()
    ev = simulate(jobs, workers, age, limits)
    print(label, "events", len(ev), "time %.2fs" % (time.time() - t))


rnd = random.Random(3)
N = 200000
ids = ["j%d" % i for i in range(N)]

# 1. wide random DAG, 2 deps per job on average, 1000 workers
jobs = []
for i in range(N):
    deps = list({ids[rnd.randrange(i)] for _ in range(2)}) if i > 0 and rnd.random() < 0.9 else []
    jobs.append({"id": ids[i], "submit": rnd.randint(0, 10 ** 12), "duration": rnd.randint(1, 10 ** 12) // 10 ** 6 + 1,
                 "priority": rnd.randint(-5, 5), "deps": deps, "fails": rnd.choice([0, 0, 0, 1, 2]),
                 "retries": 3, "backoff": rnd.randint(0, 1000)})
run("random dag 200k, 1000 workers", jobs, 1000, 1000)

# 2. one long chain of 100k jobs plus 100k independent jobs
chain = []
for i in range(100000):
    chain.append({"id": ids[i], "submit": 0, "duration": 1, "priority": 0,
                  "deps": [ids[i - 1]] if i else [], "fails": 0})
for i in range(100000, N):
    chain.append({"id": ids[i], "submit": rnd.randint(0, 10 ** 12), "duration": 10 ** 12,
                  "priority": rnd.randint(-3, 3), "deps": [], "fails": 0})
run("chain 100k + 100k independent, 1000 workers", chain, 1000, 3)

# 3. 100k jobs waiting at once, one worker
waiting = [{"id": ids[i], "submit": 0, "duration": 1, "priority": rnd.randint(-100, 100), "deps": [], "fails": 0}
           for i in range(N)]
run("200k waiting, 1 worker", waiting, 1, 7)

# 4. group with limit 1 and tens of thousands waiting, plus ungrouped jobs
grp = []
for i in range(N):
    job = {"id": ids[i], "submit": rnd.randint(0, 1000), "duration": rnd.randint(1, 50),
           "priority": rnd.randint(-10, 10), "deps": [], "fails": rnd.choice([0, 0, 1]), "retries": 2}
    if i % 2 == 0:
        job["group"] = "G"
    grp.append(job)
run("group limit 1, 100k grouped, 1000 workers", grp, 1000, 5, {"G": 1})

# 5. dense deps: 400k deps total
dense = []
for i in range(N):
    deps = [ids[rnd.randrange(i)] for _ in range(2)] if i > 2 else []
    dense.append({"id": ids[i], "submit": rnd.randint(0, 10 ** 12), "duration": rnd.randint(1, 10 ** 9),
                  "priority": 0, "deps": deps, "fails": 0})
run("400k deps, 1000 workers", dense, 1000, 1)
