import subprocess, os, sys, time
level = sys.argv[1]; workers = int(sys.argv[2]); per = sys.argv[3]; total = float(sys.argv[4])
t0 = time.time()
path = f'p2/solution_level{level}.json'
configs = [('0', 'a'), ('0', 'h')] + [(str(s), 'ra') for s in range(1, 1000)]
ci = 0
running = []
while time.time() - t0 < total and not os.path.exists(path) and ci < len(configs):
    running = [p for p in running if p.poll() is None]
    while len(running) < workers and ci < len(configs):
        s, m = configs[ci]; ci += 1
        log = open(f'logs/p2_{level}_{s}_{m}.log', 'w')
        running.append(subprocess.Popen(['python3', 'p2_solve.py', level, per, s, m], stdout=log, stderr=subprocess.STDOUT))
    time.sleep(0.5)
for p in running:
    if p.poll() is None:
        p.kill()
print('done', os.path.exists(path), 'configs used', ci)
