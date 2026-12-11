import subprocess, os, sys, time
# run randomized restarts for p4 level 6 in parallel workers until a solution exists
level = sys.argv[1]; workers = int(sys.argv[2]); per = sys.argv[3]; total = float(sys.argv[4])
t0 = time.time()
seed = 1
running = []
path = f'p4/solution_level{level}.json'
while time.time() - t0 < total and not os.path.exists(path):
    running = [p for p in running if p.poll() is None]
    while len(running) < workers:
        log = open(f'logs/p4_{level}_{seed}.log', 'w')
        running.append(subprocess.Popen(['python3', 'p4_solve.py', level, per, str(seed)], stdout=log, stderr=subprocess.STDOUT))
        seed += 1
    time.sleep(0.5)
for p in running:
    if p.poll() is None and os.path.exists(path):
        p.kill()
print('done', os.path.exists(path), 'seeds used', seed)
