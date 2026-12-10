import subprocess,os
for p in ['p1','p2','p3','p4']:
    for k in range(1,7):
        s=f'{p}/solution_level{k}.json'
        if os.path.exists(s):
            print(p,k,subprocess.run(['python3',f'{p}/check.py',f'{p}/level{k}.json',s],capture_output=True,text=True).stdout.strip())
