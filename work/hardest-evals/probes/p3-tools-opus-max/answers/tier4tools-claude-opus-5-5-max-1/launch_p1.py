import subprocess, os, sys, time
level = sys.argv[1]; seeds = sys.argv[2].split(','); tl = sys.argv[3]
path = f'p1/solution_level{level}.json'
procs = []
for s in seeds:
    log = open(f'logs/p1_{level}_{s}.log', 'w')
    procs.append(subprocess.Popen(['python3', 'p1_lll2.py', level, tl, s], stdout=log, stderr=subprocess.STDOUT))
while any(p.poll() is None for p in procs):
    if os.path.exists(path):
        time.sleep(1)
        for p in procs:
            if p.poll() is None: p.kill()
        break
    time.sleep(0.5)
print('done', os.path.exists(path))
