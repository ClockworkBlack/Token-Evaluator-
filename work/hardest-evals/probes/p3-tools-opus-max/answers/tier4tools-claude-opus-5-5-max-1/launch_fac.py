import subprocess, os, sys
os.makedirs('logs', exist_ok=True)
jobs = [
    ['4', 'ecm', '880', '11', '3000', '300000'],
    ['5', 'ecm', '1700', '22', '11000', '1100000'],
    ['6', 'ecm', '1700', '33', '30000', '3000000'],
]
procs = []
for j in jobs:
    log = open(f'logs/f{j[0]}_{j[3]}.log', 'w')
    procs.append(subprocess.Popen(['python3', 'fac.py'] + j, stdout=log, stderr=subprocess.STDOUT))
for p in procs:
    p.wait()
print('all done')
