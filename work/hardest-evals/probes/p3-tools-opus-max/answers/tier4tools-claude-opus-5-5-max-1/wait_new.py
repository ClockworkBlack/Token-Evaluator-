import os, time, sys
paths = ['p1/solution_level6.json', 'p2/solution_level5.json', 'p2/solution_level6.json', 'p4/solution_level6.json']
before = {p for p in paths if os.path.exists(p)}
t0 = time.time(); lim = float(sys.argv[1])
while time.time() - t0 < lim:
    now = {p for p in paths if os.path.exists(p)}
    if now - before:
        time.sleep(1)
        print('new:', sorted(now - before)); break
    time.sleep(1)
print('existing:', sorted(p for p in paths if os.path.exists(p)), time.strftime('%H:%M:%S'))
