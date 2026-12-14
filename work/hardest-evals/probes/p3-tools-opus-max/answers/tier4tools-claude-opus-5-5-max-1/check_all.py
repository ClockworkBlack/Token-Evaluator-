import subprocess, os
tot = 0
for f in ['p1', 'p2', 'p3', 'p4']:
    row = []
    for k in range(1, 7):
        sol = f'{f}/solution_level{k}.json'
        if not os.path.exists(sol):
            row.append(f'L{k}:-')
            continue
        out = subprocess.run(['python3', f'{f}/check.py', f'{f}/level{k}.json', sol], capture_output=True, text=True).stdout.strip()
        row.append(f'L{k}:{out[:20]}')
        if out == 'OK': tot += 1
    print(f, ' '.join(row))
print('total OK', tot)
